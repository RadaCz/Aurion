from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class JsSyntaxIssue:
    path: str
    line: int
    col: int
    message: str


def _iter_js_files(root: Path) -> list[Path]:
    dirs = [
        root / "clients" / "game_api" / "web_ui" / "ui",
        root / "clients" / "telegram_mini_app" / "static" / "ui",
    ]
    out: list[Path] = []
    for d in dirs:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*.js"), key=lambda x: str(x.as_posix())):
            if p.is_file():
                out.append(p)
    return out


def _is_regex_start(prev_sig: str | None) -> bool:
    # Heuristic: a "/" can begin a regex literal after tokens that cannot end an expression.
    # Conservative to avoid misclassifying division as regex.
    if prev_sig is None:
        return True
    return prev_sig in "([{=,:;!?&|+-*%^~<>\n"


def _scan_regex_literal(text: str, i: int, *, line: int, col: int) -> tuple[int, int, int, bool]:
    # Scan from "/" to the end of a regex literal.
    # Handles escapes (\\) and character classes [...].
    # Returns (new_i, new_line, new_col, ok)
    n = len(text)
    if i >= n or text[i] != "/":
        return i, line, col, False

    i += 1
    col += 1

    in_class = False
    escape = False
    while i < n:
        ch = text[i]

        if ch == "\n":
            # regex literal cannot contain raw newline
            return i, line, col, False

        if escape:
            escape = False
            i += 1
            col += 1
            continue

        if ch == "\\":
            escape = True
            i += 1
            col += 1
            continue

        if ch == "[" and not in_class:
            in_class = True
            i += 1
            col += 1
            continue

        if ch == "]" and in_class:
            in_class = False
            i += 1
            col += 1
            continue

        if ch == "/" and not in_class:
            # closing slash
            i += 1
            col += 1
            # optional flags
            while i < n and text[i].isalpha():
                i += 1
                col += 1
            return i, line, col, True

        i += 1
        col += 1

    return i, line, col, False


def _scan_balanced_js(text: str, *, path: str) -> list[JsSyntaxIssue]:
    """Deterministic lightweight JS syntax sanity.

    This is a fallback for environments without Node.js. It is intentionally simple,
    but must handle common modern JS patterns, notably **nested template literals**
    inside ${...} expressions.
    """

    issues: list[JsSyntaxIssue] = []

    if "\x00" in text:
        issues.append(JsSyntaxIssue(path=path, line=1, col=1, message="NUL byte found"))
        return issues

    pairs = {"(": ")", "{": "}", "[": "]"}
    stack: list[tuple[str, int, int]] = []  # (opener, line, col)

    line = 1
    col = 0

    in_line_comment = False
    in_block_comment = False

    # Normal strings only.
    in_string: str | None = None  # one of: ', "
    escape = False

    # Stack of open template literals (backticks). Each frame tracks whether we are
    # currently inside a ${...} expression and its brace depth.
    tpl_stack: list[dict[str, int | bool]] = []  # [{'in_expr': bool, 'expr_depth': int}]

    prev_sig: str | None = None  # last significant char outside strings/comments

    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        col += 1

        if ch == "\n":
            line += 1
            col = 0
            in_line_comment = False
            escape = False
            if in_string is None and not in_block_comment and (not tpl_stack or bool(tpl_stack[-1]["in_expr"])):
                prev_sig = "\n"
            i += 1
            continue

        if in_line_comment:
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and (i + 1) < n and text[i + 1] == "/":
                in_block_comment = False
                i += 2
                col += 1
                continue
            i += 1
            continue

        # Inside normal strings
        if in_string is not None:
            if escape:
                escape = False
                i += 1
                continue
            if ch == "\\":
                escape = True
                i += 1
                continue
            if ch == in_string:
                in_string = None
                i += 1
                continue
            i += 1
            continue

        # Inside template literal *text* (not in ${...} expression)
        if tpl_stack and not bool(tpl_stack[-1]["in_expr"]):
            if escape:
                escape = False
                i += 1
                continue
            if ch == "\\":
                escape = True
                i += 1
                continue

            if ch == "$" and (i + 1) < n and text[i + 1] == "{":
                tpl_stack[-1]["in_expr"] = True
                tpl_stack[-1]["expr_depth"] = 1
                stack.append(("{", line, col + 1))
                prev_sig = "{"
                i += 2
                col += 1
                continue

            if ch == "`":
                tpl_stack.pop()
                i += 1
                continue

            i += 1
            continue

        # Not in string/comment: detect comments
        if ch == "/" and (i + 1) < n:
            nxt = text[i + 1]
            if nxt == "/":
                in_line_comment = True
                i += 2
                col += 1
                continue
            if nxt == "*":
                in_block_comment = True
                i += 2
                col += 1
                continue

        # Start of string
        if ch in ("'", '"'):
            in_string = ch
            i += 1
            continue

        # Start of (possibly nested) template literal
        if ch == "`":
            tpl_stack.append({"in_expr": False, "expr_depth": 0})
            i += 1
            continue

        # Regex literal scanning (heuristic)
        if ch == "/" and (i + 1) < n:
            nxt = text[i + 1]
            if nxt not in ("/", "*") and _is_regex_start(prev_sig):
                new_i, new_line, new_col, ok = _scan_regex_literal(text, i, line=line, col=col)
                if not ok:
                    issues.append(JsSyntaxIssue(path=path, line=line, col=col, message="unterminated regex literal"))
                    return issues
                i = new_i
                line = new_line
                col = new_col
                prev_sig = "/"
                continue

        # Track openers
        if ch in pairs:
            stack.append((ch, line, col))
            prev_sig = ch
            if tpl_stack and bool(tpl_stack[-1]["in_expr"]) and ch == "{":
                tpl_stack[-1]["expr_depth"] = int(tpl_stack[-1]["expr_depth"]) + 1
            i += 1
            continue

        # Track closers
        if ch in (")", "}", "]"):
            if not stack:
                issues.append(JsSyntaxIssue(path=path, line=line, col=col, message=f"unmatched closing {ch}"))
                prev_sig = ch
                i += 1
                continue

            opener, ol, oc = stack.pop()
            if pairs[opener] != ch:
                issues.append(JsSyntaxIssue(path=path, line=line, col=col, message=f"mismatched closing {ch} for opener {opener} at {ol}:{oc}"))

            prev_sig = ch

            if tpl_stack and bool(tpl_stack[-1]["in_expr"]) and ch == "}":
                tpl_stack[-1]["expr_depth"] = int(tpl_stack[-1]["expr_depth"]) - 1
                if int(tpl_stack[-1]["expr_depth"]) == 0:
                    tpl_stack[-1]["in_expr"] = False

            i += 1
            continue

        # Track template-expression nesting (non-brace closers handled above)
        if tpl_stack and bool(tpl_stack[-1]["in_expr"]) and ch == "{":
            tpl_stack[-1]["expr_depth"] = int(tpl_stack[-1]["expr_depth"]) + 1

        # Update prev_sig (skip whitespace)
        if ch not in (" ", "\t", "\r"):
            prev_sig = ch

        i += 1

    if in_string is not None:
        issues.append(JsSyntaxIssue(path=path, line=line, col=col, message=f"unterminated string {in_string}"))

    if tpl_stack:
        issues.append(JsSyntaxIssue(path=path, line=line, col=col, message="unterminated template literal"))

    if in_block_comment:
        issues.append(JsSyntaxIssue(path=path, line=line, col=col, message="unterminated block comment"))

    for opener, ol, oc in stack:
        issues.append(JsSyntaxIssue(path=path, line=ol, col=oc, message=f"unclosed opener {opener}"))

    return issues

def check_ui_js_syntax(root: Path) -> list[JsSyntaxIssue]:
    files = _iter_js_files(root)
    issues: list[JsSyntaxIssue] = []
    for p in files:
        try:
            txt = p.read_text(encoding="utf-8")
        except OSError as e:
            issues.append(JsSyntaxIssue(path=str(p), line=1, col=1, message=f"read error: {e}"))
            continue
        issues.extend(_scan_balanced_js(txt, path=str(p)))
    return issues
