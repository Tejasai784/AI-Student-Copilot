"""Curated Competitive Problem Bank & PDF Checklist Catalog for Code Battle.

Contains:
  - PDF_CHECKLIST_CATALOG: All 57 interview topics from the attached 3-page checklist PDF
    (22 Basic/Low, 23 Medium, 12 Hard/High).
  - CURATED_PROBLEMS: 57 complete, self-contained competitive stdin/stdout problems
    spanning checklist topics + additional online classics (with constraints,
    sample cases + explanations, hidden grading test cases, complexity hints, and verified
    Python reference solutions).
"""
from __future__ import annotations

import json
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from backend.logging_config import logger
from database.models import CodeBattleProblem


def build_default_starter_templates() -> Dict[str, str]:
    """Generates clean competitive-programming stdin/stdout starter templates for all 8 languages."""
    return {
        "python": (
            "import sys\n\n"
            "def solve():\n"
            "    data = sys.stdin.read().split()\n"
            "    if not data:\n"
            "        return\n"
            "    # Write your solution here and print ONLY the required output\n\n"
            "if __name__ == '__main__':\n"
            "    solve()\n"
        ),
        "c": (
            "#include <stdio.h>\n\n"
            "int main() {\n"
            "    // Read from stdin and print ONLY the required output\n"
            "    return 0;\n"
            "}\n"
        ),
        "cpp": (
            "#include <bits/stdc++.h>\n"
            "using namespace std;\n\n"
            "int main() {\n"
            "    ios::sync_with_stdio(false);\n"
            "    cin.tie(nullptr);\n"
            "    // Read from stdin and print ONLY the required output\n"
            "    return 0;\n"
            "}\n"
        ),
        "java": (
            "import java.util.*;\n\n"
            "public class Main {\n"
            "    public static void main(String[] args) {\n"
            "        Scanner sc = new Scanner(System.in);\n"
            "        // Read from stdin and print ONLY the required output\n"
            "    }\n"
            "}\n"
        ),
        "javascript": (
            "const fs = require('fs');\n"
            "const input = fs.readFileSync(0, 'utf8').trim();\n"
            "if (input) {\n"
            "  // Write your solution here\n"
            "}\n"
        ),
        "rust": (
            "use std::io::{self, Read};\n\n"
            "fn main() {\n"
            "    let mut buf = String::new();\n"
            "    io::stdin().read_to_string(&mut buf).unwrap();\n"
            "    // Write your solution here\n"
            "}\n"
        ),
        "go": (
            "package main\n\n"
            "import (\n"
            "    \"bufio\"\n"
            "    \"os\"\n"
            ")\n\n"
            "func main() {\n"
            "    in := bufio.NewReader(os.Stdin)\n"
            "    _ = in\n"
            "    // Read from stdin and print ONLY the required output\n"
            "}\n"
        ),
        "php": (
            "<?php\n"
            "$input = trim(stream_get_contents(STDIN));\n"
            "// Write your solution here\n"
        ),
    }


def _p(
    code: str,
    title: str,
    difficulty: str,
    topic: str,
    source: str,
    source_label: str,
    statement: str,
    input_format: str,
    output_format: str,
    constraints: str,
    samples: List[Dict[str, str]],
    hidden: List[Dict[str, str]],
    ref_py: str,
    complexity_hint: str,
    editorial_hint: str,
    source_url: str | None = None,
) -> Dict[str, Any]:
    points = 100 if difficulty == "low" else (200 if difficulty == "medium" else 300)
    rec_min = 12 if difficulty == "low" else (22 if difficulty == "medium" else 32)
    return {
        "code": code,
        "title": title,
        "difficulty": difficulty,
        "topic": topic,
        "source": source,
        "source_label": source_label,
        "source_url": source_url,
        "points": points,
        "time_limit_ms": 2000 if difficulty != "high" else 3000,
        "memory_limit_mb": 256,
        "recommended_minutes": rec_min,
        "statement": statement,
        "input_format": input_format,
        "output_format": output_format,
        "constraints": constraints,
        "sample_cases": samples,
        "hidden_cases": hidden,
        "starter_templates": build_default_starter_templates(),
        "reference_solution_python": ref_py.strip() + "\n",
        "complexity_hint": complexity_hint,
        "editorial_hint": editorial_hint,
    }


# Full 57-item checklist catalog directly from the user's attached PDF
PDF_CHECKLIST_CATALOG: List[Dict[str, str]] = [
    # Basic / Low (22)
    {"difficulty": "low", "topic": "Math & Logic", "title": "Reverse a number", "problem_code": "CB-L01"},
    {"difficulty": "low", "topic": "Math & Logic", "title": "Fibonacci series (iterative and recursive)", "problem_code": "CB-L02"},
    {"difficulty": "low", "topic": "Math & Logic", "title": "GCD and LCM of two numbers", "problem_code": "CB-L03"},
    {"difficulty": "low", "topic": "Math & Logic", "title": "Factorial of a number", "problem_code": "CB-L04"},
    {"difficulty": "low", "topic": "Math & Logic", "title": "Check Armstrong number", "problem_code": "CB-L05"},
    {"difficulty": "low", "topic": "Math & Logic", "title": "Check leap year", "problem_code": "CB-L06"},
    {"difficulty": "low", "topic": "Math & Logic", "title": "Binary-to-decimal and decimal-to-binary conversion", "problem_code": "CB-L07"},
    {"difficulty": "low", "topic": "Arrays", "title": "Find the second largest element in an array", "problem_code": "CB-L08"},
    {"difficulty": "low", "topic": "Arrays", "title": "Find the missing number in 1..n", "problem_code": "CB-L09"},
    {"difficulty": "low", "topic": "Arrays", "title": "Move all zeros to the end of the array", "problem_code": "CB-L10"},
    {"difficulty": "low", "topic": "Arrays", "title": "Remove duplicates from a sorted array", "problem_code": "CB-L11"},
    {"difficulty": "low", "topic": "Arrays", "title": "Rotate an array by k positions", "problem_code": "CB-L12"},
    {"difficulty": "low", "topic": "Arrays", "title": "Two Sum", "problem_code": "CB-L13"},
    {"difficulty": "low", "topic": "Strings", "title": "Check if a string is a palindrome", "problem_code": "CB-L14"},
    {"difficulty": "low", "topic": "Strings", "title": "Check if two strings are valid anagrams", "problem_code": "CB-L15"},
    {"difficulty": "low", "topic": "Strings", "title": "Find the first non-repeating character", "problem_code": "CB-L16"},
    {"difficulty": "low", "topic": "Strings", "title": "Find the longest common prefix", "problem_code": "CB-L17"},
    {"difficulty": "low", "topic": "Strings", "title": "Reverse words in a given string", "problem_code": "CB-L18"},
    {"difficulty": "low", "topic": "Searching & Basics", "title": "Binary search on a sorted array", "problem_code": "CB-L19"},
    {"difficulty": "low", "topic": "Searching & Basics", "title": "Find first and last occurrence of an element", "problem_code": "CB-L20"},
    {"difficulty": "low", "topic": "Searching & Basics", "title": "Check for balanced parentheses", "problem_code": "CB-L21"},
    {"difficulty": "low", "topic": "Searching & Basics", "title": "Best Time to Buy and Sell Stock (single transaction)", "problem_code": "CB-L22"},
    # Medium (23)
    {"difficulty": "medium", "topic": "Arrays & Two Pointers", "title": "Maximum Subarray (Kadane's Algorithm)", "problem_code": "CB-M01"},
    {"difficulty": "medium", "topic": "Arrays & Two Pointers", "title": "Maximum Product Subarray", "problem_code": "CB-M02"},
    {"difficulty": "medium", "topic": "Arrays & Two Pointers", "title": "3Sum", "problem_code": "CB-M03"},
    {"difficulty": "medium", "topic": "Arrays & Two Pointers", "title": "Product of Array Except Self", "problem_code": "CB-M04"},
    {"difficulty": "medium", "topic": "Arrays & Two Pointers", "title": "Merge Overlapping Intervals", "problem_code": "CB-M05"},
    {"difficulty": "medium", "topic": "Arrays & Two Pointers", "title": "Sort an array of 0s, 1s, and 2s (Dutch National Flag)", "problem_code": "CB-M06"},
    {"difficulty": "medium", "topic": "Binary Search & Rotated Arrays", "title": "Search in a rotated sorted array", "problem_code": "CB-M07"},
    {"difficulty": "medium", "topic": "Binary Search & Rotated Arrays", "title": "Find minimum in a rotated sorted array", "problem_code": "CB-M08"},
    {"difficulty": "medium", "topic": "Binary Search & Rotated Arrays", "title": "Find a peak element", "problem_code": "CB-M09"},
    {"difficulty": "medium", "topic": "Sliding Window & Hashing", "title": "Longest substring without repeating characters", "problem_code": "CB-M10"},
    {"difficulty": "medium", "topic": "Sliding Window & Hashing", "title": "Subarray with a given sum / Subarray Sum Equals K", "problem_code": "CB-M11"},
    {"difficulty": "medium", "topic": "Sliding Window & Hashing", "title": "Group anagrams together", "problem_code": "CB-M12"},
    {"difficulty": "medium", "topic": "Sliding Window & Hashing", "title": "Longest consecutive sequence", "problem_code": "CB-M13"},
    {"difficulty": "medium", "topic": "Linked Lists, Stacks & Queues", "title": "Reverse a linked list (iterative and recursive)", "problem_code": ""},
    {"difficulty": "medium", "topic": "Linked Lists, Stacks & Queues", "title": "Detect and remove a cycle in a linked list", "problem_code": ""},
    {"difficulty": "medium", "topic": "Linked Lists, Stacks & Queues", "title": "Merge two sorted linked lists", "problem_code": ""},
    {"difficulty": "medium", "topic": "Linked Lists, Stacks & Queues", "title": "Next Greater Element", "problem_code": "CB-M14"},
    {"difficulty": "medium", "topic": "Linked Lists, Stacks & Queues", "title": "Implement Min Stack in O(1) time", "problem_code": "CB-M15"},
    {"difficulty": "medium", "topic": "Trees, Graphs & DP", "title": "Binary tree level-order traversal (BFS)", "problem_code": ""},
    {"difficulty": "medium", "topic": "Trees, Graphs & DP", "title": "Validate a Binary Search Tree (BST)", "problem_code": ""},
    {"difficulty": "medium", "topic": "Trees, Graphs & DP", "title": "Longest Increasing Subsequence (LIS)", "problem_code": "CB-M16"},
    {"difficulty": "medium", "topic": "Trees, Graphs & DP", "title": "Word Break", "problem_code": "CB-M17"},
    {"difficulty": "medium", "topic": "Trees, Graphs & DP", "title": "Coin Change and Grid Unique Paths DP patterns", "problem_code": "CB-M18"},
    # Hard / High (12)
    {"difficulty": "high", "topic": "Arrays, Heaps & Intervals", "title": "Median of two sorted arrays", "problem_code": "CB-H01"},
    {"difficulty": "high", "topic": "Arrays, Heaps & Intervals", "title": "Find median from a data stream (two heaps)", "problem_code": "CB-H02"},
    {"difficulty": "high", "topic": "Arrays, Heaps & Intervals", "title": "Count inversions in an array", "problem_code": "CB-H03"},
    {"difficulty": "high", "topic": "Stacks & Monotonic Structures", "title": "Largest rectangle in a histogram", "problem_code": "CB-H04"},
    {"difficulty": "high", "topic": "Stacks & Monotonic Structures", "title": "Longest valid parentheses substring", "problem_code": "CB-H05"},
    {"difficulty": "high", "topic": "System / Data Structure Design", "title": "Implement LRU Cache with O(1) get and put", "problem_code": "CB-H06"},
    {"difficulty": "high", "topic": "Trees & Graphs", "title": "Binary Tree Maximum Path Sum", "problem_code": ""},
    {"difficulty": "high", "topic": "Trees & Graphs", "title": "Merge two Binary Search Trees", "problem_code": ""},
    {"difficulty": "high", "topic": "Trees & Graphs", "title": "Number of closed / connected islands variants", "problem_code": "CB-H07"},
    {"difficulty": "high", "topic": "Hard DP & Strings", "title": "Regular Expression Matching and Wildcard Matching", "problem_code": "CB-H08"},
    {"difficulty": "high", "topic": "Hard DP & Strings", "title": "Scramble String", "problem_code": ""},
    {"difficulty": "high", "topic": "Hard DP & Strings", "title": "Best Time to Buy and Sell Stock (at most k transactions / cooldown)", "problem_code": "CB-H09"},
]


CURATED_PROBLEMS: List[Dict[str, Any]] = [
    # ========================================================================
    # LOW (Basic / Easy) — 22 Checklist + 3 Online Classics = 25 Problems
    # ========================================================================
    _p(
        "CB-L01", "Reverse a Number", "low", "Math & Logic", "checklist", "Checklist · Math & Logic",
        "Given a signed integer N, reverse its decimal digits while preserving its sign. Leading zeros in the reversed number must be dropped.",
        "A single line containing an integer N.",
        "Print the reversed integer on a single line.",
        "-10^18 ≤ N ≤ 10^18",
        [
            {"input": "12345\n", "expected_output": "54321", "explanation": "Reversing digits 1,2,3,4,5 gives 54321."},
            {"input": "-1200\n", "expected_output": "-21", "explanation": "Sign is preserved and leading zeros after reversal are dropped."},
        ],
        [
            {"input": "0\n", "expected_output": "0"},
            {"input": "9070\n", "expected_output": "709"},
            {"input": "-987654321\n", "expected_output": "-123456789"},
        ],
        "import sys\nn = int(sys.stdin.read().strip())\nsign = -1 if n < 0 else 1\nprint(sign * int(str(abs(n))[::-1]))",
        "Time: O(log₁₀ |N|), Space: O(1) iterative",
        "Extract digits with `n % 10` and `n // 10`, multiplying accumulator by 10 each step; handle sign separately.",
    ),
    _p(
        "CB-L02", "Fibonacci Series", "low", "Math & Logic", "checklist", "Checklist · Math & Logic",
        "Given a non-negative integer N, output the first N terms of the Fibonacci sequence starting from 0 and 1 (F₀ = 0, F₁ = 1, Fᵢ = Fᵢ₋₁ + Fᵢ₋₂).",
        "A single integer N.",
        "Print N space-separated Fibonacci numbers on a single line.",
        "1 ≤ N ≤ 70",
        [
            {"input": "6\n", "expected_output": "0 1 1 2 3 5", "explanation": "The first 6 Fibonacci terms starting at 0."},
            {"input": "1\n", "expected_output": "0", "explanation": "Only the first term F₀ = 0."},
        ],
        [
            {"input": "2\n", "expected_output": "0 1"},
            {"input": "10\n", "expected_output": "0 1 1 2 3 5 8 13 21 34"},
            {"input": "15\n", "expected_output": "0 1 1 2 3 5 8 13 21 34 55 89 144 233 377"},
        ],
        "import sys\nn = int(sys.stdin.read().strip())\na, b = 0, 1\nout = []\nfor _ in range(n):\n    out.append(str(a))\n    a, b = b, a + b\nprint(' '.join(out))",
        "Time: O(N), Space: O(1) auxiliary",
        "Use iterative state rolling `(a, b) = (b, a + b)` to avoid exponential naive recursion.",
    ),
    _p(
        "CB-L03", "GCD and LCM of Two Numbers", "low", "Math & Logic", "checklist", "Checklist · Math & Logic",
        "Given two positive integers A and B, compute their Greatest Common Divisor (GCD) and Least Common Multiple (LCM).",
        "A single line containing two space-separated positive integers A and B.",
        "Print two space-separated integers: GCD and LCM.",
        "1 ≤ A, B ≤ 10^9",
        [
            {"input": "12 18\n", "expected_output": "6 36", "explanation": "GCD(12, 18) = 6 and LCM(12, 18) = (12 × 18) / 6 = 36."},
            {"input": "7 13\n", "expected_output": "1 91", "explanation": "7 and 13 are coprime, so GCD = 1 and LCM = 91."},
        ],
        [
            {"input": "100 25\n", "expected_output": "25 100"},
            {"input": "48 180\n", "expected_output": "12 720"},
            {"input": "1 999999937\n", "expected_output": "1 999999937"},
        ],
        "import math, sys\na, b = map(int, sys.stdin.read().split())\ng = math.gcd(a, b)\nl = (a // g) * b\nprint(g, l)",
        "Time: O(log min(A, B)), Space: O(1)",
        "Use Euclid's algorithm and compute `(A // g) * B` to avoid integer overflow in C/C++/Java.",
    ),
    _p(
        "CB-L04", "Factorial of a Number", "low", "Math & Logic", "checklist", "Checklist · Math & Logic",
        "Given a non-negative integer N, compute N! (factorial of N), where 0! = 1.",
        "A single line containing an integer N.",
        "Print the exact integer value of N!.",
        "0 ≤ N ≤ 20",
        [
            {"input": "5\n", "expected_output": "120", "explanation": "5! = 5 × 4 × 3 × 2 × 1 = 120."},
            {"input": "0\n", "expected_output": "1", "explanation": "By definition 0! = 1."},
        ],
        [
            {"input": "1\n", "expected_output": "1"},
            {"input": "10\n", "expected_output": "3628800"},
            {"input": "20\n", "expected_output": "2432902008176640000"},
        ],
        "import math, sys\nn = int(sys.stdin.read().strip())\nprint(math.factorial(n))",
        "Time: O(N), Space: O(1)",
        "Use 64-bit integer (`long long` / `long`) in C/C++/Java since 20! exceeds 32-bit int.",
    ),
    _p(
        "CB-L05", "Check Armstrong Number", "low", "Math & Logic", "checklist", "Checklist · Math & Logic",
        "A non-negative integer N with d digits is an Armstrong (narcissistic) number if the sum of each digit raised to the power d equals N. Determine whether N is an Armstrong number.",
        "A single line containing a non-negative integer N.",
        "Print YES if N is an Armstrong number, otherwise print NO.",
        "0 ≤ N ≤ 10^9",
        [
            {"input": "153\n", "expected_output": "YES", "explanation": "1³ + 5³ + 3³ = 1 + 125 + 27 = 153."},
            {"input": "123\n", "expected_output": "NO", "explanation": "1³ + 2³ + 3³ = 36 ≠ 123."},
        ],
        [
            {"input": "9474\n", "expected_output": "YES"},
            {"input": "0\n", "expected_output": "YES"},
            {"input": "9475\n", "expected_output": "NO"},
        ],
        "import sys\ns = sys.stdin.read().strip()\nn = int(s)\nd = len(s)\nprint('YES' if sum(int(ch) ** d for ch in s) == n else 'NO')",
        "Time: O(d), Space: O(1)",
        "Count digits `d` first, then sum `digit^d` carefully using integer exponentiation (avoid float rounding).",
    ),
    _p(
        "CB-L06", "Check Leap Year", "low", "Math & Logic", "checklist", "Checklist · Math & Logic",
        "Given a Gregorian calendar year Y, determine whether it is a leap year. A year is a leap year if it is divisible by 400, OR divisible by 4 and NOT divisible by 100.",
        "A single integer Y.",
        "Print YES if Y is a leap year, otherwise print NO.",
        "1 ≤ Y ≤ 10000",
        [
            {"input": "2024\n", "expected_output": "YES", "explanation": "2024 is divisible by 4 and not by 100."},
            {"input": "1900\n", "expected_output": "NO", "explanation": "1900 is divisible by 100 but not by 400."},
        ],
        [
            {"input": "2000\n", "expected_output": "YES"},
            {"input": "2023\n", "expected_output": "NO"},
            {"input": "2400\n", "expected_output": "YES"},
        ],
        "import sys\ny = int(sys.stdin.read().strip())\nprint('YES' if (y % 400 == 0 or (y % 4 == 0 and y % 100 != 0)) else 'NO')",
        "Time: O(1), Space: O(1)",
        "Classic edge cases are century years: 1900 (NO) vs 2000 (YES).",
    ),
    _p(
        "CB-L07", "Binary & Decimal Conversion", "low", "Math & Logic", "checklist", "Checklist · Math & Logic",
        "You are given a mode M and a value X. If M is 'B2D', convert binary string X to decimal. If M is 'D2B', convert non-negative decimal integer X to binary (without leading zeros, except '0' for 0).",
        "A single line containing mode M ('B2D' or 'D2B') and value X separated by a space.",
        "Print the converted representation on a single line.",
        "For B2D: 1 ≤ |X| ≤ 31. For D2B: 0 ≤ X ≤ 10^9.",
        [
            {"input": "B2D 10110\n", "expected_output": "22", "explanation": "16 + 4 + 2 = 22."},
            {"input": "D2B 13\n", "expected_output": "1101", "explanation": "13 in base 2 is 1101."},
        ],
        [
            {"input": "D2B 0\n", "expected_output": "0"},
            {"input": "B2D 11111111\n", "expected_output": "255"},
            {"input": "D2B 42\n", "expected_output": "101010"},
        ],
        "import sys\nmode, val = sys.stdin.read().split()\nprint(int(val, 2) if mode == 'B2D' else bin(int(val))[2:])",
        "Time: O(log X), Space: O(log X)",
        "Multiply accumulator by 2 for B2D; repeatedly divide by 2 and prepend remainder for D2B (handle X = 0).",
    ),
    _p(
        "CB-L08", "Second Largest Distinct Element", "low", "Arrays", "checklist", "Checklist · Arrays",
        "Given an array A of N integers, find the second largest DISTINCT element. If no distinct second largest element exists (all elements are equal or N < 2), print -1.",
        "First line: integer N.\nSecond line: N space-separated integers A[0..N-1].",
        "Print the second largest distinct integer, or -1 if none exists.",
        "1 ≤ N ≤ 10^5, -10^9 ≤ A[i] ≤ 10^9",
        [
            {"input": "5\n10 5 20 8 20\n", "expected_output": "10", "explanation": "Distinct sorted values descending: 20, 10, 8, 5."},
            {"input": "3\n7 7 7\n", "expected_output": "-1", "explanation": "All elements are identical, so no second distinct largest."},
        ],
        [
            {"input": "2\n-10 -5\n", "expected_output": "-10"},
            {"input": "1\n42\n", "expected_output": "-1"},
            {"input": "6\n-1 -2 -3 -4 -1 -5\n", "expected_output": "-2"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\narr = data[1:1+n]\nuniq = sorted(set(arr))\nprint(uniq[-2] if len(uniq) >= 2 else -1)",
        "Time: O(N), Space: O(1) using two trackers",
        "Maintain `first` and `second` in one pass, updating `second` only when `x != first`.",
    ),
    _p(
        "CB-L09", "Missing Number in 1..N", "low", "Arrays", "checklist", "Checklist · Arrays",
        "You are given N-1 distinct integers taken from the range [1, N]. Find the single missing integer.",
        "First line: integer N.\nSecond line: N-1 space-separated distinct integers.",
        "Print the missing integer.",
        "2 ≤ N ≤ 10^5",
        [
            {"input": "5\n1 2 4 5\n", "expected_output": "3", "explanation": "Expected sum 1..5 is 15, actual sum is 12, missing = 3."},
            {"input": "2\n2\n", "expected_output": "1", "explanation": "1 is missing from {1, 2}."},
        ],
        [
            {"input": "6\n6 3 1 4 2\n", "expected_output": "5"},
            {"input": "4\n1 2 3\n", "expected_output": "4"},
            {"input": "3\n3 2\n", "expected_output": "1"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\narr = data[1:n]\nprint(n * (n + 1) // 2 - sum(arr))",
        "Time: O(N), Space: O(1)",
        "Use XOR of 1..N and array values (or 64-bit Gauss formula `N*(N+1)/2`) to avoid overflow.",
    ),
    _p(
        "CB-L10", "Move All Zeros to the End", "low", "Arrays", "checklist", "Checklist · Arrays",
        "Given an array A of N integers, move all zeros to the end of the array while preserving the relative order of all non-zero elements.",
        "First line: integer N.\nSecond line: N space-separated integers.",
        "Print the modified array on one line separated by single spaces.",
        "1 ≤ N ≤ 10^5, -10^9 ≤ A[i] ≤ 10^9",
        [
            {"input": "5\n0 1 0 3 12\n", "expected_output": "1 3 12 0 0", "explanation": "Non-zeros 1, 3, 12 stay in order, followed by two zeros."},
            {"input": "3\n0 0 0\n", "expected_output": "0 0 0", "explanation": "All zeros remain unchanged."},
        ],
        [
            {"input": "4\n1 2 3 4\n", "expected_output": "1 2 3 4"},
            {"input": "6\n0 -5 0 2 -1 0\n", "expected_output": "-5 2 -1 0 0 0"},
            {"input": "1\n0\n", "expected_output": "0"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\narr = data[1:1+n]\nnz = [x for x in arr if x != 0]\nout = nz + [0] * (n - len(nz))\nprint(' '.join(map(str, out)))",
        "Time: O(N), Space: O(1) in-place two pointers",
        "Use a write pointer `pos`: whenever `arr[i] != 0`, swap `arr[pos]` with `arr[i]` and increment `pos`.",
    ),
    _p(
        "CB-L11", "Remove Duplicates from Sorted Array", "low", "Arrays", "checklist", "Checklist · Arrays",
        "Given a sorted non-decreasing array A of N integers, keep only one occurrence of each distinct element and print the unique count followed by the deduplicated array.",
        "First line: integer N.\nSecond line: N space-separated integers in non-decreasing order.",
        "First line: integer M (count of unique elements).\nSecond line: M space-separated unique elements in sorted order.",
        "1 ≤ N ≤ 10^5, -10^9 ≤ A[i] ≤ 10^9",
        [
            {"input": "6\n1 1 2 2 3 4\n", "expected_output": "4\n1 2 3 4", "explanation": "Four unique elements remain: 1, 2, 3, 4."},
            {"input": "3\n5 5 5\n", "expected_output": "1\n5", "explanation": "Only one unique value: 5."},
        ],
        [
            {"input": "5\n-3 -3 -1 0 0\n", "expected_output": "3\n-3 -1 0"},
            {"input": "4\n1 2 3 4\n", "expected_output": "4\n1 2 3 4"},
            {"input": "1\n9\n", "expected_output": "1\n9"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\narr = data[1:1+n]\nout = [arr[0]]\nfor x in arr[1:]:\n    if x != out[-1]:\n        out.append(x)\nprint(len(out))\nprint(' '.join(map(str, out)))",
        "Time: O(N), Space: O(1) in-place",
        "Since the array is already sorted, compare each element only against the previous kept element.",
    ),
    _p(
        "CB-L12", "Rotate Array Right by K", "low", "Arrays", "checklist", "Checklist · Arrays",
        "Given an array A of N integers and a non-negative integer K, rotate the array to the right by K positions.",
        "First line: two integers N and K.\nSecond line: N space-separated integers.",
        "Print the rotated array on one line separated by single spaces.",
        "1 ≤ N ≤ 10^5, 0 ≤ K ≤ 10^9",
        [
            {"input": "5 2\n1 2 3 4 5\n", "expected_output": "4 5 1 2 3", "explanation": "Rotating right by 2 moves [4, 5] to the front."},
            {"input": "4 4\n10 20 30 40\n", "expected_output": "10 20 30 40", "explanation": "K mod N = 0 leaves the array unchanged."},
        ],
        [
            {"input": "5 7\n1 2 3 4 5\n", "expected_output": "4 5 1 2 3"},
            {"input": "1 100\n9\n", "expected_output": "9"},
            {"input": "6 1\n1 2 3 4 5 6\n", "expected_output": "6 1 2 3 4 5"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn, k = data[0], data[1] % data[0]\narr = data[2:2+n]\nres = arr[-k:] + arr[:-k] if k else arr\nprint(' '.join(map(str, res)))",
        "Time: O(N), Space: O(1) via 3 reversals",
        "Compute `k %= n`, then reverse whole array, reverse first `k`, and reverse remaining `n-k`.",
    ),
    _p(
        "CB-L13", "Two Sum Indices", "low", "Arrays", "checklist", "Checklist · Arrays",
        "Given an array A of N integers and a target integer T, find the unique pair of 0-based indices (i, j) with i < j such that A[i] + A[j] == T. It is guaranteed that exactly one valid pair exists.",
        "First line: integers N and T.\nSecond line: N space-separated integers.",
        "Print two space-separated 0-based indices i and j (i < j).",
        "2 ≤ N ≤ 10^5, -10^9 ≤ A[i], T ≤ 10^9",
        [
            {"input": "4 9\n2 7 11 15\n", "expected_output": "0 1", "explanation": "A[0] + A[1] = 2 + 7 = 9."},
            {"input": "3 6\n3 2 4\n", "expected_output": "1 2", "explanation": "A[1] + A[2] = 2 + 4 = 6."},
        ],
        [
            {"input": "2 6\n3 3\n", "expected_output": "0 1"},
            {"input": "5 -8\n-1 -2 -3 -4 -5\n", "expected_output": "2 4"},
            {"input": "5 100\n10 40 30 60 25\n", "expected_output": "1 3"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn, target = data[0], data[1]\narr = data[2:2+n]\nseen = {}\nfor i, x in enumerate(arr):\n    need = target - x\n    if need in seen:\n        print(seen[need], i)\n        break\n    seen[x] = i",
        "Time: O(N), Space: O(N) hash map",
        "Store visited `value -> index` in a hash map and check `target - x` on the fly before inserting `x`.",
    ),
    _p(
        "CB-L14", "Alphanumeric Palindrome Check", "low", "Strings", "checklist", "Checklist · Strings",
        "Given a string S, determine if it is a palindrome after converting all letters to lowercase and ignoring non-alphanumeric characters.",
        "A single line containing string S.",
        "Print YES if S is a palindrome under these rules, otherwise print NO.",
        "1 ≤ |S| ≤ 10^5",
        [
            {"input": "A man, a plan, a canal: Panama\n", "expected_output": "YES", "explanation": "Filtered lowercase string is 'amanaplanacanalpanama'."},
            {"input": "race a car\n", "expected_output": "NO", "explanation": "Filtered lowercase string is 'raceacar'."},
        ],
        [
            {"input": "Madam\n", "expected_output": "YES"},
            {"input": "12321\n", "expected_output": "YES"},
            {"input": "hello world\n", "expected_output": "NO"},
        ],
        "import sys\ns = sys.stdin.read().strip()\nf = ''.join(ch.lower() for ch in s if ch.isalnum())\nprint('YES' if f == f[::-1] else 'NO')",
        "Time: O(|S|), Space: O(1) two pointers",
        "Use left/right pointers skipping non-alphanumeric chars and compare lowercase equivalents.",
    ),
    _p(
        "CB-L15", "Valid Anagrams", "low", "Strings", "checklist", "Checklist · Strings",
        "Given two lowercase strings S and T, determine whether T is an anagram of S (contains the exact same characters with identical frequencies).",
        "First line: string S.\nSecond line: string T.",
        "Print YES if S and T are anagrams, otherwise print NO.",
        "1 ≤ |S|, |T| ≤ 10^5",
        [
            {"input": "listen\nsilent\n", "expected_output": "YES", "explanation": "Both have {e:1, i:1, l:1, n:1, s:1, t:1}."},
            {"input": "rat\ncar\n", "expected_output": "NO", "explanation": "Characters differ."},
        ],
        [
            {"input": "anagram\nnagaram\n", "expected_output": "YES"},
            {"input": "a\naa\n", "expected_output": "NO"},
            {"input": "triangle\nintegral\n", "expected_output": "YES"},
        ],
        "from collections import Counter\nimport sys\nlines = sys.stdin.read().splitlines()\na = lines[0].strip()\nb = lines[1].strip()\nprint('YES' if Counter(a) == Counter(b) else 'NO')",
        "Time: O(N), Space: O(1) for fixed alphabet",
        "Increment counts for S and decrement for T in a 26-size frequency array; verify all entries are zero.",
    ),
    _p(
        "CB-L16", "First Non-Repeating Character", "low", "Strings", "checklist", "Checklist · Strings",
        "Given a string S, find the first character (from left to right) that occurs exactly once. If every character repeats, print -1.",
        "A single line containing string S.",
        "Print the first non-repeating character, or -1 if none exists.",
        "1 ≤ |S| ≤ 10^5",
        [
            {"input": "leetcode\n", "expected_output": "l", "explanation": "'l' appears only once and is at index 0."},
            {"input": "aabbcc\n", "expected_output": "-1", "explanation": "Every character appears more than once."},
        ],
        [
            {"input": "loveleetcode\n", "expected_output": "v"},
            {"input": "swiss\n", "expected_output": "w"},
            {"input": "x\n", "expected_output": "x"},
        ],
        "from collections import Counter\nimport sys\ns = sys.stdin.read().strip()\ncnt = Counter(s)\nfor ch in s:\n    if cnt[ch] == 1:\n        print(ch)\n        break\nelse:\n    print(-1)",
        "Time: O(N), Space: O(1) alphabet",
        "Do two passes: first count frequencies, second scan S left-to-right for the first count equal to 1.",
    ),
    _p(
        "CB-L17", "Longest Common Prefix", "low", "Strings", "checklist", "Checklist · Strings",
        "Given N strings, find the longest common prefix shared across all of them. If there is no common prefix, print NONE.",
        "First line: integer N.\nNext N lines: one string per line.",
        "Print the longest common prefix string, or NONE if empty.",
        "1 ≤ N ≤ 1000, 1 ≤ |S[i]| ≤ 200",
        [
            {"input": "3\nflower\nflow\nflight\n", "expected_output": "fl", "explanation": "All three start with 'fl'."},
            {"input": "3\ndog\nracecar\ncar\n", "expected_output": "NONE", "explanation": "No common starting prefix."},
        ],
        [
            {"input": "2\ninterspecies\ninterstellar\n", "expected_output": "inters"},
            {"input": "1\nalone\n", "expected_output": "alone"},
            {"input": "3\nprefix\npre\nprepare\n", "expected_output": "pre"},
        ],
        "import sys\nlines = [ln.strip() for ln in sys.stdin.read().splitlines() if ln.strip()]\nn = int(lines[0])\nstrs = lines[1:1+n]\npref = strs[0]\nfor s in strs[1:]:\n    while not s.startswith(pref):\n        pref = pref[:-1]\n        if not pref:\n            break\nprint(pref if pref else 'NONE')",
        "Time: O(total chars), Space: O(1)",
        "Start with the first string as candidate prefix and shrink until every string starts with it.",
    ),
    _p(
        "CB-L18", "Reverse Words in a String", "low", "Strings", "checklist", "Checklist · Strings",
        "Given a sentence S that may contain leading, trailing, or multiple spaces, reverse the order of words and join them with a single space.",
        "A single line containing sentence S.",
        "Print the reversed words separated by a single space.",
        "1 ≤ |S| ≤ 10^5",
        [
            {"input": "  the   sky is blue  \n", "expected_output": "blue is sky the", "explanation": "Extra spaces are collapsed and word order reversed."},
            {"input": "hello world\n", "expected_output": "world hello", "explanation": "Two words swapped."},
        ],
        [
            {"input": "singleword\n", "expected_output": "singleword"},
            {"input": "one two three four\n", "expected_output": "four three two one"},
            {"input": "  AI   Student   Copilot \n", "expected_output": "Copilot Student AI"},
        ],
        "import sys\ns = sys.stdin.read().strip()\nprint(' '.join(s.split()[::-1]))",
        "Time: O(|S|), Space: O(|S|)",
        "Split ignoring extra whitespace, reverse the list of words, and join with a single space.",
    ),
    _p(
        "CB-L19", "Binary Search on Sorted Array", "low", "Searching & Basics", "checklist", "Checklist · Searching",
        "Given a strictly increasing array A of N integers and a target X, return the 0-based index of X using binary search, or -1 if X is absent.",
        "First line: integers N and X.\nSecond line: N space-separated sorted integers.",
        "Print the 0-based index of X, or -1.",
        "1 ≤ N ≤ 10^5, -10^9 ≤ A[i], X ≤ 10^9",
        [
            {"input": "6 9\n-1 0 3 5 9 12\n", "expected_output": "4", "explanation": "A[4] = 9."},
            {"input": "6 2\n-1 0 3 5 9 12\n", "expected_output": "-1", "explanation": "2 is not present in the array."},
        ],
        [
            {"input": "1 5\n5\n", "expected_output": "0"},
            {"input": "5 -10\n-10 -5 0 5 10\n", "expected_output": "0"},
            {"input": "5 10\n-10 -5 0 5 10\n", "expected_output": "4"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn, x = data[0], data[1]\narr = data[2:2+n]\nlo, hi = 0, n - 1\nans = -1\nwhile lo <= hi:\n    mid = (lo + hi) // 2\n    if arr[mid] == x:\n        ans = mid; break\n    elif arr[mid] < x:\n        lo = mid + 1\n    else:\n        hi = mid - 1\nprint(ans)",
        "Time: O(log N), Space: O(1)",
        "Use `mid = lo + (hi - lo) // 2` to avoid overflow in C++/Java.",
    ),
    _p(
        "CB-L20", "First and Last Occurrence", "low", "Searching & Basics", "checklist", "Checklist · Searching",
        "Given a sorted non-decreasing array A of N integers and a target X, find the 0-based index of its first and last occurrence. If X does not appear, print `-1 -1`.",
        "First line: integers N and X.\nSecond line: N space-separated non-decreasing integers.",
        "Print two space-separated integers: firstIndex lastIndex.",
        "1 ≤ N ≤ 10^5",
        [
            {"input": "6 8\n5 7 7 8 8 10\n", "expected_output": "3 4", "explanation": "8 appears from index 3 to index 4."},
            {"input": "6 6\n5 7 7 8 8 10\n", "expected_output": "-1 -1", "explanation": "6 does not exist in A."},
        ],
        [
            {"input": "5 7\n7 7 7 7 7\n", "expected_output": "0 4"},
            {"input": "1 3\n3\n", "expected_output": "0 0"},
            {"input": "4 10\n1 2 3 4\n", "expected_output": "-1 -1"},
        ],
        "import bisect, sys\ndata = list(map(int, sys.stdin.read().split()))\nn, x = data[0], data[1]\narr = data[2:2+n]\nl = bisect.bisect_left(arr, x)\nif l == n or arr[l] != x:\n    print(-1, -1)\nelse:\n    r = bisect.bisect_right(arr, x) - 1\n    print(l, r)",
        "Time: O(log N), Space: O(1)",
        "Run two binary searches: lower bound for first occurrence and upper bound - 1 for last.",
    ),
    _p(
        "CB-L21", "Balanced Parentheses", "low", "Searching & Basics", "checklist", "Checklist · Stacks",
        "Given a string S containing only '(', ')', '{', '}', '[', and ']', determine whether the brackets are validly matched and properly nested.",
        "A single line containing string S.",
        "Print YES if balanced, otherwise print NO.",
        "1 ≤ |S| ≤ 10^5",
        [
            {"input": "({[]})\n", "expected_output": "YES", "explanation": "Every opening bracket closes in LIFO order."},
            {"input": "([)]\n", "expected_output": "NO", "explanation": "Brackets cross improperly."},
        ],
        [
            {"input": "(((())))\n", "expected_output": "YES"},
            {"input": "]\n", "expected_output": "NO"},
            {"input": "(()\n", "expected_output": "NO"},
        ],
        "import sys\ns = sys.stdin.read().strip()\nst = []\npairs = {')': '(', ']': '[', '}': '{'}\nok = True\nfor ch in s:\n    if ch in '([{':\n        st.append(ch)\n    elif not st or st.pop() != pairs.get(ch):\n        ok = False; break\nprint('YES' if ok and not st else 'NO')",
        "Time: O(N), Space: O(N) stack",
        "Push opening brackets onto a stack; on each closing bracket verify the top matches, and ensure stack ends empty.",
    ),
    _p(
        "CB-L22", "Best Time to Buy & Sell Stock", "low", "Searching & Basics", "checklist", "Checklist · Greedy",
        "Given daily stock prices P[0..N-1], choose one day to buy and a later day to sell to maximize profit. If no profit is possible, print 0.",
        "First line: integer N.\nSecond line: N space-separated integers representing daily prices.",
        "Print the maximum achievable profit.",
        "1 ≤ N ≤ 10^5, 0 ≤ P[i] ≤ 10^9",
        [
            {"input": "6\n7 1 5 3 6 4\n", "expected_output": "5", "explanation": "Buy at 1 (day 2), sell at 6 (day 5): profit = 5."},
            {"input": "5\n7 6 4 3 1\n", "expected_output": "0", "explanation": "Prices strictly decrease; best action is no transaction."},
        ],
        [
            {"input": "1\n10\n", "expected_output": "0"},
            {"input": "4\n2 10 1 8\n", "expected_output": "8"},
            {"input": "5\n3 3 3 3 3\n", "expected_output": "0"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\nprices = data[1:1+n]\nmn = prices[0]\nbest = 0\nfor p in prices[1:]:\n    if p < mn:\n        mn = p\n    elif p - mn > best:\n        best = p - mn\nprint(best)",
        "Time: O(N), Space: O(1)",
        "Track the minimum price seen so far and update `max_profit = max(max_profit, price - min_price)`.",
    ),
    # Online Competitive Classics (Low)
    _p(
        "CB-LO1", "Even-Odd Partition Sum", "low", "Logical Thinking", "online_classic", "Online Classic · Competitive",
        "You receive N positive integer tokens. Collect all even tokens into Bag A and all odd tokens into Bag B. Print the absolute difference between the total value of Bag A and Bag B.",
        "First line: integer N.\nSecond line: N space-separated integers.",
        "Print a single non-negative integer: |sum(even) - sum(odd)|.",
        "1 ≤ N ≤ 10^5, 1 ≤ A[i] ≤ 10^9",
        [
            {"input": "5\n1 2 3 4 5\n", "expected_output": "3", "explanation": "Even sum = 6, odd sum = 9, |6 - 9| = 3."},
            {"input": "3\n2 4 6\n", "expected_output": "12", "explanation": "Even sum = 12, odd sum = 0, |12 - 0| = 12."},
        ],
        [
            {"input": "4\n10 10 11 9\n", "expected_output": "0"},
            {"input": "1\n7\n", "expected_output": "7"},
            {"input": "6\n100 1 200 2 300 3\n", "expected_output": "598"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\narr = data[1:1+n]\neven = sum(x for x in arr if x % 2 == 0)\nodd = sum(x for x in arr if x % 2 != 0)\nprint(abs(even - odd))",
        "Time: O(N), Space: O(1)",
        "Use 64-bit integers since sums can exceed 32-bit `int` when N is large.",
    ),
    _p(
        "CB-LO2", "Count Distinct Digits in Range", "low", "Math & Logic", "online_classic", "Online Classic · Problem Solving",
        "Given an integer range [L, R], find the smallest integer X (L ≤ X ≤ R) whose decimal digits are all distinct. If no such integer exists, print -1.",
        "A single line containing two integers L and R.",
        "Print the smallest valid integer X, or -1 if none exists.",
        "1 ≤ L ≤ R ≤ 10^5",
        [
            {"input": "100 120\n", "expected_output": "102", "explanation": "100 and 101 repeat digits; 102 has all distinct digits."},
            {"input": "11 11\n", "expected_output": "-1", "explanation": "11 repeats digit 1."},
        ],
        [
            {"input": "1 10\n", "expected_output": "1"},
            {"input": "1987 2015\n", "expected_output": "1987"},
            {"input": "1988 2020\n", "expected_output": "2013"},
        ],
        "import sys\nl, r = map(int, sys.stdin.read().split())\nans = -1\nfor x in range(l, r + 1):\n    s = str(x)\n    if len(set(s)) == len(s):\n        ans = x; break\nprint(ans)",
        "Time: O((R - L + 1) · log R), Space: O(1)",
        "For each candidate X, convert to string/digit-bitmask and check if all digits are unique.",
    ),
    _p(
        "CB-LO3", "Minimum Coins for Exact Bill", "low", "Greedy Logic", "online_classic", "Online Classic · Competitive",
        "A vending machine dispenses notes/coins of denominations 100, 50, 10, 5, 2, and 1. Given an exact bill amount N, find the minimum number of notes/coins needed to pay N.",
        "A single line containing integer N.",
        "Print the minimum number of notes/coins required.",
        "0 ≤ N ≤ 10^9",
        [
            {"input": "242\n", "expected_output": "7", "explanation": "100+100+10+10+10+10+2 = 7 notes/coins."},
            {"input": "100\n", "expected_output": "1", "explanation": "A single 100 note pays exactly."},
        ],
        [
            {"input": "0\n", "expected_output": "0"},
            {"input": "99\n", "expected_output": "8"},
            {"input": "1234\n", "expected_output": "17"},
        ],
        "import sys\nn = int(sys.stdin.read().strip())\ncnt = 0\nfor c in (100, 50, 10, 5, 2, 1):\n    cnt += n // c\n    n %= c\nprint(cnt)",
        "Time: O(1), Space: O(1)",
        "Because these denominations are canonical, greedily taking the largest denomination first is optimal.",
    ),

    # ========================================================================
    # MEDIUM (Core DSA) — 18 Checklist + 2 Online Classics = 20 Problems
    # ========================================================================
    _p(
        "CB-M01", "Maximum Subarray (Kadane's)", "medium", "Arrays & Two Pointers", "checklist", "Checklist · Arrays",
        "Given an integer array A of length N (which may contain negative numbers), find the contiguous non-empty subarray with the largest sum and output that sum.",
        "First line: integer N.\nSecond line: N space-separated integers.",
        "Print the maximum contiguous subarray sum.",
        "1 ≤ N ≤ 10^5, -10^9 ≤ A[i] ≤ 10^9",
        [
            {"input": "9\n-2 1 -3 4 -1 2 1 -5 4\n", "expected_output": "6", "explanation": "Subarray [4, -1, 2, 1] yields sum 6."},
            {"input": "3\n-5 -2 -9\n", "expected_output": "-2", "explanation": "Best non-empty subarray is [-2]."},
        ],
        [
            {"input": "1\n7\n", "expected_output": "7"},
            {"input": "5\n5 4 -1 7 8\n", "expected_output": "23"},
            {"input": "4\n-1 -2 3 -1\n", "expected_output": "3"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\narr = data[1:1+n]\ncur = best = arr[0]\nfor x in arr[1:]:\n    cur = max(x, cur + x)\n    best = max(best, cur)\nprint(best)",
        "Time: O(N), Space: O(1)",
        "Kadane's algorithm: initialize both `cur` and `best` to `A[0]` so all-negative arrays work correctly.",
    ),
    _p(
        "CB-M02", "Maximum Product Subarray", "medium", "Arrays & Two Pointers", "checklist", "Checklist · Arrays",
        "Given an integer array A of length N, find the contiguous non-empty subarray that has the largest product and output that product.",
        "First line: integer N.\nSecond line: N space-separated integers.",
        "Print the maximum subarray product.",
        "1 ≤ N ≤ 10^4, -10 ≤ A[i] ≤ 10",
        [
            {"input": "4\n2 3 -2 4\n", "expected_output": "6", "explanation": "[2, 3] has product 6."},
            {"input": "3\n-2 0 -1\n", "expected_output": "0", "explanation": "Subarray [0] gives product 0."},
        ],
        [
            {"input": "4\n-2 3 -4 1\n", "expected_output": "24"},
            {"input": "1\n-5\n", "expected_output": "-5"},
            {"input": "5\n2 -5 -2 -4 3\n", "expected_output": "24"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\narr = data[1:1+n]\ncur_max = cur_min = ans = arr[0]\nfor x in arr[1:]:\n    if x < 0:\n        cur_max, cur_min = cur_min, cur_max\n    cur_max = max(x, cur_max * x)\n    cur_min = min(x, cur_min * x)\n    ans = max(ans, cur_max)\nprint(ans)",
        "Time: O(N), Space: O(1)",
        "Track BOTH running max and running min products because multiplying by a negative flips their roles.",
    ),
    _p(
        "CB-M03", "3Sum Unique Triplets", "medium", "Arrays & Two Pointers", "checklist", "Checklist · Two Pointers",
        "Given an array A of N integers, count how many UNIQUE triplets (a, b, c) with distinct indices satisfy a + b + c == 0, and print them sorted lexicographically (or print NONE if there are none).",
        "First line: integer N.\nSecond line: N space-separated integers.",
        "Print each unique sorted triplet on its own line (space-separated), in ascending lexicographical order. Print NONE if no triplet sums to 0.",
        "3 ≤ N ≤ 2000, -10^5 ≤ A[i] ≤ 10^5",
        [
            {"input": "6\n-1 0 1 2 -1 -4\n", "expected_output": "-1 -1 2\n-1 0 1", "explanation": "Two distinct zero-sum triplets exist."},
            {"input": "3\n1 2 -2\n", "expected_output": "NONE", "explanation": "No triplet sums to 0."},
        ],
        [
            {"input": "4\n0 0 0 0\n", "expected_output": "0 0 0"},
            {"input": "5\n-2 0 1 1 2\n", "expected_output": "-2 0 2\n-2 1 1"},
            {"input": "4\n3 -2 1 0\n", "expected_output": "NONE"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\na = sorted(data[1:1+n])\nres = []\nfor i in range(n - 2):\n    if i > 0 and a[i] == a[i - 1]:\n        continue\n    l, r = i + 1, n - 1\n    while l < r:\n        s = a[i] + a[l] + a[r]\n        if s == 0:\n            res.append(f'{a[i]} {a[l]} {a[r]}')\n            l += 1; r -= 1\n            while l < r and a[l] == a[l - 1]: l += 1\n            while l < r and a[r] == a[r + 1]: r -= 1\n        elif s < 0:\n            l += 1\n        else:\n            r -= 1\nprint('\\n'.join(res) if res else 'NONE')",
        "Time: O(N²), Space: O(1) extra",
        "Sort the array first, fix `a[i]`, use two pointers `(l, r)`, and skip duplicates at all three positions.",
    ),
    _p(
        "CB-M04", "Product of Array Except Self", "medium", "Arrays & Two Pointers", "checklist", "Checklist · Prefix/Suffix",
        "Given an array A of N integers, construct an array B where B[i] is the product of all elements of A except A[i], WITHOUT using division.",
        "First line: integer N.\nSecond line: N space-separated integers.",
        "Print N space-separated integers B[0..N-1].",
        "2 ≤ N ≤ 10^5, -30 ≤ A[i] ≤ 30",
        [
            {"input": "4\n1 2 3 4\n", "expected_output": "24 12 8 6", "explanation": "Each output excludes the element at its own index."},
            {"input": "5\n-1 1 0 -3 3\n", "expected_output": "0 0 9 0 0", "explanation": "Zeros are handled seamlessly without division."},
        ],
        [
            {"input": "3\n2 0 0\n", "expected_output": "0 0 0"},
            {"input": "2\n5 9\n", "expected_output": "9 5"},
            {"input": "4\n-2 -3 -4 -5\n", "expected_output": "-60 -40 -30 -24"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\na = data[1:1+n]\nout = [1] * n\np = 1\nfor i in range(n):\n    out[i] = p\n    p *= a[i]\np = 1\nfor i in range(n - 1, -1, -1):\n    out[i] *= p\n    p *= a[i]\nprint(' '.join(map(str, out)))",
        "Time: O(N), Space: O(1) extra",
        "Perform one left-to-right prefix product pass and one right-to-left suffix product pass.",
    ),
    _p(
        "CB-M05", "Merge Overlapping Intervals", "medium", "Arrays & Two Pointers", "checklist", "Checklist · Intervals",
        "Given N closed intervals [L, R], merge all overlapping intervals (touching endpoints like [1,4] and [4,5] also merge) and output the sorted disjoint intervals.",
        "First line: integer N.\nNext N lines: two integers L and R.",
        "Print each merged interval `L R` on its own line in ascending order of L.",
        "1 ≤ N ≤ 10^5, 0 ≤ L ≤ R ≤ 10^9",
        [
            {"input": "4\n1 3\n2 6\n8 10\n15 18\n", "expected_output": "1 6\n8 10\n15 18", "explanation": "[1,3] and [2,6] overlap into [1,6]."},
            {"input": "2\n1 4\n4 5\n", "expected_output": "1 5", "explanation": "Intervals touching at 4 merge."},
        ],
        [
            {"input": "3\n6 8\n1 9\n2 4\n", "expected_output": "1 9"},
            {"input": "1\n5 10\n", "expected_output": "5 10"},
            {"input": "3\n1 2\n3 4\n5 6\n", "expected_output": "1 2\n3 4\n5 6"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\nivs = sorted((data[1 + 2*i], data[2 + 2*i]) for i in range(n))\nmerged = [list(ivs[0])]\nfor l, r in ivs[1:]:\n    if l <= merged[-1][1]:\n        merged[-1][1] = max(merged[-1][1], r)\n    else:\n        merged.append([l, r])\nprint('\\n'.join(f'{l} {r}' for l, r in merged))",
        "Time: O(N log N), Space: O(N)",
        "Sort intervals by start time, then extend the last merged interval whenever `l <= prev_r`.",
    ),
    _p(
        "CB-M06", "Dutch National Flag (0, 1, 2)", "medium", "Arrays & Two Pointers", "checklist", "Checklist · Two Pointers",
        "Given an array containing only 0s, 1s, and 2s, sort it in ascending order in a single linear pass using O(1) extra space.",
        "First line: integer N.\nSecond line: N space-separated integers (each 0, 1, or 2).",
        "Print the sorted array on one line separated by single spaces.",
        "1 ≤ N ≤ 10^5, A[i] ∈ {0, 1, 2}",
        [
            {"input": "6\n2 0 2 1 1 0\n", "expected_output": "0 0 1 1 2 2", "explanation": "Sorted in-place using low, mid, high pointers."},
            {"input": "3\n2 0 1\n", "expected_output": "0 1 2", "explanation": "Classic three-way partition."},
        ],
        [
            {"input": "5\n2 2 2 2 2\n", "expected_output": "2 2 2 2 2"},
            {"input": "5\n1 0 2 0 1\n", "expected_output": "0 0 1 1 2"},
            {"input": "1\n0\n", "expected_output": "0"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\na = data[1:1+n]\nlo, mid, hi = 0, 0, n - 1\nwhile mid <= hi:\n    if a[mid] == 0:\n        a[lo], a[mid] = a[mid], a[lo]\n        lo += 1; mid += 1\n    elif a[mid] == 1:\n        mid += 1\n    else:\n        a[mid], a[hi] = a[hi], a[mid]\n        hi -= 1\nprint(' '.join(map(str, a)))",
        "Time: O(N), Space: O(1) single pass",
        "When swapping `a[mid]` with `a[hi]`, do NOT increment `mid` until the incoming value is inspected.",
    ),
    _p(
        "CB-M07", "Search in Rotated Sorted Array", "medium", "Binary Search & Rotated Arrays", "checklist", "Checklist · Binary Search",
        "A strictly increasing array of distinct integers was rotated at an unknown pivot. Given the rotated array and a target X, return its 0-based index in O(log N) time, or -1 if absent.",
        "First line: integers N and X.\nSecond line: N space-separated integers.",
        "Print the 0-based index of X, or -1.",
        "1 ≤ N ≤ 10^5",
        [
            {"input": "7 0\n4 5 6 7 0 1 2\n", "expected_output": "4", "explanation": "0 is located at index 4."},
            {"input": "7 3\n4 5 6 7 0 1 2\n", "expected_output": "-1", "explanation": "3 does not exist in the array."},
        ],
        [
            {"input": "1 0\n1\n", "expected_output": "-1"},
            {"input": "2 1\n3 1\n", "expected_output": "1"},
            {"input": "5 5\n5 1 2 3 4\n", "expected_output": "0"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn, x = data[0], data[1]\na = data[2:2+n]\nlo, hi = 0, n - 1\nans = -1\nwhile lo <= hi:\n    mid = (lo + hi) // 2\n    if a[mid] == x:\n        ans = mid; break\n    if a[lo] <= a[mid]:\n        if a[lo] <= x < a[mid]: hi = mid - 1\n        else: lo = mid + 1\n    else:\n        if a[mid] < x <= a[hi]: lo = mid + 1\n        else: hi = mid - 1\nprint(ans)",
        "Time: O(log N), Space: O(1)",
        "At every step, at least one half (`[lo..mid]` or `[mid..hi]`) is sorted — test if `x` lies inside it.",
    ),
    _p(
        "CB-M08", "Min in Rotated Sorted Array", "medium", "Binary Search & Rotated Arrays", "checklist", "Checklist · Binary Search",
        "Given a rotated sorted array of N distinct integers, find the minimum element in O(log N) time.",
        "First line: integer N.\nSecond line: N space-separated distinct integers.",
        "Print the minimum element.",
        "1 ≤ N ≤ 10^5",
        [
            {"input": "5\n3 4 5 1 2\n", "expected_output": "1", "explanation": "Pivot rotated original [1,2,3,4,5]."},
            {"input": "4\n11 13 15 17\n", "expected_output": "11", "explanation": "Array is unrotated."},
        ],
        [
            {"input": "7\n4 5 6 7 0 1 2\n", "expected_output": "0"},
            {"input": "2\n2 1\n", "expected_output": "1"},
            {"input": "1\n99\n", "expected_output": "99"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\na = data[1:1+n]\nlo, hi = 0, n - 1\nwhile lo < hi:\n    mid = (lo + hi) // 2\n    if a[mid] > a[hi]:\n        lo = mid + 1\n    else:\n        hi = mid\nprint(a[lo])",
        "Time: O(log N), Space: O(1)",
        "Compare `a[mid]` with `a[hi]`: if greater, minimum is strictly to the right (`mid + 1`).",
    ),
    _p(
        "CB-M09", "Longest Substring Without Repeats", "medium", "Sliding Window & Hashing", "checklist", "Checklist · Sliding Window",
        "Given a string S (no whitespace required to be ignored), find the length of the longest contiguous substring without repeating characters.",
        "A single line containing string S.",
        "Print a single integer: the maximum length.",
        "0 ≤ |S| ≤ 10^5",
        [
            {"input": "abcabcbb\n", "expected_output": "3", "explanation": "'abc' has length 3 with all distinct characters."},
            {"input": "bbbbb\n", "expected_output": "1", "explanation": "'b' is the longest unique substring."},
        ],
        [
            {"input": "pwwkew\n", "expected_output": "3"},
            {"input": "abcdef\n", "expected_output": "6"},
            {"input": "dvdf\n", "expected_output": "3"},
        ],
        "import sys\ns = sys.stdin.read().rstrip('\\r\\n')\nlast = {}\nlo = 0\nbest = 0\nfor i, ch in enumerate(s):\n    if ch in last and last[ch] >= lo:\n        lo = last[ch] + 1\n    last[ch] = i\n    best = max(best, i - lo + 1)\nprint(best)",
        "Time: O(N), Space: O(min(N, Σ))",
        "Sliding window with last-seen index map jumps `lo` directly past the previous occurrence.",
    ),
    _p(
        "CB-M10", "Subarray Sum Equals K", "medium", "Sliding Window & Hashing", "checklist", "Checklist · Hashing",
        "Given an integer array A (which may include negatives and zeros) and an integer K, count the total number of contiguous non-empty subarrays whose elements sum exactly to K.",
        "First line: integers N and K.\nSecond line: N space-separated integers.",
        "Print the count of matching subarrays.",
        "1 ≤ N ≤ 10^5, -10^9 ≤ K ≤ 10^9",
        [
            {"input": "3 2\n1 1 1\n", "expected_output": "2", "explanation": "[1,1] at indices 0..1 and 1..2."},
            {"input": "3 3\n1 2 3\n", "expected_output": "2", "explanation": "[1,2] and [3]."},
        ],
        [
            {"input": "5 0\n1 -1 0 1 -1\n", "expected_output": "7"},
            {"input": "4 5\n2 3 -5 5\n", "expected_output": "3"},
            {"input": "3 -1\n-1 -1 1\n", "expected_output": "3"},
        ],
        "from collections import defaultdict\nimport sys\ndata = list(map(int, sys.stdin.read().split()))\nn, k = data[0], data[1]\narr = data[2:2+n]\ncnt = defaultdict(int)\ncnt[0] = 1\npref = 0\nans = 0\nfor x in arr:\n    pref += x\n    ans += cnt[pref - k]\n    cnt[pref] += 1\nprint(ans)",
        "Time: O(N), Space: O(N)",
        "Prefix sum + frequency hash map works even with negative numbers (unlike simple sliding window).",
    ),
    _p(
        "CB-M11", "Group Anagrams", "medium", "Sliding Window & Hashing", "checklist", "Checklist · Hashing",
        "Given N lowercase words, group words that are anagrams of each other. Sort words inside each group alphabetically, and sort the groups by their first word alphabetically.",
        "First line: integer N.\nSecond line: N space-separated lowercase words.",
        "Print each anagram group on a separate line with space-separated words.",
        "1 ≤ N ≤ 10^4, 1 ≤ |word| ≤ 50",
        [
            {"input": "6\neat tea tan ate nat bat\n", "expected_output": "ate eat tea\nbat\nnat tan", "explanation": "Three groups sorted internally and by first word."},
            {"input": "1\na\n", "expected_output": "a", "explanation": "Single word forms one group."},
        ],
        [
            {"input": "4\nab ba cd dc\n", "expected_output": "ab ba\ncd dc"},
            {"input": "3\ncat act tac\n", "expected_output": "act cat tac"},
            {"input": "3\nz a m\n", "expected_output": "a\nm\nz"},
        ],
        "from collections import defaultdict\nimport sys\ndata = sys.stdin.read().split()\nn = int(data[0])\nwords = data[1:1+n]\ngroups = defaultdict(list)\nfor w in words:\n    groups[''.join(sorted(w))].append(w)\nres = [sorted(g) for g in groups.values()]\nres.sort(key=lambda g: g[0])\nprint('\\n'.join(' '.join(g) for g in res))",
        "Time: O(N · L log L), Space: O(N · L)",
        "Use sorted word (or 26-char count tuple) as hash key, then sort groups canonically.",
    ),
    _p(
        "CB-M12", "Longest Consecutive Sequence", "medium", "Sliding Window & Hashing", "checklist", "Checklist · Hashing",
        "Given an unsorted array of N integers, find the length of the longest sequence of consecutive integer values (e.g. 1, 2, 3, 4) in O(N) average time.",
        "First line: integer N.\nSecond line: N space-separated integers.",
        "Print a single integer: length of the longest consecutive sequence.",
        "0 ≤ N ≤ 10^5, -10^9 ≤ A[i] ≤ 10^9",
        [
            {"input": "6\n100 4 200 1 3 2\n", "expected_output": "4", "explanation": "The consecutive sequence is [1, 2, 3, 4]."},
            {"input": "10\n0 3 7 2 5 8 4 6 0 1\n", "expected_output": "9", "explanation": "Sequence 0..8 has length 9 (duplicates ignored)."},
        ],
        [
            {"input": "0\n", "expected_output": "0"},
            {"input": "4\n10 30 50 70\n", "expected_output": "1"},
            {"input": "5\n-2 -1 0 1 5\n", "expected_output": "4"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nif not data or data[0] == 0:\n    print(0)\nelse:\n    s = set(data[1:1+data[0]])\n    best = 0\n    for x in s:\n        if x - 1 not in s:\n            cur = x\n            while cur in s:\n                cur += 1\n            best = max(best, cur - x)\n    print(best)",
        "Time: O(N) avg, Space: O(N)",
        "Put all values into a hash set and start counting streaks ONLY when `x - 1` is not in the set.",
    ),
    _p(
        "CB-M13", "Next Greater Element", "medium", "Stacks & Queues", "checklist", "Checklist · Monotonic Stack",
        "Given an array A of N integers, for each element find the first strictly greater element to its right. If none exists, output -1 for that position.",
        "First line: integer N.\nSecond line: N space-separated integers.",
        "Print N space-separated integers representing the next greater element for each index.",
        "1 ≤ N ≤ 10^5",
        [
            {"input": "4\n4 5 2 25\n", "expected_output": "5 25 25 -1", "explanation": "Each element maps to the first larger element on its right."},
            {"input": "4\n13 7 6 12\n", "expected_output": "-1 12 12 -1", "explanation": "13 has no greater element right of it."},
        ],
        [
            {"input": "5\n5 4 3 2 1\n", "expected_output": "-1 -1 -1 -1 -1"},
            {"input": "5\n1 2 3 4 5\n", "expected_output": "2 3 4 5 -1"},
            {"input": "1\n10\n", "expected_output": "-1"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\na = data[1:1+n]\nres = [-1] * n\nst = []\nfor i, x in enumerate(a):\n    while st and a[st[-1]] < x:\n        res[st.pop()] = x\n    st.append(i)\nprint(' '.join(map(str, res)))",
        "Time: O(N), Space: O(N) monotonic stack",
        "Keep a decreasing stack of indices; pop and resolve whenever a strictly larger value arrives.",
    ),
    _p(
        "CB-M14", "Min Stack Operations", "medium", "Stacks & Queues", "checklist", "Checklist · Design",
        "Simulate a stack supporting O(1) operations over Q commands:\n- `PUSH x`: push integer x\n- `POP`: pop top (ignore if empty)\n- `TOP`: print top element (or EMPTY)\n- `MIN`: print current minimum element (or EMPTY)",
        "First line: integer Q.\nNext Q lines: one operation per line.",
        "Print one output line for each `TOP` or `MIN` query.",
        "1 ≤ Q ≤ 10^5, -10^9 ≤ x ≤ 10^9",
        [
            {"input": "7\nPUSH -2\nPUSH 0\nPUSH -3\nMIN\nPOP\nTOP\nMIN\n", "expected_output": "-3\n0\n-2", "explanation": "After popping -3, minimum restores to -2."},
            {"input": "2\nPOP\nMIN\n", "expected_output": "EMPTY", "explanation": "Stack is empty."},
        ],
        [
            {"input": "6\nPUSH 5\nPUSH 5\nMIN\nPOP\nMIN\nTOP\n", "expected_output": "5\n5\n5"},
            {"input": "5\nPUSH 3\nPUSH 1\nPOP\nPOP\nTOP\n", "expected_output": "EMPTY"},
            {"input": "5\nPUSH 10\nPUSH 2\nPUSH 8\nMIN\nTOP\n", "expected_output": "2\n8"},
        ],
        "import sys\nlines = [ln.strip() for ln in sys.stdin.read().splitlines() if ln.strip()]\nq = int(lines[0])\nst, mins = [], []\nout = []\nfor ln in lines[1:1+q]:\n    parts = ln.split()\n    op = parts[0]\n    if op == 'PUSH':\n        v = int(parts[1])\n        st.append(v)\n        mins.append(v if not mins else min(v, mins[-1]))\n    elif op == 'POP':\n        if st:\n            st.pop(); mins.pop()\n    elif op == 'TOP':\n        out.append(str(st[-1]) if st else 'EMPTY')\n    elif op == 'MIN':\n        out.append(str(mins[-1]) if mins else 'EMPTY')\nprint('\\n'.join(out))",
        "Time: O(1) per op, Space: O(Q)",
        "Maintain an auxiliary min-stack tracking the running minimum at every depth.",
    ),
    _p(
        "CB-M15", "Longest Increasing Subsequence", "medium", "Dynamic Programming", "checklist", "Checklist · DP",
        "Given an integer array A of length N, find the length of the longest strictly increasing subsequence (not necessarily contiguous).",
        "First line: integer N.\nSecond line: N space-separated integers.",
        "Print a single integer: the LIS length.",
        "1 ≤ N ≤ 10^5, -10^9 ≤ A[i] ≤ 10^9",
        [
            {"input": "8\n10 9 2 5 3 7 101 18\n", "expected_output": "4", "explanation": "One LIS is [2, 3, 7, 101]."},
            {"input": "4\n7 7 7 7\n", "expected_output": "1", "explanation": "Strictly increasing means duplicates don't extend length."},
        ],
        [
            {"input": "6\n0 1 0 3 2 3\n", "expected_output": "4"},
            {"input": "5\n5 4 3 2 1\n", "expected_output": "1"},
            {"input": "1\n42\n", "expected_output": "1"},
        ],
        "import bisect, sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\ntails = []\nfor x in data[1:1+n]:\n    i = bisect.bisect_left(tails, x)\n    if i == len(tails): tails.append(x)\n    else: tails[i] = x\nprint(len(tails))",
        "Time: O(N log N), Space: O(N)",
        "Patience sorting: keep minimal ending value for each subsequence length and binary search via `lower_bound`.",
    ),
    _p(
        "CB-M16", "Word Break Check", "medium", "Dynamic Programming", "checklist", "Checklist · DP",
        "Given a string S and a dictionary of M words, determine if S can be segmented into a space-separated sequence of one or more dictionary words (words may be reused).",
        "First line: string S.\nSecond line: integer M.\nThird line: M space-separated dictionary words.",
        "Print YES if S can be segmented, otherwise print NO.",
        "1 ≤ |S| ≤ 500, 1 ≤ M ≤ 1000",
        [
            {"input": "leetcode\n2\nleet code\n", "expected_output": "YES", "explanation": "'leetcode' splits into 'leet' + 'code'."},
            {"input": "catsandog\n5\ncats dog sand and cat\n", "expected_output": "NO", "explanation": "No complete segmentation exists."},
        ],
        [
            {"input": "applepenapple\n2\napple pen\n", "expected_output": "YES"},
            {"input": "aaaaaaa\n2\naaaa aaa\n", "expected_output": "YES"},
            {"input": "bb\n2\na b\n", "expected_output": "YES"},
        ],
        "import sys\nlines = [ln.strip() for ln in sys.stdin.read().splitlines() if ln.strip()]\ns = lines[0]\nwords = set(lines[2].split())\nn = len(s)\ndp = [False] * (n + 1)\ndp[0] = True\nfor i in range(1, n + 1):\n    for j in range(i):\n        if dp[j] and s[j:i] in words:\n            dp[i] = True; break\nprint('YES' if dp[n] else 'NO')",
        "Time: O(N²), Space: O(N + Dict)",
        "`dp[i]` is True if prefix `S[0..i)` can be formed from dictionary words.",
    ),
    _p(
        "CB-M17", "Coin Change (Min Coins)", "medium", "Dynamic Programming", "checklist", "Checklist · DP",
        "Given N distinct positive coin denominations (unlimited supply of each) and a target amount A, find the minimum number of coins required to sum to A. Print -1 if impossible.",
        "First line: integers N and A.\nSecond line: N space-separated coin denominations.",
        "Print the minimum number of coins, or -1 if A cannot be formed.",
        "1 ≤ N ≤ 50, 0 ≤ A ≤ 10^4",
        [
            {"input": "3 11\n1 2 5\n", "expected_output": "3", "explanation": "11 = 5 + 5 + 1."},
            {"input": "1 3\n2\n", "expected_output": "-1", "explanation": "Only coin 2 cannot sum to 3."},
        ],
        [
            {"input": "3 0\n1 2 5\n", "expected_output": "0"},
            {"input": "3 6\n1 3 4\n", "expected_output": "2"},
            {"input": "2 7\n2 4\n", "expected_output": "-1"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn, amt = data[0], data[1]\ncoins = data[2:2+n]\nINF = amt + 1\ndp = [INF] * (amt + 1)\ndp[0] = 0\nfor a in range(1, amt + 1):\n    for c in coins:\n        if c <= a and dp[a - c] + 1 < dp[a]:\n            dp[a] = dp[a - c] + 1\nprint(dp[amt] if dp[amt] <= amt else -1)",
        "Time: O(N · A), Space: O(A)",
        "Bottom-up unbounded knapsack DP; note greedy fails on cases like coins `[1, 3, 4]` for amount `6`!",
    ),
    _p(
        "CB-M18", "Grid Unique Paths", "medium", "Dynamic Programming", "checklist", "Checklist · DP",
        "A robot starts at the top-left corner (0, 0) of an R × C grid and can move ONLY right or down. Count the number of unique paths to reach the bottom-right corner (R-1, C-1).",
        "A single line containing two integers R and C.",
        "Print the number of unique paths.",
        "1 ≤ R, C ≤ 30",
        [
            {"input": "3 7\n", "expected_output": "28", "explanation": "C(8, 2) = 28 unique paths."},
            {"input": "3 2\n", "expected_output": "3", "explanation": "RRD, RDR, DRR -> 3 paths."},
        ],
        [
            {"input": "1 1\n", "expected_output": "1"},
            {"input": "4 4\n", "expected_output": "20"},
            {"input": "10 10\n", "expected_output": "48620"},
        ],
        "import math, sys\nr, c = map(int, sys.stdin.read().split())\nprint(math.comb(r + c - 2, r - 1))",
        "Time: O(R·C) DP or O(min(R,C)) combinatorics",
        "Either fill `dp[i][j] = dp[i-1][j] + dp[i][j-1]` or compute `C(R + C - 2, R - 1)`.",
    ),
    # Online Classics (Medium)
    _p(
        "CB-MO1", "Aggressive Cows Placement", "medium", "Binary Search on Answer", "online_classic", "Online Classic · Binary Search",
        "Given N stall positions on a straight line and K cows, place all K cows in distinct stalls such that the minimum distance between any two cows is as LARGE as possible.",
        "First line: integers N and K.\nSecond line: N space-separated stall positions.",
        "Print the largest possible minimum distance.",
        "2 ≤ K ≤ N ≤ 10^5, 0 ≤ X[i] ≤ 10^9",
        [
            {"input": "5 3\n1 2 8 4 9\n", "expected_output": "3", "explanation": "Place cows at 1, 4, and 8 (min gap = 3)."},
            {"input": "4 2\n5 1 10 2\n", "expected_output": "9", "explanation": "Place cows at 1 and 10."},
        ],
        [
            {"input": "6 4\n0 3 4 7 10 9\n", "expected_output": "3"},
            {"input": "3 3\n1 5 10\n", "expected_output": "4"},
            {"input": "5 2\n10 10 10 10 10\n", "expected_output": "0"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn, k = data[0], data[1]\npos = sorted(data[2:2+n])\ndef can(dist):\n    cnt, last = 1, pos[0]\n    for x in pos[1:]:\n        if x - last >= dist:\n            cnt += 1; last = x\n            if cnt >= k: return True\n    return False\nlo, hi, ans = 0, pos[-1] - pos[0], 0\nwhile lo <= hi:\n    mid = (lo + hi) // 2\n    if can(mid): ans = mid; lo = mid + 1\n    else: hi = mid - 1\nprint(ans)",
        "Time: O(N log(maxX)), Space: O(1)",
        "Classic Binary Search on Answer: monotonicity lets you test feasibility greedily after sorting stalls.",
    ),
    _p(
        "CB-MO2", "Minimum Jumps to Reach End", "medium", "Greedy & Analysis", "online_classic", "Online Classic · Competitive",
        "Given an array A of N non-negative integers where A[i] is the maximum jump length forward from index i, find the minimum number of jumps to reach index N-1 from index 0. Print -1 if unreachable.",
        "First line: integer N.\nSecond line: N space-separated non-negative integers.",
        "Print minimum jumps needed, or -1 if the end cannot be reached.",
        "1 ≤ N ≤ 10^5, 0 ≤ A[i] ≤ 10^5",
        [
            {"input": "5\n2 3 1 1 4\n", "expected_output": "2", "explanation": "Jump 0 → 1 → 4 takes 2 jumps."},
            {"input": "4\n3 2 1 0\n", "expected_output": "1", "explanation": "Jump directly 0 → 3."},
        ],
        [
            {"input": "5\n3 2 1 0 4\n", "expected_output": "-1"},
            {"input": "1\n0\n", "expected_output": "0"},
            {"input": "6\n1 1 1 1 1 1\n", "expected_output": "5"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\na = data[1:1+n]\nif n <= 1:\n    print(0)\nelse:\n    jumps = cur_end = farthest = 0\n    for i in range(n - 1):\n        farthest = max(farthest, i + a[i])\n        if i == cur_end:\n            if farthest <= i:\n                jumps = -1; break\n            jumps += 1\n            cur_end = farthest\n            if cur_end >= n - 1:\n                break\n    print(jumps if cur_end >= n - 1 else -1)",
        "Time: O(N), Space: O(1) greedy BFS",
        "Maintain current jump boundary `cur_end` and next `farthest` reachable index; detect stuck when `farthest <= i`.",
    ),

    # ========================================================================
    # HIGH (Hard / Competitive) — 9 Checklist + 3 Online Classics = 12 Problems
    # ========================================================================
    _p(
        "CB-H01", "Median of Two Sorted Arrays", "high", "Arrays, Heaps & Intervals", "checklist", "Checklist · Hard Binary Search",
        "Given two sorted arrays A (size N) and B (size M), find the median of the combined sorted array. Output exact integer if whole, otherwise format to 1 decimal place (e.g. `2.5`).",
        "First line: integers N and M.\nSecond line: N sorted integers (or blank if N=0).\nThird line: M sorted integers (or blank if M=0).",
        "Print the median value (`2` or `2.5` format).",
        "0 ≤ N, M ≤ 10^5, N + M ≥ 1",
        [
            {"input": "2 1\n1 3\n2\n", "expected_output": "2", "explanation": "Merged [1, 2, 3] has median 2."},
            {"input": "2 2\n1 2\n3 4\n", "expected_output": "2.5", "explanation": "Merged [1, 2, 3, 4] has median (2+3)/2 = 2.5."},
        ],
        [
            {"input": "3 3\n1 4 7\n2 5 8\n", "expected_output": "4.5"},
            {"input": "1 2\n10\n1 2\n", "expected_output": "2"},
            {"input": "2 3\n-5 -1\n-3 0 4\n", "expected_output": "-1"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn, m = data[0], data[1]\nmerged = sorted(data[2:2+n+m])\ntot = len(merged)\nif tot % 2 == 1:\n    print(merged[tot // 2])\nelse:\n    s = merged[tot // 2 - 1] + merged[tot // 2]\n    print(s // 2 if s % 2 == 0 else f'{s / 2:.1f}')",
        "Time: O(log min(N, M)), Space: O(1)",
        "Partition the shorter array with binary search so `maxLeftA <= minRightB` and `maxLeftB <= minRightA`.",
    ),
    _p(
        "CB-H02", "Median from a Data Stream", "high", "Arrays, Heaps & Intervals", "checklist", "Checklist · Two Heaps",
        "Process Q stream commands:\n- `ADD x`: add integer x to the stream\n- `MEDIAN`: output current median (exact integer if whole, or 1 decimal place like `1.5`).",
        "First line: integer Q.\nNext Q lines: `ADD x` or `MEDIAN`.",
        "Print one line per `MEDIAN` command.",
        "1 ≤ Q ≤ 10^5, -10^9 ≤ x ≤ 10^9",
        [
            {"input": "5\nADD 1\nADD 2\nMEDIAN\nADD 3\nMEDIAN\n", "expected_output": "1.5\n2", "explanation": "Median of [1,2] is 1.5; median of [1,2,3] is 2."},
            {"input": "4\nADD 10\nADD 2\nADD 4\nMEDIAN\n", "expected_output": "4", "explanation": "Sorted [2,4,10] has median 4."},
        ],
        [
            {"input": "6\nADD -5\nADD -1\nMEDIAN\nADD 3\nADD 7\nMEDIAN\n", "expected_output": "-3\n1"},
            {"input": "3\nADD 5\nADD 5\nMEDIAN\n", "expected_output": "5"},
            {"input": "5\nADD 4\nMEDIAN\nADD 1\nADD 2\nMEDIAN\n", "expected_output": "4\n2"},
        ],
        "import heapq, sys\nlines = [ln.strip() for ln in sys.stdin.read().splitlines() if ln.strip()]\nq = int(lines[0])\nlo, hi = [], []\nout = []\nfor ln in lines[1:1+q]:\n    p = ln.split()\n    if p[0] == 'ADD':\n        x = int(p[1])\n        heapq.heappush(lo, -x)\n        heapq.heappush(hi, -heapq.heappop(lo))\n        if len(hi) > len(lo):\n            heapq.heappush(lo, -heapq.heappop(hi))\n    else:\n        if len(lo) > len(hi):\n            out.append(str(-lo[0]))\n        else:\n            s = -lo[0] + hi[0]\n            out.append(str(s // 2) if s % 2 == 0 else f'{s / 2:.1f}')\nprint('\\n'.join(out))",
        "Time: O(log N) per ADD, O(1) MEDIAN",
        "Maintain a max-heap for the lower half and a min-heap for the upper half, keeping sizes balanced within 1.",
    ),
    _p(
        "CB-H03", "Count Inversions in Array", "high", "Arrays, Heaps & Intervals", "checklist", "Checklist · Divide & Conquer",
        "An inversion is a pair of indices (i, j) such that i < j and A[i] > A[j]. Given an array A of N integers, count the total number of inversions.",
        "First line: integer N.\nSecond line: N space-separated integers.",
        "Print a single 64-bit integer: total inversion count.",
        "1 ≤ N ≤ 10^5, -10^9 ≤ A[i] ≤ 10^9",
        [
            {"input": "5\n2 4 1 3 5\n", "expected_output": "3", "explanation": "Inversions: (2,1), (4,1), (4,3)."},
            {"input": "4\n4 3 2 1\n", "expected_output": "6", "explanation": "Reverse sorted array has N*(N-1)/2 = 6 inversions."},
        ],
        [
            {"input": "5\n1 2 3 4 5\n", "expected_output": "0"},
            {"input": "6\n5 3 2 4 1 2\n", "expected_output": "11"},
            {"input": "1\n9\n", "expected_output": "0"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\narr = data[1:1+n]\ndef merge_count(a):\n    if len(a) <= 1: return a, 0\n    m = len(a) // 2\n    l, il = merge_count(a[:m])\n    r, ir = merge_count(a[m:])\n    merged, inv, i, j = [], il + ir, 0, 0\n    while i < len(l) and j < len(r):\n        if l[i] <= r[j]: merged.append(l[i]); i += 1\n        else: merged.append(r[j]); inv += len(l) - i; j += 1\n    merged.extend(l[i:]); merged.extend(r[j:])\n    return merged, inv\nprint(merge_count(arr)[1])",
        "Time: O(N log N), Space: O(N)",
        "During merge sort, whenever `r[j] < l[i]`, add `(len(l) - i)` to the inversion count.",
    ),
    _p(
        "CB-H04", "Largest Rectangle in Histogram", "high", "Stacks & Monotonic Structures", "checklist", "Checklist · Monotonic Stack",
        "Given N bars in a histogram where each bar has width 1 and height H[i], compute the area of the largest rectangle that can fit inside the histogram.",
        "First line: integer N.\nSecond line: N space-separated non-negative integers H[0..N-1].",
        "Print the maximum rectangle area.",
        "1 ≤ N ≤ 10^5, 0 ≤ H[i] ≤ 10^4",
        [
            {"input": "6\n2 1 5 6 2 3\n", "expected_output": "10", "explanation": "Bars 5 and 6 form a 2×5 = 10 rectangle."},
            {"input": "2\n2 4\n", "expected_output": "4", "explanation": "Either 2×2 or 1×4 yields area 4."},
        ],
        [
            {"input": "5\n6 2 5 4 5\n", "expected_output": "12"},
            {"input": "1\n7\n", "expected_output": "7"},
            {"input": "4\n0 0 0 0\n", "expected_output": "0"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\nh = data[1:1+n] + [0]\nst = []\nbest = 0\nfor i, cur in enumerate(h):\n    while st and h[st[-1]] > cur:\n        height = h[st.pop()]\n        width = i if not st else i - st[-1] - 1\n        best = max(best, height * width)\n    st.append(i)\nprint(best)",
        "Time: O(N), Space: O(N)",
        "Append sentinel height `0` to flush the increasing monotonic stack at the end.",
    ),
    _p(
        "CB-H05", "Longest Valid Parentheses", "high", "Stacks & Monotonic Structures", "checklist", "Checklist · Stack / DP",
        "Given a string S consisting solely of '(' and ')', find the length of the longest contiguous valid (well-formed) parentheses substring.",
        "A single line containing string S.",
        "Print the length of the longest valid substring.",
        "0 ≤ |S| ≤ 10^5",
        [
            {"input": ")()())\n", "expected_output": "4", "explanation": "Substring '()()' has length 4."},
            {"input": "(()\n", "expected_output": "2", "explanation": "Substring '()' has length 2."},
        ],
        [
            {"input": "((()))\n", "expected_output": "6"},
            {"input": ")))(((\n", "expected_output": "0"},
            {"input": "()(()))))\n", "expected_output": "6"},
        ],
        "import sys\ns = sys.stdin.read().strip()\nst = [-1]\nbest = 0\nfor i, ch in enumerate(s):\n    if ch == '(':\n        st.append(i)\n    else:\n        st.pop()\n        if not st:\n            st.append(i)\n        else:\n            best = max(best, i - st[-1])\nprint(best)",
        "Time: O(N), Space: O(N)",
        "Seed the stack with `-1` as the base index before any valid substring starts.",
    ),
    _p(
        "CB-H06", "LRU Cache Simulator (O(1))", "high", "System / Data Structure Design", "checklist", "Checklist · Design",
        "Implement a Least Recently Used (LRU) cache of fixed capacity C processing Q operations:\n- `PUT k v`: insert/update key `k` with value `v`; if capacity exceeded, evict least recently used key.\n- `GET k`: print value of `k` (and mark most recently used), or `-1` if absent.",
        "First line: integers C and Q.\nNext Q lines: `PUT k v` or `GET k`.",
        "Print one output line per `GET` command.",
        "1 ≤ C ≤ 1000, 1 ≤ Q ≤ 10^4",
        [
            {"input": "2 9\nPUT 1 1\nPUT 2 2\nGET 1\nPUT 3 3\nGET 2\nPUT 4 4\nGET 1\nGET 3\nGET 4\n", "expected_output": "1\n-1\n-1\n3\n4", "explanation": "Evicts 2 first, then 1."},
            {"input": "1 4\nPUT 5 50\nPUT 6 60\nGET 5\nGET 6\n", "expected_output": "-1\n60", "explanation": "Capacity 1 immediately evicts key 5."},
        ],
        [
            {"input": "2 6\nPUT 1 10\nPUT 1 20\nGET 1\nPUT 2 30\nPUT 3 40\nGET 1\n", "expected_output": "20\n-1"},
            {"input": "2 4\nGET 9\nPUT 9 100\nGET 9\nGET 2\n", "expected_output": "-1\n100\n-1"},
            {"input": "3 7\nPUT 1 1\nPUT 2 2\nPUT 3 3\nGET 1\nPUT 4 4\nGET 2\nGET 1\n", "expected_output": "1\n-1\n1"},
        ],
        "from collections import OrderedDict\nimport sys\nlines = [ln.strip() for ln in sys.stdin.read().splitlines() if ln.strip()]\ncap, q = map(int, lines[0].split())\nod = OrderedDict()\nout = []\nfor ln in lines[1:1+q]:\n    p = ln.split()\n    if p[0] == 'PUT':\n        k, v = int(p[1]), int(p[2])\n        if k in od: od.move_to_end(k)\n        od[k] = v\n        if len(od) > cap: od.popitem(last=False)\n    else:\n        k = int(p[1])\n        if k in od:\n            od.move_to_end(k)\n            out.append(str(od[k]))\n        else:\n            out.append('-1')\nprint('\\n'.join(out))",
        "Time: O(1) per op, Space: O(C)",
        "Combine a Hash Map + Doubly Linked List (or `OrderedDict` in Python / `LinkedHashMap` in Java).",
    ),
    _p(
        "CB-H07", "Number of Closed Islands", "high", "Trees & Graphs", "checklist", "Checklist · BFS/DFS",
        "Given an R × C binary grid where `0` represents land and `1` represents water, count the number of closed islands — connected components (4-directionally) of `0`s that are completely surrounded by `1`s and do NOT touch the grid boundary.",
        "First line: integers R and C.\nNext R lines: C space-separated integers (0 or 1).",
        "Print the number of closed islands.",
        "1 ≤ R, C ≤ 200",
        [
            {"input": "5 5\n1 1 1 1 1\n1 0 0 1 1\n1 0 1 0 1\n1 1 1 1 1\n0 0 1 1 1\n", "expected_output": "2", "explanation": "Two interior 0-components do not touch the border."},
            {"input": "3 3\n0 0 0\n0 1 0\n0 0 0\n", "expected_output": "0", "explanation": "All land touches the outer boundary."},
        ],
        [
            {"input": "4 4\n1 1 1 1\n1 0 1 1\n1 1 0 1\n1 1 1 1\n", "expected_output": "2"},
            {"input": "3 3\n1 1 1\n1 1 1\n1 1 1\n", "expected_output": "0"},
            {"input": "5 5\n1 1 1 1 1\n1 0 1 0 1\n1 0 0 0 1\n1 1 1 1 1\n1 1 1 1 1\n", "expected_output": "1"},
        ],
        "from collections import deque\nimport sys\ndata = list(map(int, sys.stdin.read().split()))\nr, c = data[0], data[1]\ngrid = [data[2+i*c:2+(i+1)*c] for i in range(r)]\ndef bfs(sr, sc):\n    q = deque([(sr, sc)])\n    grid[sr][sc] = 1\n    closed = True\n    while q:\n        x, y = q.popleft()\n        if x == 0 or y == 0 or x == r - 1 or y == c - 1:\n            closed = False\n        for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):\n            nx, ny = x + dx, y + dy\n            if 0 <= nx < r and 0 <= ny < c and grid[nx][ny] == 0:\n                grid[nx][ny] = 1; q.append((nx, ny))\n    return closed\nans = 0\nfor i in range(r):\n    for j in range(c):\n        if grid[i][j] == 0 and bfs(i, j):\n            ans += 1\nprint(ans)",
        "Time: O(R · C), Space: O(R · C)",
        "BFS/DFS every unvisited land cell; do NOT exit early on hitting a boundary so the entire touching island gets marked visited.",
    ),
    _p(
        "CB-H08", "Wildcard Pattern Matching", "high", "Hard DP & Strings", "checklist", "Checklist · 2D DP",
        "Given a text string S and a wildcard pattern P where `?` matches any single character and `*` matches any sequence of zero or more characters, determine whether P matches the entire string S.",
        "First line: string S.\nSecond line: pattern string P.",
        "Print YES if P matches S entirely, otherwise print NO.",
        "1 ≤ |S|, |P| ≤ 500",
        [
            {"input": "adceb\n*a*b\n", "expected_output": "YES", "explanation": "'*' matches empty then 'dce'."},
            {"input": "cb\n?a\n", "expected_output": "NO", "explanation": "'?' matches 'c' but 'a' ≠ 'b'."},
        ],
        [
            {"input": "aa\n*\n", "expected_output": "YES"},
            {"input": "acdcb\na*c?b\n", "expected_output": "NO"},
            {"input": "hello\nhe?l*\n", "expected_output": "YES"},
        ],
        "import sys\nlines = sys.stdin.read().splitlines()\ns = lines[0].strip()\np = lines[1].strip()\nn, m = len(s), len(p)\ndp = [[False]*(m+1) for _ in range(n+1)]\ndp[0][0] = True\nfor j in range(1, m+1):\n    if p[j-1] == '*': dp[0][j] = dp[0][j-1]\nfor i in range(1, n+1):\n    for j in range(1, m+1):\n        if p[j-1] == '*':\n            dp[i][j] = dp[i-1][j] or dp[i][j-1]\n        elif p[j-1] == '?' or p[j-1] == s[i-1]:\n            dp[i][j] = dp[i-1][j-1]\nprint('YES' if dp[n][m] else 'NO')",
        "Time: O(N · M), Space: O(N · M) or O(M)",
        "For `*`, transition is `dp[i][j-1]` (matches empty) OR `dp[i-1][j]` (consumes one character).",
    ),
    _p(
        "CB-H09", "Stock Profit with at most K Trades", "high", "Hard DP & Strings", "checklist", "Checklist · State DP",
        "Given an integer K and N daily stock prices, compute the maximum total profit achievable using at most K non-overlapping buy-then-sell transactions.",
        "First line: integers K and N.\nSecond line: N space-separated daily prices.",
        "Print the maximum achievable profit.",
        "0 ≤ K ≤ 100, 1 ≤ N ≤ 1000, 0 ≤ P[i] ≤ 10^5",
        [
            {"input": "2 6\n3 2 6 5 0 3\n", "expected_output": "7", "explanation": "Buy 2→6 (+4) and buy 0→3 (+3) = 7."},
            {"input": "2 3\n2 4 1\n", "expected_output": "2", "explanation": "Single trade 2→4 gives max profit 2."},
        ],
        [
            {"input": "0 4\n1 5 2 8\n", "expected_output": "0"},
            {"input": "1 5\n7 6 4 3 1\n", "expected_output": "0"},
            {"input": "3 6\n1 2 4 2 5 7\n", "expected_output": "8"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nk, n = data[0], data[1]\np = data[2:2+n]\nif k == 0 or n < 2:\n    print(0)\nelif k >= n // 2:\n    print(sum(max(0, p[i]-p[i-1]) for i in range(1, n)))\nelse:\n    buy = [-10**18] * (k + 1)\n    sell = [0] * (k + 1)\n    for price in p:\n        for t in range(1, k + 1):\n            buy[t] = max(buy[t], sell[t - 1] - price)\n            sell[t] = max(sell[t], buy[t] + price)\n    print(sell[k])",
        "Time: O(N · K), Space: O(K)",
        "If `K >= N // 2`, collect every upward slope greedily; otherwise optimize `buy[t]` and `sell[t]` DP states.",
    ),
    # Online Competitive Classics (High)
    _p(
        "CB-HO1", "Trapping Rain Water", "high", "Two Pointers & Analysis", "online_classic", "Online Classic · Competitive",
        "Given N non-negative integers representing an elevation map where each bar has width 1, compute how much rainwater is trapped between bars after raining.",
        "First line: integer N.\nSecond line: N space-separated bar heights.",
        "Print total units of trapped rainwater.",
        "1 ≤ N ≤ 10^5, 0 ≤ H[i] ≤ 10^5",
        [
            {"input": "12\n0 1 0 2 1 0 1 3 2 1 2 1\n", "expected_output": "6", "explanation": "Water trapped in dips sums to 6 units."},
            {"input": "6\n4 2 0 3 2 5\n", "expected_output": "9", "explanation": "Between 4 and 5: 2+4+1+2 = 9."},
        ],
        [
            {"input": "3\n1 2 3\n", "expected_output": "0"},
            {"input": "5\n5 0 0 0 5\n", "expected_output": "15"},
            {"input": "1\n10\n", "expected_output": "0"},
        ],
        "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\nh = data[1:1+n]\nl, r = 0, n - 1\nlm = rm = ans = 0\nwhile l < r:\n    if h[l] <= h[r]:\n        if h[l] >= lm: lm = h[l]\n        else: ans += lm - h[l]\n        l += 1\n    else:\n        if h[r] >= rm: rm = h[r]\n        else: ans += rm - h[r]\n        r -= 1\nprint(ans)",
        "Time: O(N), Space: O(1) two pointers",
        "Advance whichever side has the smaller bar because its trapped water is bounded by its own running maximum.",
    ),
    _p(
        "CB-HO2", "Sliding Window Maximum", "high", "Stacks & Monotonic Structures", "online_classic", "Online Classic · Competitive",
        "Given an array A of N integers and a window size K, output the maximum element in every contiguous subarray of length K from left to right.",
        "First line: integers N and K.\nSecond line: N space-separated integers.",
        "Print `N - K + 1` space-separated maximums.",
        "1 ≤ K ≤ N ≤ 10^5, -10^9 ≤ A[i] ≤ 10^9",
        [
            {"input": "8 3\n1 3 -1 -3 5 3 6 7\n", "expected_output": "3 3 5 5 6 7", "explanation": "Sliding window of width 3 across A."},
            {"input": "3 1\n4 -2 9\n", "expected_output": "4 -2 9", "explanation": "Window size 1 returns the array itself."},
        ],
        [
            {"input": "4 4\n2 9 1 5\n", "expected_output": "9"},
            {"input": "5 2\n5 4 3 2 1\n", "expected_output": "5 4 3 2"},
            {"input": "5 3\n-1 -2 -3 -4 -5\n", "expected_output": "-1 -2 -3"},
        ],
        "from collections import deque\nimport sys\ndata = list(map(int, sys.stdin.read().split()))\nn, k = data[0], data[1]\na = data[2:2+n]\ndq = deque()\nout = []\nfor i, x in enumerate(a):\n    while dq and dq[0] <= i - k:\n        dq.popleft()\n    while dq and a[dq[-1]] <= x:\n        dq.pop()\n    dq.append(i)\n    if i >= k - 1:\n        out.append(str(a[dq[0]]))\nprint(' '.join(out))",
        "Time: O(N), Space: O(K) monotonic deque",
        "Store indices in a strictly decreasing deque; drop out-of-window indices from front.",
    ),
    _p(
        "CB-HO3", "Edit Distance (Levenshtein)", "high", "Hard DP & Strings", "online_classic", "Online Classic · Dynamic Programming",
        "Given two words A and B, compute the minimum number of single-character operations (insert, delete, or replace) required to convert A into B.",
        "First line: string A.\nSecond line: string B.",
        "Print a single integer: minimum edit distance.",
        "0 ≤ |A|, |B| ≤ 500",
        [
            {"input": "horse\nros\n", "expected_output": "3", "explanation": "horse → rorse → rose → ros."},
            {"input": "intention\nexecution\n", "expected_output": "5", "explanation": "Classic 5-edit transformation."},
        ],
        [
            {"input": "abc\nabc\n", "expected_output": "0"},
            {"input": "kitten\nsitting\n", "expected_output": "3"},
            {"input": "sunday\nsaturday\n", "expected_output": "3"},
        ],
        "import sys\nlines = sys.stdin.read().splitlines()\na = lines[0].strip()\nb = lines[1].strip()\nn, m = len(a), len(b)\ndp = list(range(m + 1))\nfor i in range(1, n + 1):\n    prev = dp[0]\n    dp[0] = i\n    for j in range(1, m + 1):\n        cur = dp[j]\n        if a[i-1] == b[j-1]:\n            dp[j] = prev\n        else:\n            dp[j] = 1 + min(prev, dp[j], dp[j-1])\n        prev = cur\nprint(dp[m])",
        "Time: O(N · M), Space: O(M)",
        "Standard Levenshtein DP transitioning over insert (`dp[j-1]`), delete (`dp[j]`), and replace (`prev`).",
    ),
]


def seed_code_battle_problems(db: Session) -> int:
    """Idempotently seeds curated competitive problems and refreshes legacy labels."""
    existing_rows = {row.code: row for row in db.query(CodeBattleProblem).all()}
    added = 0
    updated = 0
    for spec in CURATED_PROBLEMS:
        existing = existing_rows.get(spec["code"])
        if existing is not None:
            # Refresh legacy brand labels or statements cleanly on already-seeded rows
            dirty = False
            if existing.source_label and "codechef" in existing.source_label.lower():
                existing.source_label = spec.get("source_label")
                dirty = True
            if existing.title and "chef" in existing.title.lower():
                existing.title = spec["title"]
                existing.statement = spec["statement"]
                dirty = True
            if dirty:
                updated += 1
            continue
        row = CodeBattleProblem(
            code=spec["code"],
            title=spec["title"],
            difficulty=spec["difficulty"],
            topic=spec["topic"],
            source=spec["source"],
            source_label=spec.get("source_label"),
            source_url=spec.get("source_url"),
            points=spec["points"],
            time_limit_ms=spec["time_limit_ms"],
            memory_limit_mb=spec["memory_limit_mb"],
            recommended_minutes=spec["recommended_minutes"],
            statement=spec["statement"],
            input_format=spec["input_format"],
            output_format=spec["output_format"],
            constraints=spec["constraints"],
            sample_cases_json=json.dumps(spec["sample_cases"], ensure_ascii=False),
            hidden_cases_json=json.dumps(spec["hidden_cases"], ensure_ascii=False),
            starter_templates_json=json.dumps(spec["starter_templates"], ensure_ascii=False),
            reference_solution_python=spec["reference_solution_python"],
            complexity_hint=spec.get("complexity_hint"),
            editorial_hint=spec.get("editorial_hint"),
        )
        db.add(row)
        added += 1
    if added > 0 or updated > 0:
        db.commit()
        if added > 0:
            logger.info(f"Seeded {added} Code Battle problems into database.")
        if updated > 0:
            logger.info(f"Refreshed labels on {updated} existing Code Battle problems.")
    return added
