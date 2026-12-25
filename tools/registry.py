"""Safe, Modular Tool Registry for Multi-Agent Execution.
Validates inputs, enforces timeouts and approval gates, logs executions into ToolCall DB table,
and enforces user-level ownership scoping.
"""
from __future__ import annotations

import abc
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import time
import json
import re
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from backend.logging_config import logger
from database.crud import log_tool_call
from database.models import ToolCall

from pydantic import BaseModel, ValidationError
from tools.schemas import BaseToolArgs, BaseToolOutput


def _redact_secrets(text: str) -> str:
    if not text:
        return text
    text = re.sub(r"sk-[A-Za-z0-9-_]{20,}", "[REDACTED_KEY]", text)
    text = re.sub(r"AIza[0-9A-Za-z-_]{35}", "[REDACTED_KEY]", text)
    return text


class BaseTool(abc.ABC):
    """Abstract interface for all agent-callable tools."""
    name: str
    description: str
    category: str = "general"  # read | planning | execution | adaptive | general
    requires_approval: bool = False
    inject_context: bool = False
    supports_thread_timeout: bool = False
    timeout_seconds: float = 15.0
    parameters_schema: Dict[str, Any] = {}
    args_model: Optional[type[BaseModel]] = None
    output_model: Optional[type[BaseModel]] = None

    def get_args_schema(self) -> Dict[str, Any]:
        """Returns JSON schema for input parameters."""
        if self.args_model:
            return self.args_model.model_json_schema()
        return getattr(self, "parameters_schema", {})

    def get_output_schema(self) -> Optional[Dict[str, Any]]:
        """Returns JSON schema for output results if defined."""
        if self.output_model:
            return self.output_model.model_json_schema()
        return None

    @abc.abstractmethod
    def execute(self, **kwargs) -> Dict[str, Any]:
        """Executes tool action and returns result dictionary."""
        pass


class ToolRegistry:
    """Central registry and executor for agent tools."""

    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool
        logger.info(f"Registered tool: {tool.name}")

    def get_tool(self, name: str) -> Optional[BaseTool]:
        return self._tools.get(name)

    def list_tools(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "category": getattr(t, "category", "general"),
                "requires_approval": getattr(t, "requires_approval", False),
                "timeout_seconds": getattr(t, "timeout_seconds", 15.0),
                "parameters": t.get_args_schema(),
                "output_schema": t.get_output_schema(),
            }
            for t in self._tools.values()
        ]

    def get_tool_declarations(
        self,
        categories: Optional[List[str]] = None,
        names: Optional[List[str]] = None,
        include_write: bool = True,
    ) -> List[Dict[str, Any]]:
        """Returns provider-agnostic tool definitions for structured LLM function calling."""
        decls: List[Dict[str, Any]] = []
        for t in self._tools.values():
            if categories and getattr(t, "category", "general") not in categories:
                continue
            if names and t.name not in names:
                continue
            if not include_write and getattr(t, "requires_approval", False):
                continue
            decls.append(
                {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.get_args_schema(),
                }
            )
        return decls

    def execute_tool(
        self,
        name: str,
        arguments: Dict[str, Any],
        db: Optional[Session] = None,
        agent_run_id: Optional[int] = None,
        user_id: Optional[int] = None,
        tool_call_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        enforce_approval_gate: bool = False,
        approved: bool = False,
    ) -> Dict[str, Any]:
        """
        Executes a registered tool with Pydantic input validation,
        ownership injection, idempotency replay protection, timeout guard,
        savepoint isolation for writes, and database audit logging.
        """
        tool = self._tools.get(name)
        if not tool:
            err = f"Tool '{name}' is not registered."
            self._safe_log(
                db=db,
                tool_name=name,
                tool_input=arguments,
                tool_output={"ok": False, "error": err, "error_code": "UNKNOWN_TOOL"},
                status="FAILED",
                elapsed_ms=0.0,
                agent_run_id=agent_run_id,
                tool_call_id=tool_call_id,
                error_code="UNKNOWN_TOOL",
                idempotency_key=idempotency_key,
            )
            return {"ok": False, "error": err, "error_code": "UNKNOWN_TOOL"}

        # Idempotency check prevents duplicate side effects on retry
        if db is not None and idempotency_key:
            existing = (
                db.query(ToolCall)
                .filter(
                    ToolCall.tool_name == name,
                    ToolCall.idempotency_key == idempotency_key,
                    ToolCall.status == "SUCCESS",
                )
                .order_by(ToolCall.id.desc())
                .first()
            )
            if existing and existing.tool_output_json:
                try:
                    cached = json.loads(existing.tool_output_json)
                    if isinstance(cached, dict):
                        cached["idempotent_replay"] = True
                        return cached
                except Exception:
                    pass

        # Hybrid autonomous approval gate
        if enforce_approval_gate and getattr(tool, "requires_approval", False) and not approved:
            err = f"Tool '{name}' modifies student records and requires user approval."
            out = {
                "ok": False,
                "error": err,
                "error_code": "APPROVAL_REQUIRED",
                "requires_approval": True,
                "tool_name": name,
            }
            self._safe_log(
                db=db,
                tool_name=name,
                tool_input=arguments,
                tool_output=out,
                status="FAILED",
                elapsed_ms=0.0,
                agent_run_id=agent_run_id,
                tool_call_id=tool_call_id,
                error_code="APPROVAL_REQUIRED",
                idempotency_key=idempotency_key,
            )
            return out

        # Strip spoofed internal context keys before Pydantic validation
        sanitized_args = {
            k: v for k, v in (arguments or {}).items()
            if not str(k).startswith("_ctx_")
        }

        # Pydantic input validation
        if tool.args_model:
            try:
                validated_args = tool.args_model(**sanitized_args)
                sanitized_args = validated_args.model_dump()
            except ValidationError as val_err:
                err_msg = f"Invalid input parameters for tool '{name}': {str(val_err)}"
                out = {"ok": False, "error": err_msg, "error_code": "INVALID_ARGUMENTS"}
                self._safe_log(
                    db=db,
                    tool_name=name,
                    tool_input=arguments,
                    tool_output=out,
                    status="FAILED",
                    elapsed_ms=0.0,
                    agent_run_id=agent_run_id,
                    tool_call_id=tool_call_id,
                    error_code="INVALID_ARGUMENTS",
                    idempotency_key=idempotency_key,
                )
                return out

        exec_kwargs = dict(sanitized_args)
        if getattr(tool, "inject_context", False):
            exec_kwargs["_ctx_db"] = db
            exec_kwargs["_ctx_user_id"] = user_id

        timeout_sec = float(getattr(tool, "timeout_seconds", 15.0) or 15.0)
        start_time = time.perf_counter()
        status = "SUCCESS"
        error_code: Optional[str] = None
        output: Dict[str, Any] = {}

        def _invoke() -> Dict[str, Any]:
            if db is not None and getattr(tool, "category", "") == "execution":
                with db.begin_nested():
                    res = tool.execute(**exec_kwargs)
                return res
            return tool.execute(**exec_kwargs)

        try:
            # Never share caller SQLite Session across threads; thread-timeout non-DB compute/network tools
            if getattr(tool, "supports_thread_timeout", False) and not getattr(tool, "inject_context", False):
                pool = ThreadPoolExecutor(max_workers=1)
                fut = pool.submit(_invoke)
                try:
                    output = fut.result(timeout=timeout_sec)
                except FuturesTimeoutError:
                    fut.cancel()
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise TimeoutError(f"Tool '{name}' timed out after {timeout_sec}s.")
                else:
                    pool.shutdown(wait=False)
            else:
                output = _invoke()
                elapsed_check = time.perf_counter() - start_time
                if elapsed_check > timeout_sec:
                    logger.warning(f"Tool '{name}' exceeded soft timeout ({elapsed_check:.2f}s > {timeout_sec}s)")

            if not isinstance(output, dict):
                output = {"ok": True, "result": output}
            if not output.get("ok", True):
                status = "FAILED"
                error_code = str(output.get("error_code") or "TOOL_ERROR")
        except TimeoutError as t_exc:
            logger.error(f"Tool '{name}' timeout: {t_exc}")
            output = {"ok": False, "error": str(t_exc), "error_code": "TIMEOUT"}
            status = "FAILED"
            error_code = "TIMEOUT"
        except Exception as exc:
            logger.error(f"Error executing tool '{name}': {exc}", exc_info=True)
            output = {"ok": False, "error": f"Tool execution failed: {str(exc)}", "error_code": "EXECUTION_ERROR"}
            status = "FAILED"
            error_code = "EXECUTION_ERROR"

        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        output["execution_time_ms"] = elapsed_ms

        self._safe_log(
            db=db,
            tool_name=name,
            tool_input=sanitized_args,
            tool_output=output,
            status=status,
            elapsed_ms=elapsed_ms,
            agent_run_id=agent_run_id,
            tool_call_id=tool_call_id,
            error_code=error_code,
            idempotency_key=idempotency_key if status == "SUCCESS" else None,
        )
        return output

    @staticmethod
    def _safe_log(
        *,
        db: Optional[Session],
        tool_name: str,
        tool_input: Any,
        tool_output: Any,
        status: str,
        elapsed_ms: float,
        agent_run_id: Optional[int],
        tool_call_id: Optional[str],
        error_code: Optional[str],
        idempotency_key: Optional[str],
    ) -> None:
        if db is None:
            return
        try:
            in_str = _redact_secrets(json.dumps(tool_input, default=str))[:2000]
            out_str = _redact_secrets(json.dumps(tool_output, default=str))[:3000]
            log_tool_call(
                db=db,
                tool_name=tool_name,
                tool_input_json=in_str,
                tool_output_json=out_str,
                status=status,
                execution_time_ms=elapsed_ms,
                agent_run_id=agent_run_id,
                tool_call_id=tool_call_id,
                error_code=error_code,
                idempotency_key=idempotency_key,
            )
        except Exception as e:
            logger.warning(f"Could not persist ToolCall record: {e}")


# Global registry singleton
_registry = ToolRegistry()

def get_tool_registry() -> ToolRegistry:
    return _registry
