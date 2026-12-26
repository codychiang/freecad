"""安全的算式求值：只允許數字、變數、四則運算與數學函式。"""
import ast
import functools
import math
import operator

FUNCS = {
    "sin": lambda a: math.sin(math.radians(a)),
    "cos": lambda a: math.cos(math.radians(a)),
    "tan": lambda a: math.tan(math.radians(a)),
    "asin": lambda a: math.degrees(math.asin(a)),
    "acos": lambda a: math.degrees(math.acos(a)),
    "atan": lambda a: math.degrees(math.atan(a)),
    "atan2": lambda a, b: math.degrees(math.atan2(a, b)),
    "sqrt": math.sqrt, "abs": abs, "min": min, "max": max,
    "round": round, "floor": math.floor, "ceil": math.ceil,
}
CONSTS = {"pi": math.pi}
OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
}


class ExprError(ValueError):
    pass


@functools.lru_cache(4096)
def _parse(text):
    try:
        return ast.parse(text.strip().replace("^", "**"), mode="eval").body
    except (SyntaxError, ValueError):
        raise ExprError(f"算式格式錯誤：{text}")


def _eval(node, env):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        if node.id in CONSTS:
            return CONSTS[node.id]
        raise ExprError(f"找不到變數「{node.id}」")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _eval(node.operand, env)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp):
        a, b = _eval(node.left, env), _eval(node.right, env)
        if isinstance(node.op, ast.Pow):
            if abs(a) > 1e6 or abs(b) > 64:
                raise ExprError("次方數值過大")
            return a ** b
        if type(node.op) in OPS:
            return OPS[type(node.op)](a, b)
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in FUNCS and not node.keywords):
        return FUNCS[node.func.id](*[_eval(a, env) for a in node.args])
    raise ExprError("算式含有不支援的語法")


def evaluate(value, env):
    """數字直接回傳；字串視為算式。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        result = value
    else:
        text = str(value).strip()
        if not text:
            raise ExprError("數值不可空白")
        try:
            result = _eval(_parse(text), env)
        except ZeroDivisionError:
            raise ExprError(f"除以零：{text}")
        except (TypeError, OverflowError, RecursionError):
            raise ExprError(f"無法計算：{text}")
        except ValueError as e:
            raise e if isinstance(e, ExprError) else ExprError(f"無法計算：{text}")
    if isinstance(result, complex) or not math.isfinite(result):
        raise ExprError(f"計算結果無效：{value}")
    return result


def resolve_params(params):
    """計算文件變數；變數可互相引用，順序不拘。回傳 (值, 錯誤)。"""
    exprs = {p["name"]: p.get("expr", 0) for p in params if p.get("name")}
    values, errors = {}, {}

    def visit(name, stack):
        if name in values or name in errors:
            return
        if name in stack:
            raise ExprError("變數循環引用：" + " → ".join([*stack, name]))
        try:
            text = exprs[name]
            if isinstance(text, str) and text.strip():
                for n in ast.walk(_parse(text)):
                    if isinstance(n, ast.Name) and n.id in exprs:
                        visit(n.id, [*stack, name])
            values[name] = evaluate(text, values)
        except ExprError as e:
            errors[name] = str(e)

    for n in exprs:
        visit(n, [])
    return values, errors
