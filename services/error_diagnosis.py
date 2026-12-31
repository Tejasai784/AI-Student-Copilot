"""Student-friendly compiler, runtime, and wrong-answer diagnosis helper for Code Battle."""
from __future__ import annotations

import re


def diagnose_code_error(
    language: str,
    verdict: str,
    compile_output: str = "",
    stderr: str = "",
    expected_sample: str = "",
    actual_sample: str = "",
) -> str:
    """Produces a clear, actionable explanation of compilation, runtime, or logic errors."""
    v = (verdict or "").strip()
    if v == "Accepted":
        return "All visible and hidden test cases passed! Compare your complexity against the optimal target."
    if v == "Not Attempted":
        return "No solution was submitted for this problem."
    if v == "Execution Unavailable":
        return "The compiler sandbox could not be reached. Please check your internet connection and retry."

    combined = f"{compile_output}\n{stderr}".strip()
    low = combined.lower()
    lang = (language or "").strip().lower()

    if v == "Time Limit Exceeded":
        return (
            "Your solution exceeded the time limit. Try replacing nested loops with hashing, "
            "two pointers, binary search, prefix sums, monotonic stacks, or dynamic programming."
        )

    if v == "Compilation Error":
        hints = []
        if "expected ';'" in low or "expected `;`" in low:
            hints.append("Missing semicolon `;` near the reported line.")
        if "undeclared" in low or "cannot find symbol" in low or "undefined identifier" in low:
            hints.append("A variable, function, or type name is misspelled, missing an import/include, or out of scope.")
        if "expected '}'" in low or "unexpected end of file" in low:
            hints.append("Unbalanced braces `{}` or parentheses `()`.")
        if "invalid syntax" in low or "syntaxerror" in low:
            hints.append("Check colons `:`, matching parentheses/quotes, and keyword spelling.")
        if "indentationerror" in low:
            hints.append("Fix inconsistent spaces/tabs indentation (use 4 spaces per level in Python).")
        if "type" in low and ("mismatch" in low or "cannot convert" in low or "incompatible" in low):
            hints.append("Type mismatch between variables, return values, or function arguments.")
        if lang == "java" and "class" in low and "public" in low:
            hints.append("Keep your entry class named `Main` (`public class Main`).")
        first_err = next((ln.strip() for ln in combined.splitlines() if ln.strip()), "")
        if hints:
            return " ".join(hints) + (f" Compiler reported: {first_err[:200]}" if first_err else "")
        return f"Compilation failed before tests could run. First error: {first_err[:240] or 'Check syntax and imports.'}"

    if v == "Runtime Error":
        if "indexerror" in low or "arrayindexoutofboundsexception" in low or "out of range" in low or "out_of_range" in low:
            return "Array/list index went out of bounds. Check loop bounds (`< n`, not `<= n`) and empty/single-element inputs."
        if "zerodivisionerror" in low or "floating point exception" in low or "division by zero" in low:
            return "Division or modulo by zero occurred on an edge case (guard when denominator is 0)."
        if "eoferror" in low or "nosuchelementexception" in low:
            return "Your code tried to read more input than provided in `stdin`. Match the exact Input Format."
        if "valueerror" in low or "numberformatexception" in low or "invalid literal" in low:
            return "Failed to parse a number from input. Strip whitespace and split multi-value lines properly."
        if "nameerror" in low:
            return "Used a variable or function before defining or importing it."
        if "keyerror" in low:
            return "Dictionary/map key accessed before insertion — check membership or use `.get(key, default)`."
        if "recursionerror" in low or "stack overflow" in low or "stackoverflowerror" in low:
            return "Infinite or overly deep recursion. Check your base case or switch to an iterative solution."
        if "nullpointerexception" in low or "segmentation fault" in low or "sigsegv" in low:
            return "Null pointer or invalid memory access. Verify `None`/`null` checks and array bounds."
        first_err = next((ln.strip() for ln in reversed(combined.splitlines()) if ln.strip()), "")
        return f"Program crashed at runtime. Reported: {first_err[:240] or 'Check edge cases and input parsing.'}"

    if v == "Wrong Answer":
        if re.search(r"\b(enter|input|please type|prompt)\b", actual_sample or "", re.I) and not re.search(
            r"\b(enter|input)\b", expected_sample or "", re.I
        ):
            return (
                "Your program printed an interactive prompt (like 'Enter ...') to stdout. "
                "Read silently from stdin and print ONLY the required answer."
            )
        if not (actual_sample or "").strip() and (expected_sample or "").strip():
            return "Your program exited without printing any output. Make sure you print the final answer to stdout."
        exp_norm = (expected_sample or "").strip()
        act_norm = (actual_sample or "").strip()
        if exp_norm and act_norm and exp_norm.lower() == act_norm.lower():
            return "Values match except for letter casing (e.g. `Yes` vs `YES`). Match the exact Output Format."
        if exp_norm and act_norm and re.sub(r"\s+", "", exp_norm) == re.sub(r"\s+", "", act_norm):
            return "Values match, but spacing or newlines differ from the required Output Format."
        if exp_norm and act_norm:
            return (
                f"Output mismatch (expected `{exp_norm[:90]}`, got `{act_norm[:90]}`). "
                "Review boundary cases: 0, negative values, duplicates, n=1, and ordering."
            )
        return "One or more hidden test cases produced a different output. Check edge cases and Output Format."

    return f"Verdict: {v}. Check syntax, output formatting, and edge cases."
