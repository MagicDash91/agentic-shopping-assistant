"""Calculator tool (PRD 8.6): price, tax, and discount arithmetic. Evaluates
via a restricted AST walker rather than `eval()` -- only numeric literals and
+ - * / % ** and parentheses are permitted, so there's no code-execution
surface even though the expression string originates from an LLM.
"""
import ast
import operator

from langchain_core.tools import tool

_ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_ALLOWED_UNARYOPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


class UnsafeExpression(Exception):
    pass


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
        return _ALLOWED_BINOPS[type(node.op)](_eval_node(node.left), _eval_node(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARYOPS:
        return _ALLOWED_UNARYOPS[type(node.op)](_eval_node(node.operand))
    raise UnsafeExpression(f"Disallowed expression element: {ast.dump(node)}")


def safe_eval(expression: str) -> float:
    tree = ast.parse(expression, mode="eval")
    return _eval_node(tree.body)


@tool("calculator")
def calculator(expression: str) -> str:
    """Evaluate a numeric expression, e.g. price*1.08 for tax or
    price*(1-0.15) for a 15% discount. Only +, -, *, /, %, ** and
    parentheses are supported -- no variables or function calls."""
    try:
        result = safe_eval(expression)
    except (UnsafeExpression, SyntaxError, ZeroDivisionError, TypeError) as exc:
        return f"Could not evaluate '{expression}': {exc}"
    return str(result)
