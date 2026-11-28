"""Worker tools for Phase 3.

Researcher: search_docs / get_policy - the same Day 12 retriever code as the Phase 1 MCP server (phase1_mcp.docs_core).
Math specialist: exact arithmetic with a safe expression evaluator (Python AST walk: numbers and + - * / % ** and
parentheses only; no names, calls or attributes, so it can never execute code).
"""

from __future__ import annotations

import ast
import json
import operator

from langchain_core.tools import tool

from phase1_mcp import docs_core

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
MAX_EXPR_CHARS = 200


class CalcError(ValueError):
    pass


def safe_eval(expression: str) -> float:
    if not isinstance(expression, str) or not expression.strip() or len(expression) > MAX_EXPR_CHARS:
        raise CalcError(f"expression must be 1-{MAX_EXPR_CHARS} characters")
    try:
        tree = ast.parse(expression.replace("^", "**"), mode="eval")
    except SyntaxError as exc:
        raise CalcError(f"not an arithmetic expression: {exc.msg}") from exc

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise CalcError("exponent too large")
            return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        raise CalcError(f"unsupported element: {type(node).__name__} (only numbers and + - * / % ** ( ) are allowed)")

    try:
        value = ev(tree)
    except ZeroDivisionError as exc:
        raise CalcError("division by zero") from exc
    return round(float(value), 10)


@tool
def calculate(expression: str) -> str:
    """Evaluate an arithmetic expression exactly, e.g. '20 - 3.5 - 6.25' or '(3.5 + 6.25) / 20 * 100'.
    Only numbers and + - * / % ** ( ) are allowed."""
    try:
        return json.dumps({"expression": expression, "result": safe_eval(expression)})
    except CalcError as exc:
        return json.dumps({"expression": expression, "error": str(exc)})


@tool
def search_docs(query: str) -> str:
    """Search the Brightlake HR/IT policy documents (Day 12 semantic retriever). Returns the top 4 chunks with
    policy id, section, similarity and text; relevant=false chunks do not answer the question."""
    try:
        out = docs_core.search_docs(query, 4)
    except docs_core.DocsInputError as exc:
        return json.dumps({"error": str(exc)})
    for r in out["results"]:
        r["text"] = r["text"][:900]
    return json.dumps(out)


@tool
def get_policy(policy_id: str) -> str:
    """Return the full text of one policy document by id (HR-001 ... HR-004, IT-001, IT-002)."""
    try:
        return json.dumps(docs_core.get_policy(policy_id))
    except docs_core.DocsInputError as exc:
        return json.dumps({"error": str(exc)})


RESEARCH_TOOLS = [search_docs, get_policy]
MATH_TOOLS = [calculate]
