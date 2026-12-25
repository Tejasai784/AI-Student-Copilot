"""Safe Python Execution Sandbox Tool.
Executes short educational Python code snippets in a restricted execution context.
Enforces AST security checks, strict timeout limits (3 seconds), and captures stdout/stderr.
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from typing import Dict, Any, List
from tools.registry import BaseTool


import tempfile
from tools.schemas import PythonSandboxInput

FORBIDDEN_MODULES = {
    "os", "sys", "subprocess", "socket", "requests", "urllib", "urllib3",
    "http", "shutil", "pathlib", "ctypes", "builtins", "__builtin__",
    "posix", "nt", "_thread", "threading", "multiprocessing", "asyncio",
    "signal", "pty", "commands", "pickle", "shelve", "webbrowser",
    "importlib", "inspect", "linecache", "gc", "code", "codeop"
}

FORBIDDEN_CALLS = {
    "open", "exec", "eval", "compile", "getattr", "setattr",
    "delattr", "__import__", "globals", "locals", "exit", "quit",
    "input", "breakpoint", "help", "memoryview"
}

FORBIDDEN_ATTRIBUTES = {
    "__subclasses__", "__bases__", "__class__", "__globals__",
    "__code__", "__closure__", "__dict__", "__builtins__",
    "__import__", "__loader__", "__spec__", "__package__"
}


def _validate_ast_safety(tree: ast.AST) -> List[str]:
    """Inspects AST nodes and flags forbidden imports, dangerous calls, and introspection escapes."""
    violations = []
    for node in ast.walk(tree):
        # Check imports
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_pkg = alias.name.split(".")[0]
                if root_pkg in FORBIDDEN_MODULES:
                    violations.append(f"Importing forbidden module: '{alias.name}'")
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root_pkg = node.module.split(".")[0]
                if root_pkg in FORBIDDEN_MODULES:
                    violations.append(f"Importing from forbidden module: '{node.module}'")
        # Check forbidden built-in calls
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                if node.func.id in FORBIDDEN_CALLS:
                    violations.append(f"Forbidden function call: '{node.func.id}()'")
            elif isinstance(node.func, ast.Attribute):
                if node.func.attr in FORBIDDEN_ATTRIBUTES:
                    violations.append(f"Forbidden introspective attribute access: '{node.func.attr}'")
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTRIBUTES:
                violations.append(f"Forbidden introspective attribute access: '{node.attr}'")

    return violations


class PythonSandboxTool(BaseTool):
    name = "python_sandbox"
    description = "Safely executes educational Python code snippets in an isolated environment with strict timeout (3s) and captures output."
    args_model = PythonSandboxInput
    parameters_schema = {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "Python source code to execute and test."
            }
        },
        "required": ["code"]
    }

    def execute(self, code: str, timeout_seconds: float = 3.0, **kwargs) -> Dict[str, Any]:
        src = (code or "").strip()
        if not src:
            return {"ok": False, "error": "No Python code provided."}

        # 1. Parse and validate AST
        try:
            tree = ast.parse(src)
        except SyntaxError as syn_err:
            return {
                "ok": False,
                "error": f"SyntaxError on line {syn_err.lineno}: {syn_err.msg}",
                "stdout": "",
                "stderr": str(syn_err)
            }

        violations = _validate_ast_safety(tree)
        if violations:
            return {
                "ok": False,
                "error": f"Security restriction: {'; '.join(violations)}",
                "stdout": "",
                "stderr": "Execution blocked due to security policies."
            }

        # 2. Execute AST-validated code inside an isolated subprocess with stripped env & hard OS kill on timeout
        runner_code = (
            "import json, math, collections, itertools, re, sys\n"
            "safe_globals = {\n"
            "    '__builtins__': {\n"
            "        'abs': abs, 'all': all, 'any': any, 'bin': bin, 'bool': bool,\n"
            "        'dict': dict, 'divmod': divmod, 'enumerate': enumerate,\n"
            "        'filter': filter, 'float': float, 'format': format, 'hex': hex,\n"
            "        'int': int, 'isinstance': isinstance, 'issubclass': issubclass,\n"
            "        'iter': iter, 'len': len, 'list': list, 'map': map, 'max': max,\n"
            "        'min': min, 'next': next, 'oct': oct, 'ord': ord, 'pow': pow,\n"
            "        'print': print, 'range': range, 'reversed': reversed,\n"
            "        'round': round, 'set': set, 'slice': slice, 'sorted': sorted,\n"
            "        'str': str, 'sum': sum, 'tuple': tuple, 'zip': zip,\n"
            "        'Exception': Exception, 'ValueError': ValueError, 'TypeError': TypeError,\n"
            "        'IndexError': IndexError, 'KeyError': KeyError, 'ZeroDivisionError': ZeroDivisionError,\n"
            "        'True': True, 'False': False, 'None': None,\n"
            "    },\n"
            "    'math': math, 'collections': collections, 'itertools': itertools, 're': re,\n"
            "}\n"
            "src = sys.stdin.read()\n"
            "try:\n"
            "    exec(compile(src, '<student_sandbox>', 'exec'), safe_globals, {})\n"
            "except Exception as exc:\n"
            "    sys.stderr.write(f'{type(exc).__name__}: {exc}')\n"
            "    sys.exit(2)\n"
        )
        stripped_env: Dict[str, str] = {}
        for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
            if k in os.environ:
                stripped_env[k] = os.environ[k]

        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-c", runner_code],
                input=src,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env=stripped_env,
            )
        except subprocess.TimeoutExpired as t_exc:
            partial_out = (
                t_exc.stdout.decode("utf-8", errors="replace")
                if isinstance(t_exc.stdout, bytes)
                else (t_exc.stdout or "")
            )
            return {
                "ok": False,
                "error": f"Execution timed out ({timeout_seconds}s limit exceeded). Possible infinite loop.",
                "stdout": partial_out,
                "stderr": "Timeout expired.",
            }

        out_str = proc.stdout or ""
        err_str = (proc.stderr or "").strip()
        if proc.returncode != 0:
            err_msg = err_str or f"Process exited with code {proc.returncode}"
            return {
                "ok": False,
                "error": err_msg,
                "stdout": out_str,
                "stderr": err_msg,
            }

        return {
            "ok": True,
            "stdout": out_str,
            "stderr": err_str,
            "summary": "Executed successfully with 0 errors.",
        }
