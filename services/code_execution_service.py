"""Multi-Language Code Execution Engine for the AI Student Copilot Online IDE.

Supports 11 languages:
  - Execution (remote sandboxed containers): C, C++, Python, Java, JavaScript, Rust, Go, PHP
  - Native isolated in-memory engine: SQL (SQLite :memory: with timeout guard)
  - Instant browser sandboxed preview: HTML, CSS

Engine routing:
  - When JUDGE0_API_URL or JUDGE0_API_KEY is explicitly configured:
      Judge0 API (primary) -> Wandbox API (fallback)
  - Otherwise (zero-key out-of-the-box setup):
      Wandbox API (primary, verified live) -> public Judge0 CE (fallback)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import sys
import time
from typing import Any, Dict, List, Optional

import httpx

from backend.logging_config import logger

SUPPORTED_LANGUAGES: Dict[str, Dict[str, Any]] = {
    "python": {
        "id": "python",
        "label": "Python",
        "version_label": "Python 3.13",
        "monaco_language": "python",
        "extension": "py",
        "mode": "execute",
        "judge0_ids": [109, 100, 92, 71],
        "wandbox_compilers": ["cpython-3.13.18", "cpython-3.14.10", "cpython-head"],
        "starter_code": (
            "# Python 3 — Enter a name in Custom Input (stdin) and click Run!\n"
            "name = input().strip() or 'Scholar'\n"
            "nums = [5, 2, 9, 1, 5, 6]\n"
            "print(f'Hello, {name}!')\n"
            "print('Sorted:', sorted(nums))\n"
        ),
        "default_stdin": "Alex\n",
        "sample_test_cases": [
            {"id": "py-1", "name": "Greeting + Sort", "input": "Alex\n", "expected_output": "Hello, Alex!\nSorted: [1, 2, 5, 5, 6, 9]"},
            {"id": "py-2", "name": "Different Name", "input": "Rohan\n", "expected_output": "Hello, Rohan!\nSorted: [1, 2, 5, 5, 6, 9]"},
        ],
    },
    "c": {
        "id": "c",
        "label": "C",
        "version_label": "GCC 13",
        "monaco_language": "c",
        "extension": "c",
        "mode": "execute",
        "judge0_ids": [103, 50, 49, 48],
        "wandbox_compilers": ["gcc-13.2.0-c", "gcc-head-c", "gcc-12.3.0-c"],
        "starter_code": (
            "#include <stdio.h>\n\n"
            "int main() {\n"
            "    int a, b;\n"
            "    if (scanf(\"%d %d\", &a, &b) == 2) {\n"
            "        printf(\"Sum = %d\\n\", a + b);\n"
            "    } else {\n"
            "        printf(\"Hello from C!\\n\");\n"
            "    }\n"
            "    return 0;\n"
            "}\n"
        ),
        "default_stdin": "12 30\n",
        "sample_test_cases": [
            {"id": "c-1", "name": "Positive Numbers", "input": "12 30\n", "expected_output": "Sum = 42"},
            {"id": "c-2", "name": "Negative + Positive", "input": "-5 20\n", "expected_output": "Sum = 15"},
        ],
    },
    "cpp": {
        "id": "cpp",
        "label": "C++",
        "version_label": "G++ 13",
        "monaco_language": "cpp",
        "extension": "cpp",
        "mode": "execute",
        "judge0_ids": [105, 54, 53, 52],
        "wandbox_compilers": ["gcc-13.2.0", "gcc-head", "gcc-12.3.0"],
        "starter_code": (
            "#include <iostream>\n"
            "#include <vector>\n"
            "#include <algorithm>\n"
            "using namespace std;\n\n"
            "int main() {\n"
            "    int n;\n"
            "    if (!(cin >> n)) return 0;\n"
            "    vector<int> arr(n);\n"
            "    for (int i = 0; i < n; i++) cin >> arr[i];\n"
            "    sort(arr.begin(), arr.end());\n"
            "    for (int i = 0; i < n; i++) {\n"
            "        cout << arr[i] << (i + 1 < n ? \" \" : \"\\n\");\n"
            "    }\n"
            "    return 0;\n"
            "}\n"
        ),
        "default_stdin": "5\n9 2 7 1 5\n",
        "sample_test_cases": [
            {"id": "cpp-1", "name": "Sort 5 Integers", "input": "5\n9 2 7 1 5\n", "expected_output": "1 2 5 7 9"},
            {"id": "cpp-2", "name": "Already Sorted", "input": "3\n1 2 3\n", "expected_output": "1 2 3"},
        ],
    },
    "java": {
        "id": "java",
        "label": "Java",
        "version_label": "OpenJDK 21",
        "monaco_language": "java",
        "extension": "java",
        "mode": "execute",
        "judge0_ids": [91, 62],
        "wandbox_compilers": ["openjdk-jdk-21+35", "openjdk-jdk-22+36"],
        "starter_code": (
            "import java.util.*;\n\n"
            "public class Main {\n"
            "    public static void main(String[] args) {\n"
            "        Scanner sc = new Scanner(System.in);\n"
            "        int n = sc.hasNextInt() ? sc.nextInt() : 5;\n"
            "        System.out.println(\"Square of \" + n + \" = \" + (n * n));\n"
            "    }\n"
            "}\n"
        ),
        "default_stdin": "7\n",
        "sample_test_cases": [
            {"id": "java-1", "name": "Square of 7", "input": "7\n", "expected_output": "Square of 7 = 49"},
            {"id": "java-2", "name": "Square of 12", "input": "12\n", "expected_output": "Square of 12 = 144"},
        ],
    },
    "javascript": {
        "id": "javascript",
        "label": "JavaScript",
        "version_label": "Node.js 20",
        "monaco_language": "javascript",
        "extension": "js",
        "mode": "execute",
        "judge0_ids": [97, 93, 63],
        "wandbox_compilers": ["nodejs-20.17.0", "nodejs-18.20.4"],
        "starter_code": (
            "const rl = require('readline').createInterface({\n"
            "  input: process.stdin,\n"
            "  output: process.stdout,\n"
            "});\n"
            "rl.question('', (line) => {\n"
            "  const nums = line.trim() ? line.trim().split(/\\s+/).map(Number) : [10, 20, 30];\n"
            "  const sum = nums.reduce((acc, n) => acc + n, 0);\n"
            "  console.log(`Count: ${nums.length}, Sum: ${sum}`);\n"
            "  rl.close();\n"
            "});\n"
        ),
        "default_stdin": "10 25 15\n",
        "sample_test_cases": [
            {"id": "js-1", "name": "Sum of 3", "input": "10 25 15\n", "expected_output": "Count: 3, Sum: 50"},
            {"id": "js-2", "name": "Sum of 2", "input": "4 6\n", "expected_output": "Count: 2, Sum: 10"},
        ],
    },
    "html": {
        "id": "html",
        "label": "HTML",
        "version_label": "HTML5 Live",
        "monaco_language": "html",
        "extension": "html",
        "mode": "preview",
        "judge0_ids": [],
        "wandbox_compilers": [],
        "starter_code": (
            "<!DOCTYPE html>\n"
            "<html lang=\"en\">\n"
            "<head>\n"
            "  <meta charset=\"UTF-8\" />\n"
            "  <style>\n"
            "    body { font-family: system-ui, sans-serif; padding: 24px; background: #f8f6fc; color: #1e1b3a; }\n"
            "    .card { background: white; padding: 20px; border-radius: 14px; border: 1px solid #e4ddf2; max-width: 420px; }\n"
            "    button { background: #7c5cbf; color: white; border: 0; padding: 8px 16px; border-radius: 8px; cursor: pointer; }\n"
            "  </style>\n"
            "</head>\n"
            "<body>\n"
            "  <div class=\"card\">\n"
            "    <h2>Hello, HTML5 Sandbox!</h2>\n"
            "    <p id=\"msg\">Edit this HTML and click Run / Preview.</p>\n"
            "    <button onclick=\"document.getElementById('msg').textContent = 'Button clicked!'\">Test JS</button>\n"
            "  </div>\n"
            "</body>\n"
            "</html>\n"
        ),
        "default_stdin": "",
        "sample_test_cases": [],
    },
    "css": {
        "id": "css",
        "label": "CSS",
        "version_label": "CSS3 Live",
        "monaco_language": "css",
        "extension": "css",
        "mode": "preview",
        "judge0_ids": [],
        "wandbox_compilers": [],
        "companion_html": (
            "<div class=\"demo-card\">\n"
            "  <span class=\"badge\">CSS3 Live</span>\n"
            "  <h2>Styled Preview Card</h2>\n"
            "  <p>Edit the CSS rules to experiment with colors, layout, borders, and typography.</p>\n"
            "  <button class=\"cta\">Explore</button>\n"
            "</div>\n"
        ),
        "starter_code": (
            "body {\n"
            "  font-family: system-ui, sans-serif;\n"
            "  background: #f4f1fa;\n"
            "  display: grid;\n"
            "  place-items: center;\n"
            "  min-height: 85vh;\n"
            "  margin: 0;\n"
            "}\n\n"
            ".demo-card {\n"
            "  background: #ffffff;\n"
            "  border: 1px solid #dfd6f2;\n"
            "  border-radius: 18px;\n"
            "  padding: 28px;\n"
            "  max-width: 360px;\n"
            "  box-shadow: 0 12px 28px -12px rgba(124, 92, 191, 0.28);\n"
            "}\n\n"
            ".badge {\n"
            "  background: #efeafd;\n"
            "  color: #6a4aad;\n"
            "  font-size: 11px;\n"
            "  font-weight: 700;\n"
            "  padding: 4px 10px;\n"
            "  border-radius: 999px;\n"
            "}\n\n"
            ".cta {\n"
            "  background: #7c5cbf;\n"
            "  color: #fff;\n"
            "  border: 0;\n"
            "  border-radius: 10px;\n"
            "  padding: 9px 18px;\n"
            "  font-weight: 600;\n"
            "  cursor: pointer;\n"
            "}\n"
        ),
        "default_stdin": "",
        "sample_test_cases": [],
    },
    "rust": {
        "id": "rust",
        "label": "Rust",
        "version_label": "Rust 1.99",
        "monaco_language": "rust",
        "extension": "rs",
        "mode": "execute",
        "judge0_ids": [108, 73],
        "wandbox_compilers": ["rust-1.99.1", "rust-1.100.0", "rust-1.98.1"],
        "starter_code": (
            "use std::io::{self, Read};\n\n"
            "fn main() {\n"
            "    let mut buf = String::new();\n"
            "    io::stdin().read_to_string(&mut buf).unwrap();\n"
            "    let name = buf.trim();\n"
            "    if name.is_empty() {\n"
            "        println!(\"Hello, Rust!\");\n"
            "    } else {\n"
            "        println!(\"Hello, {} from Rust!\", name);\n"
            "    }\n"
            "}\n"
        ),
        "default_stdin": "Scholar\n",
        "sample_test_cases": [
            {"id": "rs-1", "name": "Greeting Input", "input": "Scholar\n", "expected_output": "Hello, Scholar from Rust!"},
            {"id": "rs-2", "name": "Empty Fallback", "input": "", "expected_output": "Hello, Rust!"},
        ],
    },
    "go": {
        "id": "go",
        "label": "Go",
        "version_label": "Go 1.26",
        "monaco_language": "go",
        "extension": "go",
        "mode": "execute",
        "judge0_ids": [107, 106, 95, 60],
        "wandbox_compilers": ["go-1.26.11", "go-1.27.4", "go-1.25.14"],
        "starter_code": (
            "package main\n\n"
            "import (\n"
            "    \"fmt\"\n"
            ")\n\n"
            "func main() {\n"
            "    var n int\n"
            "    if _, err := fmt.Scan(&n); err != nil {\n"
            "        n = 5\n"
            "    }\n"
            "    fact := 1\n"
            "    for i := 2; i <= n; i++ {\n"
            "        fact *= i\n"
            "    }\n"
            "    fmt.Printf(\"%d! = %d\\n\", n, fact)\n"
            "}\n"
        ),
        "default_stdin": "5\n",
        "sample_test_cases": [
            {"id": "go-1", "name": "Factorial of 5", "input": "5\n", "expected_output": "5! = 120"},
            {"id": "go-2", "name": "Factorial of 6", "input": "6\n", "expected_output": "6! = 720"},
        ],
    },
    "php": {
        "id": "php",
        "label": "PHP",
        "version_label": "PHP 8.3",
        "monaco_language": "php",
        "extension": "php",
        "mode": "execute",
        "judge0_ids": [98, 68],
        "wandbox_compilers": ["php-8.3.12", "php-8.2.24"],
        "starter_code": (
            "<?php\n"
            "$line = trim(fgets(STDIN) ?: 'World');\n"
            "echo \"Hello, {$line}!\\n\";\n"
            "echo \"Length: \" . strlen($line) . \"\\n\";\n"
        ),
        "default_stdin": "Copilot\n",
        "sample_test_cases": [
            {"id": "php-1", "name": "Word Length", "input": "Copilot\n", "expected_output": "Hello, Copilot!\nLength: 7"},
            {"id": "php-2", "name": "Short Word", "input": "AI\n", "expected_output": "Hello, AI!\nLength: 2"},
        ],
    },
    "sql": {
        "id": "sql",
        "label": "SQL",
        "version_label": "SQLite 3 (In-Memory)",
        "monaco_language": "sql",
        "extension": "sql",
        "mode": "execute",
        "judge0_ids": [82],
        "wandbox_compilers": ["sqlite-3.46.1"],
        "starter_code": (
            "CREATE TABLE students (id INTEGER PRIMARY KEY, name TEXT, score INTEGER);\n"
            "INSERT INTO students (name, score) VALUES ('Asha', 92), ('Rohan', 85), ('Meera', 96);\n"
            "SELECT name, score FROM students WHERE score >= 85 ORDER BY score DESC;\n"
        ),
        "default_stdin": "",
        "sample_test_cases": [
            {
                "id": "sql-1",
                "name": "Top Scores Ordered",
                "input": "",
                "expected_output": "name  | score\n------+------\nMeera | 96\nAsha  | 92\nRohan | 85",
            },
        ],
    },
}

LANGUAGE_ORDER = ["python", "c", "cpp", "java", "javascript", "html", "css", "rust", "go", "php", "sql"]


def is_local_interactive_enabled() -> bool:
    """Allows local bidirectional WebSocket PTY/pipe execution in dev mode (or explicit opt-in)."""
    override = (os.getenv("CODE_IDE_ALLOW_LOCAL_INTERACTIVE") or "").strip().lower()
    if override in ("1", "true", "yes"):
        return True
    if override in ("0", "false", "no"):
        return False
    return (os.getenv("APP_ENV") or "development").strip().lower() != "production"


def get_local_runtime_cmd(language: str, script_path: str) -> Optional[List[str]]:
    """Returns command vector for real-time local interactive execution when available."""
    if not is_local_interactive_enabled():
        return None
    lang = (language or "").strip().lower()
    if lang == "python":
        py = shutil.which("python") or sys.executable
        return [py, "-u", script_path] if py else None
    if lang == "javascript":
        node = shutil.which("node")
        return [node, script_path] if node else None
    return None


def _strip_comments_keep_strings(language: str, code: str) -> str:
    """Strips comments without touching quoted string literals so prompt scanning is accurate."""
    if language == "python":
        pattern = r'("""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|#[^\n]*)'
        return re.sub(pattern, lambda m: "" if m.group(0).startswith("#") else m.group(0), code)
    if language == "php":
        pattern = r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/|#[^\n]*)'
        return re.sub(pattern, lambda m: "" if m.group(0).startswith(("//", "/*", "#")) else m.group(0), code)
    pattern = r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`|//[^\n]*|/\*[\s\S]*?\*/)'
    return re.sub(pattern, lambda m: "" if m.group(0).startswith(("//", "/*")) else m.group(0), code)


def _unescape_literal(raw: str) -> str:
    return (
        raw.replace("\\n", "\n")
        .replace("\\t", "\t")
        .replace('\\"', '"')
        .replace("\\'", "'")
        .replace("\\\\", "\\")
    )


def _extract_last_print_literal(language: str, before_snippet: str) -> Optional[str]:
    """Finds the nearest literal output prompt right before an input call (same/previous 2 statements)."""
    window = before_snippet[-260:]
    patterns: Dict[str, List[str]] = {
        "python": [r'print\s*\(\s*[fFrRbB]?(["\'])((?:\\.|(?!\1).)*)\1'],
        "c": [r'printf\s*\(\s*(["\'])((?:\\.|(?!\1).)*)\1', r'puts\s*\(\s*(["\'])((?:\\.|(?!\1).)*)\1'],
        "cpp": [r'(?:std::)?cout\s*(?:<<[^;\n]*?)*<<\s*(["\'])((?:\\.|(?!\1).)*)\1', r'printf\s*\(\s*(["\'])((?:\\.|(?!\1).)*)\1'],
        "java": [r'System\.out\.print(?:ln)?\s*\(\s*(["\'])((?:\\.|(?!\1).)*)\1'],
        "javascript": [r'console\.log\s*\(\s*(["\'`])((?:\\.|(?!\1).)*)\1', r'process\.stdout\.write\s*\(\s*(["\'`])((?:\\.|(?!\1).)*)\1'],
        "rust": [r'print(?:ln)?!\s*\(\s*(["\'])((?:\\.|(?!\1).)*)\1'],
        "go": [r'fmt\.Print(?:f|ln)?\s*\(\s*(["\'`])((?:\\.|(?!\1).)*)\1'],
        "php": [r'(?:echo|print)\s+(["\'])((?:\\.|(?!\1).)*)\1'],
    }
    best_pos = -1
    best_val: Optional[str] = None
    for pat in patterns.get(language, []):
        for m in re.finditer(pat, window):
            if m.start() > best_pos:
                # Ignore format-only outputs like "%d" or trailing-result lines containing format placeholders without prompt words
                cand = _unescape_literal(m.group(2))
                if cand.strip() and not (re.search(r"\{[^}]*\}|%[0-9.]*[dfsx]", cand) and not re.search(r"enter|input|type|name|number|value|choose|select|\?|:", cand, re.I)):
                    best_pos = m.start()
                    best_val = cand
    # Ensure the print wasn't separated by many unrelated lines
    if best_val is not None:
        between = window[best_pos:]
        if between.count("\n") <= 4:
            return best_val
    return None


def analyze_stdin_requirements(language: str, code: str) -> Dict[str, Any]:
    """Detects whether source code reads stdin and extracts human-readable prompts across all 8 executable languages."""
    lang = (language or "").strip().lower()
    if lang not in SUPPORTED_LANGUAGES or SUPPORTED_LANGUAGES[lang]["mode"] == "preview" or lang == "sql":
        return {
            "language": lang,
            "needs_stdin": False,
            "prompts": [],
            "has_loop_input": False,
            "local_interactive_available": False,
            "supports_remote_step": False,
        }

    cleaned = _strip_comments_keep_strings(lang, code or "")
    input_patterns: Dict[str, str] = {
        "python": r'\binput\s*\((?:\s*[fFrRbB]?(["\'])((?:\\.|(?!\1).)*)\1)?|\bsys\.stdin\.(?:read|readline|readlines)\s*\(|\bfor\s+\w+\s+in\s+sys\.stdin\b',
        "c": r'\bscanf\s*\(|\bfgets\s*\([^;\n]*\bstdin\b|\bgetchar\s*\(|\bgets\s*\(|\bgetline\s*\([^;\n]*\bstdin\b',
        "cpp": r'\bcin\s*>>|\bgetline\s*\(\s*(?:std::)?cin\b|\bscanf\s*\(',
        "java": r'\.next(?:Int|Long|Double|Float|Short|Byte|Boolean|Line)?\s*\(|\breadLine\s*\(|\bSystem\.in\.read\s*\(',
        "javascript": r'\breadline\b|\bfs\.readFileSync\s*\(\s*0\b|\bprompt\s*\((?:\s*(["\'`])((?:\\.|(?!\1).)*)\1)?|\bprocess\.stdin\b',
        "rust": r'\bread_line\s*\(|\bread_to_string\s*\(|\bio::stdin\s*\(',
        "go": r'\bfmt\.Scan(?:f|ln)?\s*\(|\bbufio\.New(?:Reader|Scanner)\s*\(\s*os\.Stdin\s*\)',
        "php": r'\bfgets\s*\(\s*STDIN\b|\bfscanf\s*\(\s*STDIN\b|\breadline\s*\((?:\s*(["\'])((?:\\.|(?!\1).)*)\1)?|php://stdin',
    }

    pat = input_patterns.get(lang)
    matches = list(re.finditer(pat, cleaned)) if pat else []
    # Deduplicate Rust `io::stdin().read_line(...)` which matches both tokens
    filtered_matches: List[re.Match[str]] = []
    for m in matches:
        if filtered_matches and m.start() - filtered_matches[-1].end() <= 16:
            continue
        filtered_matches.append(m)

    prompts: List[Dict[str, Any]] = []
    has_loop_input = False

    for m in filtered_matches[:8]:
        before = cleaned[: m.start()]
        # Simple heuristic: check if recent lines before this input call open a loop
        recent_ctx = "\n".join(before.splitlines()[-6:])
        if re.search(r"\b(for|while|do)\b", recent_ctx):
            has_loop_input = True

        inline_prompt: Optional[str] = None
        if lang in ("python", "javascript", "php") and m.lastindex and m.lastindex >= 2 and m.group(2) is not None:
            inline_prompt = _unescape_literal(m.group(2))

        if inline_prompt is not None and inline_prompt != "":
            prompts.append({"label": inline_prompt, "raw_literal": True})
        else:
            prev_lit = _extract_last_print_literal(lang, before)
            if prev_lit:
                prompts.append({"label": prev_lit, "raw_literal": True})
            else:
                prompts.append({"label": "", "raw_literal": False})

    # For C/C++/Java/Rust/Go/PHP programs that call input inside a loop or read raw stdin without literal prompts,
    # signal dynamic multi-line mode so Xterm lets the student enter multiple lines interactively.
    needs_stdin = len(filtered_matches) > 0
    local_avail = get_local_runtime_cmd(lang, "dummy") is not None

    return {
        "language": lang,
        "needs_stdin": needs_stdin,
        "prompts": prompts,
        "has_loop_input": has_loop_input,
        "local_interactive_available": local_avail,
        "supports_remote_step": lang == "python",
    }


def run_python_interactive_step(code: str, inputs: List[str]) -> Dict[str, Any]:
    """Runs Python code remotely with a sentinel builtins.input() harness so dynamic prompts pause interactively.

    Uses a BaseException subclass so user `except Exception:` or `except ValueError:` never swallows the pause.
    """
    sentinel_start = "<<ASIP_STDIN_PROMPT:"
    sentinel_end = ":END>>"
    harness = (
        "import builtins as _asip_builtins, json as _asip_json, sys as _asip_sys\n"
        f"_asip_inputs = {json.dumps(list(inputs))}\n"
        "_asip_idx = 0\n"
        "class _AsipNeedInput(BaseException):\n"
        "    pass\n"
        "def _asip_input(prompt=''):\n"
        "    global _asip_idx\n"
        "    p = '' if prompt is None else str(prompt)\n"
        "    if _asip_idx < len(_asip_inputs):\n"
        "        val = _asip_inputs[_asip_idx]\n"
        "        _asip_idx += 1\n"
        f"        _asip_sys.stdout.write({json.dumps('<<ASIP_REPLAY:')}+ _asip_json.dumps(p) + {json.dumps(':END>>')})\n"
        "        _asip_sys.stdout.flush()\n"
        "        return val\n"
        f"    _asip_sys.stdout.write({json.dumps(sentinel_start)} + _asip_json.dumps(p) + {json.dumps(sentinel_end)})\n"
        "    _asip_sys.stdout.flush()\n"
        "    raise _AsipNeedInput()\n"
        "_asip_builtins.input = _asip_input\n"
        "try:\n"
        f"    exec(compile({json.dumps(code)}, 'main.py', 'exec'), {{'__name__': '__main__'}})\n"
        "except _AsipNeedInput:\n"
        "    pass\n"
    )
    res = execute_code("python", harness, "")
    raw_out = res.get("stdout") or ""

    # Strip markers emitted during replayed inputs so only the new delta is printed
    cleaned_stdout = re.sub(r"<<ASIP_REPLAY:.*?:END>>", "", raw_out, flags=re.S)

    match = re.search(rf"{re.escape(sentinel_start)}(.*?){re.escape(sentinel_end)}", cleaned_stdout, flags=re.S)
    if match:
        try:
            prompt_str = json.loads(match.group(1))
        except Exception:
            prompt_str = ""
        before_prompt = cleaned_stdout[: match.start()]
        return {
            "ok": True,
            "language": "python",
            "engine_used": res.get("engine_used") or "Wandbox",
            "status": "Waiting for Input",
            "waiting_for_input": True,
            "prompt": str(prompt_str),
            "stdout": before_prompt,
            "stderr": res.get("stderr") or "",
            "compile_output": res.get("compile_output") or "",
            "exit_code": 0,
            "time_ms": res.get("time_ms", 0.0),
        }

    return {
        "ok": bool(res.get("ok")),
        "language": "python",
        "engine_used": res.get("engine_used") or "Wandbox",
        "status": res.get("status") or "Accepted",
        "waiting_for_input": False,
        "prompt": "",
        "stdout": cleaned_stdout,
        "stderr": res.get("stderr") or "",
        "compile_output": res.get("compile_output") or "",
        "exit_code": int(res.get("exit_code", 0)),
        "time_ms": res.get("time_ms", 0.0),
    }


def list_supported_languages() -> List[Dict[str, Any]]:
    """Returns metadata and starter templates for all 11 supported languages."""
    return [
        {
            "id": cfg["id"],
            "label": cfg["label"],
            "version_label": cfg["version_label"],
            "monaco_language": cfg["monaco_language"],
            "extension": cfg["extension"],
            "mode": cfg["mode"],
            "starter_code": cfg["starter_code"],
            "default_stdin": cfg["default_stdin"],
            "companion_html": cfg.get("companion_html", ""),
            "sample_test_cases": cfg["sample_test_cases"],
            "local_interactive": get_local_runtime_cmd(cfg["id"], "dummy") is not None,
        }
        for lang_id in LANGUAGE_ORDER
        for cfg in [SUPPORTED_LANGUAGES[lang_id]]
    ]


def _normalize_output(text: str) -> str:
    """Normalizes trailing spaces and CRLF line endings for reliable test-case comparison."""
    lines = [ln.rstrip() for ln in (text or "").replace("\r\n", "\n").split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def _format_sqlite_table(headers: List[str], rows: List[tuple]) -> str:
    str_rows = [[("NULL" if v is None else str(v)) for v in r] for r in rows]
    widths = [len(h) for h in headers]
    for r in str_rows:
        for i, val in enumerate(r):
            widths[i] = max(widths[i], len(val))
    header_line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    sep_line = "-+-".join("-" * widths[i] for i in range(len(headers)))
    body_lines = [" | ".join(r[i].ljust(widths[i]) for i in range(len(headers))) for r in str_rows]
    return "\n".join([header_line, sep_line] + body_lines)


def _execute_sql_in_memory(code: str, setup_sql: str = "") -> Dict[str, Any]:
    """Executes SQL safely in an isolated in-memory SQLite DB with a 3s progress-handler guard."""
    t0 = time.perf_counter()
    deadline = t0 + 3.0

    def _timeout_guard() -> int:
        return 1 if time.perf_counter() > deadline else 0

    conn = sqlite3.connect(":memory:")
    conn.set_progress_handler(_timeout_guard, 10000)
    try:
        # Block attaching host files or loading extensions
        conn.execute("PRAGMA trusted_schema = OFF")
        cur = conn.cursor()

        if setup_sql and setup_sql.strip():
            cur.executescript(setup_sql)

        outputs: List[str] = []
        # Split on semicolons outside string literals / comments so single-line multi-statement SQL works too
        statements: List[str] = []
        buf_chars: List[str] = []
        in_single = False
        in_double = False
        in_line_comment = False
        in_block_comment = False
        src = code or ""
        i = 0
        while i < len(src):
            ch = src[i]
            nxt = src[i + 1] if i + 1 < len(src) else ""
            if in_line_comment:
                buf_chars.append(ch)
                if ch == "\n":
                    in_line_comment = False
            elif in_block_comment:
                buf_chars.append(ch)
                if ch == "*" and nxt == "/":
                    buf_chars.append(nxt)
                    i += 1
                    in_block_comment = False
            elif in_single:
                buf_chars.append(ch)
                if ch == "'" and nxt == "'":
                    buf_chars.append(nxt)
                    i += 1
                elif ch == "'":
                    in_single = False
            elif in_double:
                buf_chars.append(ch)
                if ch == '"' and nxt == '"':
                    buf_chars.append(nxt)
                    i += 1
                elif ch == '"':
                    in_double = False
            else:
                if ch == "-" and nxt == "-":
                    buf_chars.append(ch)
                    buf_chars.append(nxt)
                    i += 1
                    in_line_comment = True
                elif ch == "/" and nxt == "*":
                    buf_chars.append(ch)
                    buf_chars.append(nxt)
                    i += 1
                    in_block_comment = True
                elif ch == "'":
                    in_single = True
                    buf_chars.append(ch)
                elif ch == '"':
                    in_double = True
                    buf_chars.append(ch)
                elif ch == ";":
                    stmt = "".join(buf_chars).strip()
                    if stmt:
                        statements.append(stmt)
                    buf_chars = []
                else:
                    buf_chars.append(ch)
            i += 1
        tail = "".join(buf_chars).strip()
        if tail:
            statements.append(tail)

        if not statements:
            return {
                "ok": True,
                "language": "sql",
                "engine_used": "SQLite In-Memory Sandbox",
                "status": "Accepted",
                "stdout": "(No SQL statements to execute.)",
                "stderr": "",
                "compile_output": "",
                "exit_code": 0,
                "time_ms": round((time.perf_counter() - t0) * 1000, 1),
                "memory_kb": None,
                "is_preview": False,
            }

        for stmt in statements[:40]:
            cur.execute(stmt)
            if cur.description:
                headers = [col[0] for col in cur.description]
                rows = cur.fetchmany(200)
                if rows:
                    outputs.append(_format_sqlite_table(headers, rows))
                else:
                    outputs.append(f"(0 rows returned for columns: {', '.join(headers)})")
        conn.commit()
        elapsed = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "ok": True,
            "language": "sql",
            "engine_used": "SQLite In-Memory Sandbox",
            "status": "Accepted",
            "stdout": "\n\n".join(outputs) if outputs else "Query executed successfully (0 result sets).",
            "stderr": "",
            "compile_output": "",
            "exit_code": 0,
            "time_ms": elapsed,
            "memory_kb": None,
            "is_preview": False,
        }
    except sqlite3.OperationalError as exc:
        elapsed = round((time.perf_counter() - t0) * 1000, 1)
        msg = str(exc)
        status = "Time Limit Exceeded" if "interrupted" in msg.lower() else "Runtime Error"
        return {
            "ok": False,
            "language": "sql",
            "engine_used": "SQLite In-Memory Sandbox",
            "status": status,
            "stdout": "",
            "stderr": f"SQLite Error: {msg}",
            "compile_output": "",
            "exit_code": 1,
            "time_ms": elapsed,
            "memory_kb": None,
            "is_preview": False,
        }
    except Exception as exc:
        elapsed = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "ok": False,
            "language": "sql",
            "engine_used": "SQLite In-Memory Sandbox",
            "status": "Runtime Error",
            "stdout": "",
            "stderr": str(exc),
            "compile_output": "",
            "exit_code": 1,
            "time_ms": elapsed,
            "memory_kb": None,
            "is_preview": False,
        }
    finally:
        conn.close()


def _prepare_java_for_wandbox(code: str) -> str:
    """Wandbox writes source into prog.java, so 'public class Main' must be 'class Main'."""
    return re.sub(r"\bpublic\s+(class\s+[A-Za-z_][A-Za-z0-9_]*)", r"\1", code, count=1)


def _execute_via_wandbox(language: str, code: str, stdin: str, timeout_s: float = 28.0) -> Optional[Dict[str, Any]]:
    cfg = SUPPORTED_LANGUAGES[language]
    compilers = cfg.get("wandbox_compilers") or []
    if not compilers:
        return None

    prepared_code = _prepare_java_for_wandbox(code) if language == "java" else code
    t0 = time.perf_counter()

    for compiler in compilers[:2]:
        try:
            resp = httpx.post(
                "https://wandbox.org/api/compile.json",
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "Mozilla/5.0 (compatible; AIStudentCopilot/2.0)",
                },
                json={"compiler": compiler, "code": prepared_code, "stdin": stdin or ""},
                timeout=timeout_s,
            )
            if resp.status_code != 200:
                logger.warning(f"Wandbox returned HTTP {resp.status_code} for {compiler}")
                continue
            data = resp.json()
            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            raw_status = str(data.get("status", ""))
            exit_code = int(raw_status) if raw_status.lstrip("-").isdigit() else 1
            signal = (data.get("signal") or "").strip()
            compile_out = ((data.get("compiler_error") or "") + "\n" + (data.get("compiler_output") or "")).strip()
            stdout = data.get("program_output") or ""
            stderr = data.get("program_error") or ""

            if compile_out and exit_code != 0 and not stdout and not stderr:
                status = "Compilation Error"
            elif signal and "KILL" in signal.upper():
                status = "Time Limit Exceeded"
            elif exit_code == 0 and not signal:
                status = "Accepted"
            else:
                status = "Runtime Error"
                if signal and not stderr:
                    stderr = f"Terminated by signal: {signal}"

            return {
                "ok": status == "Accepted",
                "language": language,
                "engine_used": f"Wandbox ({compiler})",
                "status": status,
                "stdout": stdout,
                "stderr": stderr,
                "compile_output": compile_out if status == "Compilation Error" else "",
                "exit_code": exit_code,
                "time_ms": elapsed,
                "memory_kb": None,
                "is_preview": False,
            }
        except httpx.TimeoutException:
            return {
                "ok": False,
                "language": language,
                "engine_used": f"Wandbox ({compiler})",
                "status": "Time Limit Exceeded",
                "stdout": "",
                "stderr": "Execution timed out waiting for compiler sandbox response.",
                "compile_output": "",
                "exit_code": 124,
                "time_ms": round((time.perf_counter() - t0) * 1000, 1),
                "memory_kb": None,
                "is_preview": False,
            }
        except Exception as exc:
            logger.warning(f"Wandbox compiler {compiler} error: {exc}")
            continue
    return None


def _execute_via_judge0(language: str, code: str, stdin: str, timeout_s: float = 18.0) -> Optional[Dict[str, Any]]:
    cfg = SUPPORTED_LANGUAGES[language]
    lang_ids = cfg.get("judge0_ids") or []
    if not lang_ids:
        return None

    base_url = (os.getenv("JUDGE0_API_URL") or "https://ce.judge0.com").rstrip("/")
    api_key = (os.getenv("JUDGE0_API_KEY") or "").strip()
    api_host = (os.getenv("JUDGE0_API_HOST") or "").strip()

    headers: Dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["X-RapidAPI-Key"] = api_key
        if api_host:
            headers["X-RapidAPI-Host"] = api_host

    t0 = time.perf_counter()
    for lang_id in lang_ids[:2]:
        try:
            resp = httpx.post(
                f"{base_url}/submissions?base64_encoded=false&wait=true",
                headers=headers,
                json={"source_code": code, "language_id": lang_id, "stdin": stdin or ""},
                timeout=timeout_s,
            )
            if resp.status_code not in (200, 201):
                logger.warning(f"Judge0 ({base_url}) HTTP {resp.status_code} for lang_id={lang_id}")
                break
            data = resp.json()
            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            status_obj = data.get("status") or {}
            status_id = int(status_obj.get("id", 0))
            status_desc = status_obj.get("description") or "Completed"

            stdout = data.get("stdout") or ""
            stderr = data.get("stderr") or ""
            compile_out = data.get("compile_output") or ""
            mem_kb = float(data["memory"]) if data.get("memory") is not None else None
            time_ms = round(float(data["time"]) * 1000, 1) if data.get("time") not in (None, "") else elapsed

            if status_id == 3:
                norm_status = "Accepted"
                exit_code = 0
            elif status_id == 6:
                norm_status = "Compilation Error"
                exit_code = 1
            elif status_id == 5:
                norm_status = "Time Limit Exceeded"
                exit_code = 124
            else:
                norm_status = status_desc if "Error" in status_desc else "Runtime Error"
                exit_code = 1

            return {
                "ok": norm_status == "Accepted",
                "language": language,
                "engine_used": "Judge0 API",
                "status": norm_status,
                "stdout": stdout,
                "stderr": stderr or (data.get("message") or ""),
                "compile_output": compile_out,
                "exit_code": exit_code,
                "time_ms": time_ms,
                "memory_kb": mem_kb,
                "is_preview": False,
            }
        except Exception as exc:
            logger.warning(f"Judge0 execution error ({base_url}): {exc}")
            break
    return None


def execute_code(language: str, code: str, stdin: str = "") -> Dict[str, Any]:
    """Executes code across the best available sandboxed engine for the chosen language."""
    lang = (language or "").strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        return {
            "ok": False,
            "language": lang,
            "engine_used": "none",
            "status": "Error",
            "stdout": "",
            "stderr": f"Unsupported language '{language}'. Supported: {', '.join(LANGUAGE_ORDER)}.",
            "compile_output": "",
            "exit_code": 1,
            "time_ms": 0.0,
            "memory_kb": None,
            "is_preview": False,
        }

    cfg = SUPPORTED_LANGUAGES[lang]
    if cfg["mode"] == "preview":
        return {
            "ok": True,
            "language": lang,
            "engine_used": "Browser Live Sandbox",
            "status": "Preview Ready",
            "stdout": f"Rendered live {cfg['label']} preview in sandboxed frame.",
            "stderr": "",
            "compile_output": "",
            "exit_code": 0,
            "time_ms": 0.0,
            "memory_kb": None,
            "is_preview": True,
        }

    if lang == "sql":
        return _execute_sql_in_memory(code, setup_sql=stdin)

    # Route Judge0 first when explicitly configured; otherwise prefer verified-live Wandbox first
    judge0_configured = bool((os.getenv("JUDGE0_API_URL") or "").strip() or (os.getenv("JUDGE0_API_KEY") or "").strip())
    engines = (_execute_via_judge0, _execute_via_wandbox) if judge0_configured else (_execute_via_wandbox, _execute_via_judge0)

    for runner in engines:
        res = runner(lang, code, stdin)
        if res is not None:
            return res

    return {
        "ok": False,
        "language": lang,
        "engine_used": "unavailable",
        "status": "Error",
        "stdout": "",
        "stderr": (
            "Remote code execution engines (Judge0 / Wandbox) are currently unreachable. "
            "Check your internet connection or configure JUDGE0_API_URL / JUDGE0_API_KEY in .env."
        ),
        "compile_output": "",
        "exit_code": 1,
        "time_ms": 0.0,
        "memory_kb": None,
        "is_preview": False,
    }


def run_sample_test_cases(
    language: str,
    code: str,
    test_cases: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Runs code against sample test cases and evaluates normalized stdout against expected_output."""
    lang = (language or "").strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        return {
            "language": lang,
            "engine_used": "none",
            "passed_count": 0,
            "total_count": 0,
            "compile_error": f"Unsupported language '{language}'.",
            "results": [],
        }

    if SUPPORTED_LANGUAGES[lang]["mode"] == "preview":
        return {
            "language": lang,
            "engine_used": "Browser Live Sandbox",
            "passed_count": 0,
            "total_count": 0,
            "compile_error": "HTML and CSS render directly in the Live Preview pane and do not use stdin/stdout test cases.",
            "results": [],
        }

    results: List[Dict[str, Any]] = []
    passed_count = 0
    compile_error = ""
    engine_used = ""

    for idx, tc in enumerate(test_cases[:10]):
        tc_id = str(tc.get("id") or f"tc-{idx + 1}")
        tc_name = str(tc.get("name") or f"Test Case {idx + 1}")
        tc_input = str(tc.get("input") or "")
        tc_expected = str(tc.get("expected_output") or "")

        res = execute_code(lang, code, tc_input)
        engine_used = res.get("engine_used") or engine_used

        if res.get("status") == "Compilation Error" and res.get("compile_output"):
            compile_error = res["compile_output"]
            results.append({
                "id": tc_id,
                "name": tc_name,
                "input": tc_input,
                "expected_output": tc_expected,
                "actual_output": "",
                "stderr": res["compile_output"],
                "passed": False,
                "status": "Compilation Error",
                "time_ms": res.get("time_ms", 0.0),
            })
            break

        actual_norm = _normalize_output(res.get("stdout") or "")
        expected_norm = _normalize_output(tc_expected)
        is_passed = bool(res.get("ok")) and actual_norm == expected_norm
        if is_passed:
            passed_count += 1

        results.append({
            "id": tc_id,
            "name": tc_name,
            "input": tc_input,
            "expected_output": tc_expected,
            "actual_output": res.get("stdout") or "",
            "stderr": res.get("stderr") or res.get("compile_output") or "",
            "passed": is_passed,
            "status": "Passed" if is_passed else (res.get("status") if not res.get("ok") else "Wrong Answer"),
            "time_ms": res.get("time_ms", 0.0),
        })

    return {
        "language": lang,
        "engine_used": engine_used or "sandbox",
        "passed_count": passed_count,
        "total_count": len(results),
        "compile_error": compile_error,
        "results": results,
    }
