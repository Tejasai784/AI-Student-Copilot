"""Phase 16: Gemini Search Grounding 429 Recovery, xAI Grok Fallback, & Interactive Code IDE Tests."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import backend.main as main_mod
from models.ai_provider import (
    AIProviderManager,
    GeminiProvider,
    GrokProvider,
    _SEARCH_GROUNDING_COOLDOWN_UNTIL,
    _redact_api_secret,
)
from services.code_execution_service import (
    analyze_stdin_requirements,
    run_python_interactive_step,
)

IS_PRIME_CODE = """import math

def is_prime(n):
    if n <= 1:
        return False
    for i in range(2, int(math.sqrt(n)) + 1):
        if n % i == 0:
            return False
    return True

try:
    num = int(input("Enter an integer: "))
    if is_prime(num):
        print(f"{num} is a prime number.")
    else:
        print(f"{num} is not a prime number.")
except ValueError:
    print("Invalid input. Please enter a valid integer.")
"""


def test_gemini_search_grounding_429_retries_same_model_without_tool():
    _SEARCH_GROUNDING_COOLDOWN_UNTIL.clear()
    provider = GeminiProvider(api_key="AIzaTestKeyForGrounding429", model="gemini-3.5-flash-lite")

    with patch("google.genai.Client") as mock_cls:
        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_client.models.generate_content.side_effect = [
            Exception("429 RESOURCE_EXHAUSTED: quota exceeded for google_search"),
            SimpleNamespace(text="Paris is the capital of France.", candidates=[]),
        ]
        result = provider.generate_text("What is the capital of France?", enable_web_search=True)
        assert "Paris" in result
        assert mock_client.models.generate_content.call_count == 2
        first_call = mock_client.models.generate_content.call_args_list[0]
        second_call = mock_client.models.generate_content.call_args_list[1]
        assert first_call.kwargs["model"] == "gemini-3.5-flash-lite"
        assert second_call.kwargs["model"] == "gemini-3.5-flash-lite"
        assert getattr(first_call.kwargs["config"], "tools", None) is not None
        assert getattr(second_call.kwargs["config"], "tools", None) is None


def test_grok_provider_fallback_order_and_secret_redaction(monkeypatch):
    _SEARCH_GROUNDING_COOLDOWN_UNTIL.clear()
    monkeypatch.setenv("PREFERRED_PROVIDER", "gemini")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeGeminiKey12345")
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_BASE_URL", raising=False)
    monkeypatch.setenv("XAI_API_KEY", "xai-FakeSecretTokenValue1234567890")
    monkeypatch.setenv("GROK_API_KEY", "xai-FakeSecretTokenValue1234567890")
    monkeypatch.setenv("GROK_MODEL", "grok-3-mini")

    assert "xai-FakeSecretTokenValue1234567890" not in _redact_api_secret(
        "Auth failed with xai-FakeSecretTokenValue1234567890"
    )

    mgr = AIProviderManager()
    mgr.gemini_circuit.reset()
    mgr.grok_circuit.reset()
    mgr.openai_circuit.reset()

    assert mgr._resolve_provider_order() == ["gemini", "grok", "openai", "offline"]

    with patch.object(GeminiProvider, "generate_text", side_effect=RuntimeError("Gemini down")), \
         patch.object(GrokProvider, "generate_text", return_value="Answer from xAI Grok"):
        txt, prov_name, model_name, is_fb = mgr.generate_text_with_resilience("Explain quicksort")
        assert txt == "Answer from xAI Grok"
        assert prov_name == "Grok"
        assert model_name == "grok-3-mini"
        assert is_fb is True


def test_analyze_stdin_detects_prompts_across_all_8_languages():
    py = analyze_stdin_requirements("python", IS_PRIME_CODE)
    assert py["needs_stdin"] is True
    assert py["prompts"][0]["label"] == "Enter an integer: "
    assert py["has_loop_input"] is False

    # Commented-out input must not trigger
    py_commented = analyze_stdin_requirements("python", "# input('ignored')\nprint('hi')")
    assert py_commented["needs_stdin"] is False

    c_code = '#include <stdio.h>\nint main(){ int n; printf("Enter a number: "); scanf("%d", &n); printf("%d", n); }'
    c_res = analyze_stdin_requirements("c", c_code)
    assert c_res["needs_stdin"] is True
    assert c_res["prompts"][0]["label"] == "Enter a number: "

    cpp_code = '#include <iostream>\nint main(){ int x; std::cout << "Enter x: "; std::cin >> x; }'
    cpp_res = analyze_stdin_requirements("cpp", cpp_code)
    assert cpp_res["needs_stdin"] is True
    assert cpp_res["prompts"][0]["label"] == "Enter x: "

    java_code = 'import java.util.*; class Main{ public static void main(String[] a){ Scanner sc=new Scanner(System.in); System.out.print("Enter age: "); int x=sc.nextInt(); }}'
    java_res = analyze_stdin_requirements("java", java_code)
    assert java_res["needs_stdin"] is True
    assert java_res["prompts"][0]["label"] == "Enter age: "

    js_code = "const rl = require('readline').createInterface({}); rl.question('Name? ', (n)=>console.log(n));"
    js_res = analyze_stdin_requirements("javascript", js_code)
    assert js_res["needs_stdin"] is True

    rs_code = 'use std::io; fn main(){ let mut s = String::new(); print!("Input word: "); io::stdin().read_line(&mut s).unwrap(); }'
    rs_res = analyze_stdin_requirements("rust", rs_code)
    assert rs_res["needs_stdin"] is True
    assert rs_res["prompts"][0]["label"] == "Input word: "

    go_code = 'package main\nimport "fmt"\nfunc main(){ var n int; fmt.Print("Enter n: "); fmt.Scan(&n) }'
    go_res = analyze_stdin_requirements("go", go_code)
    assert go_res["needs_stdin"] is True
    assert go_res["prompts"][0]["label"] == "Enter n: "

    php_code = '<?php echo "Enter city: "; $c = fgets(STDIN); echo $c;'
    php_res = analyze_stdin_requirements("php", php_code)
    assert php_res["needs_stdin"] is True
    assert php_res["prompts"][0]["label"] == "Enter city: "


def test_remote_python_interactive_step_pauses_and_completes_with_mock():
    with patch("services.code_execution_service.execute_code") as mock_exec:
        mock_exec.return_value = {
            "ok": True,
            "language": "python",
            "engine_used": "Wandbox (cpython-3.13.18)",
            "status": "Accepted",
            "stdout": '<<ASIP_STDIN_PROMPT:"Enter an integer: ":END>>',
            "stderr": "",
            "compile_output": "",
            "exit_code": 0,
            "time_ms": 120.0,
        }
        step1 = run_python_interactive_step(IS_PRIME_CODE, [])
        assert step1["waiting_for_input"] is True
        assert step1["prompt"] == "Enter an integer: "

        mock_exec.return_value = {
            "ok": True,
            "language": "python",
            "engine_used": "Wandbox (cpython-3.13.18)",
            "status": "Accepted",
            "stdout": '<<ASIP_REPLAY:"Enter an integer: ":END>>36 is not a prime number.\n',
            "stderr": "",
            "compile_output": "",
            "exit_code": 0,
            "time_ms": 110.0,
        }
        step2 = run_python_interactive_step(IS_PRIME_CODE, ["36"])
        assert step2["waiting_for_input"] is False
        assert step2["stdout"] == "36 is not a prime number.\n"


def test_local_websocket_interactive_python_is_prime(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("CODE_IDE_ALLOW_LOCAL_INTERACTIVE", "true")

    with TestClient(main_mod.app) as client:
        with client.websocket_connect("/api/v1/code/ws/interactive") as ws:
            ws.send_json({"type": "start", "language": "python", "code": IS_PRIME_CODE})
            collected = ""
            sent_input = False
            exit_msg = None
            for _ in range(40):
                msg = ws.receive_json()
                if msg["type"] == "stdout":
                    collected += msg["data"]
                    if "Enter an integer:" in collected and not sent_input:
                        sent_input = True
                        ws.send_json({"type": "stdin", "data": "36\n"})
                elif msg["type"] == "exit":
                    exit_msg = msg
                    break
            assert sent_input is True
            assert "36 is not a prime number." in collected
            assert exit_msg is not None
            assert exit_msg["exit_code"] == 0
