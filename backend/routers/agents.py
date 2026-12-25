"""Multi-agent orchestrator, specialist agents, Agent 3.0 approvals & autonomous workflow router."""
from __future__ import annotations

from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from backend.deps import get_db_session, get_optional_current_user
from backend.schemas import (
    ActionApprovalResponse,
    AgentV3RunRequest,
    ApiResponse,
    ApprovalDecisionRequest,
)
from database.models import User, ActionApproval
from database.agent_crud import (
    _safe_loads,
    get_approval_for_user,
    get_user_agent_run,
    get_user_agent_runs,
    list_user_approvals,
    record_agent_state,
)
from agents.orchestrator import get_agent_orchestrator, route_request
from services.agent_execution_service import execute_action_approval
from services.autonomous_workflow import AutonomousLearningCoordinator
from tools.registry import get_tool_registry

router = APIRouter(prefix="/api/v1/agents", tags=["Multi-Agent Orchestration"])


class OrchestrateRequest(BaseModel):
    query: str = Field(..., min_length=3)
    subject_id: Optional[int] = None


class AutonomousPrepRequest(BaseModel):
    goal_prompt: str = Field(..., min_length=5)
    subject_id: Optional[int] = None


class ToolExecuteRequest(BaseModel):
    tool_name: str
    arguments: Dict[str, Any] = {}
    approved: bool = False


def _serialize_approval(row: ActionApproval) -> ActionApprovalResponse:
    return ActionApprovalResponse(
        id=row.id,
        approval_key=row.approval_key,
        agent_run_id=row.agent_run_id,
        conversation_id=row.conversation_id,
        summary=row.summary,
        affected_utilities=_safe_loads(row.affected_utilities_json, []),
        preview=_safe_loads(row.preview_json, {}),
        status=row.status,
        execution_result=_safe_loads(row.execution_report_json, None),
        created_at=row.created_at,
        decided_at=row.updated_at if row.status != "PENDING" else None,
    )


@router.post("/orchestrate", response_model=ApiResponse[Dict[str, Any]])
def orchestrate_request_endpoint(
    req: OrchestrateRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Routes an academic request through the multi-agent orchestrator with execution trace."""
    user_id = user.id if user else 1
    res = route_request(db=db, query=req.query, extra={"subject_id": req.subject_id, "user_id": user_id})
    data = {
        "query": res.query,
        "intents": res.intents,
        "combined_summary": res.combined_summary,
        "plan": res.plan,
        "agent_run_id": res.agent_run_id,
        "evaluation": {
            "overall_score": res.evaluation.overall_score if res.evaluation else 1.0,
            "feedback": res.evaluation.feedback if res.evaluation else "Verified."
        } if res.evaluation else None,
        "trace": [
            {
                "step_id": t.step_id,
                "stage": t.stage,
                "agent": t.agent_name,
                "action": t.action_description,
                "time": t.timestamp
            }
            for t in res.execution_trace
        ]
    }
    return ApiResponse(success=True, data=data)


@router.post("/v3/run", response_model=ApiResponse[Dict[str, Any]])
def run_autonomous_agent_v3(
    req: AgentV3RunRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Executes the Autonomous Study Agent 3.0 workflow with hybrid approval gating."""
    user_id = user.id if user else 1
    res = get_agent_orchestrator().run_v3(
        db,
        user_id=user_id,
        query=req.query,
        conversation_id=req.conversation_id,
        subject_id=req.subject_id,
        preferred_provider=req.preferred_provider,
        auto_approve=req.auto_approve,
    )
    return ApiResponse(
        success=True,
        data={
            "agent_run_id": res.agent_run_id,
            "lifecycle_state": res.lifecycle_state,
            "answer": res.combined_summary,
            "model_used": res.model_used,
            "intents": res.intents,
            "tool_calls": res.tool_calls,
            "approval_required": res.approval_required,
            "approval_id": res.approval_id,
            "approval_preview": res.approval_preview,
            "verification": res.verification,
        },
    )


@router.post("/autonomous/prepare", response_model=ApiResponse[Dict[str, Any]])
def run_autonomous_preparation(
    req: AutonomousPrepRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Executes the autonomous multi-agent preparation pipeline for a goal."""
    coord = AutonomousLearningCoordinator(db=db)
    res = coord.run_full_preparation_workflow(prompt=req.goal_prompt, subject_id=req.subject_id)
    return ApiResponse(success=True, data=res)


@router.get("/runs", response_model=ApiResponse[List[Dict[str, Any]]])
def list_agent_runs_endpoint(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Lists user-scoped agent execution runs, lifecycle states, and traces."""
    user_id = user.id if user else 1
    runs = get_user_agent_runs(db, user_id=user_id, limit=limit)
    data = [
        {
            "id": r.id,
            "agent_name": r.agent_name,
            "input_query": r.input_query,
            "status": r.status,
            "lifecycle_state": r.lifecycle_state,
            "correlation_id": r.correlation_id,
            "state_history": _safe_loads(r.state_history_json, []),
            "verification": _safe_loads(r.verification_json, None),
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            "output_preview": r.output_result[:200] if r.output_result else "",
            "tool_calls_count": len(r.tool_calls),
        }
        for r in runs
    ]
    return ApiResponse(success=True, data=data)


@router.get("/runs/{run_id}", response_model=ApiResponse[Dict[str, Any]])
def get_agent_run_detail(
    run_id: int,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Retrieves full details and tool calls for a specific user-owned agent execution run."""
    user_id = user.id if user else 1
    run = get_user_agent_run(db, run_id=run_id, user_id=user_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run not found.")

    tool_calls = [
        {
            "id": tc.id,
            "tool_call_id": tc.tool_call_id,
            "tool_name": tc.tool_name,
            "status": tc.status,
            "error_code": tc.error_code,
            "execution_time_ms": tc.execution_time_ms,
            "tool_input": tc.tool_input_json,
            "tool_output": tc.tool_output_json,
            "created_at": tc.created_at.isoformat() if tc.created_at else None,
        }
        for tc in run.tool_calls
    ]

    data = {
        "id": run.id,
        "agent_name": run.agent_name,
        "input_query": run.input_query,
        "status": run.status,
        "lifecycle_state": run.lifecycle_state,
        "correlation_id": run.correlation_id,
        "state_history": _safe_loads(run.state_history_json, []),
        "verification": _safe_loads(run.verification_json, None),
        "output_result": run.output_result,
        "plan_json": run.plan_json,
        "execution_trace_json": run.execution_trace_json,
        "error_message": run.error_message,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "tool_calls": tool_calls,
    }
    return ApiResponse(success=True, data=data)


@router.post("/runs/{run_id}/cancel", response_model=ApiResponse[Dict[str, Any]])
def cancel_agent_run_endpoint(
    run_id: int,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Cancels an in-progress or awaiting-approval agent run and its pending approvals."""
    user_id = user.id if user else 1
    run = get_user_agent_run(db, run_id=run_id, user_id=user_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run not found.")
    pending = [a for a in (run.approvals or []) if a.status == "PENDING"]
    for a in pending:
        a.status = "REJECTED"
    record_agent_state(db, run, "CANCELLED", note="Run cancelled by student.")
    db.commit()
    return ApiResponse(success=True, data={"run_id": run.id, "lifecycle_state": "CANCELLED"})


@router.get("/approvals", response_model=ApiResponse[List[ActionApprovalResponse]])
def list_approvals_endpoint(
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Lists hybrid execution approval requests for the authenticated student."""
    user_id = user.id if user else 1
    rows = list_user_approvals(db, user_id=user_id, status=status_filter)
    return ApiResponse(success=True, data=[_serialize_approval(r) for r in rows])


@router.get("/approvals/{approval_id}", response_model=ApiResponse[ActionApprovalResponse])
def get_approval_endpoint(
    approval_id: int,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Retrieves details of one approval request scoped to the authenticated student."""
    user_id = user.id if user else 1
    row = get_approval_for_user(db, approval_id=approval_id, user_id=user_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")
    return ApiResponse(success=True, data=_serialize_approval(row))


@router.post("/approvals/{approval_id}/approve", response_model=ApiResponse[Dict[str, Any]])
def decide_approval_endpoint(
    approval_id: int,
    req: ApprovalDecisionRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user),
):
    """Approves (optionally with edited schedule details), rejects, or cancels a proposed agent write action."""
    user_id = user.id if user else 1
    row = get_approval_for_user(db, approval_id=approval_id, user_id=user_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")

    res = execute_action_approval(
        db,
        approval_id=approval_id,
        user_id=user_id,
        decision=req.decision,
        edited_preview=req.edited_preview,
    )
    if not res.get("ok") and res.get("error_code") == "ALREADY_REJECTED":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=res.get("error"))
    return ApiResponse(success=bool(res.get("ok")), data=res, message="Decision processed.")


@router.get("/tools", response_model=ApiResponse[List[Dict[str, Any]]])
def list_available_tools():
    """Lists registered safe tools and their schemas."""
    tools = get_tool_registry().list_tools()
    return ApiResponse(success=True, data=tools)


@router.post("/tools/execute", response_model=ApiResponse[Dict[str, Any]])
def execute_tool(
    req: ToolExecuteRequest,
    db: Session = Depends(get_db_session),
    user: Optional[User] = Depends(get_optional_current_user)
):
    """Directly executes a tool with Pydantic validation, user scoping, and approval gating for write tools."""
    user_id = user.id if user else 1
    reg = get_tool_registry()
    out = reg.execute_tool(
        req.tool_name,
        req.arguments,
        db=db,
        user_id=user_id,
        enforce_approval_gate=True,
        approved=req.approved,
    )
    if out.get("error_code") == "APPROVAL_REQUIRED":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=out.get("error"))
    db.commit()
    return ApiResponse(success=True, data=out)
