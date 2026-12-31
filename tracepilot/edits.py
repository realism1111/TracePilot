"""A small expression language for single-return Java methods in the order lab."""

import difflib
import re
from dataclasses import dataclass

from .repair import RELATIVE, SOURCE

# Only side-effect-free atoms. Never interpolate a raw model string into a source file.
ATOM = re.compile(
    r"(?:note\.(?:strip|trim|isEmpty)\(\)|(?:note|cents|quantity|null|true|false)\b"
    r'|\((?:long|int)\)|""|[0-9]{1,12}[lL]?|==|!=|<=|>=|&&|\|\||[-+*/%?:<>()!])'
)
METHOD = re.compile(
    r"public (?:String|int|long) (?P<name>\w+)\([^)]*\) \{\n"
    r"        return (?P<expr>[^;\n]+);"
)


@dataclass(frozen=True)
class Edit:
    method: str
    line: int
    expression: str
    source: str
    patch: str


def normalize(text):
    text = text.strip()
    if text.startswith("return "):
        text = text[7:]
    text = text.removesuffix(";").strip()
    if not text or len(text) > 240 or not text.isascii() or any(c in text for c in "\n\r\t"):
        raise ValueError("expression_denied")
    tokens = []
    while text:
        match = ATOM.match(text)
        if not match or len(tokens) >= 48:
            raise ValueError("expression_denied")
        tokens.append(match.group())
        text = text[match.end() :].lstrip(" ")
    # Keep tokens separated. In particular, adjacent operators cannot form comments or mutations.
    return " ".join(tokens)


def build(method, expression):
    source = SOURCE.read_text(encoding="utf8")
    match = next((m for m in METHOD.finditer(source) if m["name"] == method), None)
    if not match:
        raise ValueError("unknown_method")
    replacement = normalize(expression)
    if normalize(match["expr"]) == replacement:
        raise ValueError("no_change")
    start, end = match.span("expr")
    updated = source[:start] + replacement + source[end:]
    patch = "".join(
        difflib.unified_diff(
            source.splitlines(True), updated.splitlines(True), "a/" + RELATIVE, "b/" + RELATIVE
        )
    )
    return Edit(method, source.count("\n", 0, start) + 1, replacement, updated, patch)
