import json

from api_app.api_tools.base import ToolError, get_str_param, register_tool


# JSONPath / 斜杠路径提取测试
@register_tool('jsonpath_extract')
def run(params):
    from api_app.api_flow.request_build_helpers import get_by_path

    expr = get_str_param(params, 'expr')
    text = get_str_param(params, 'text')
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as e:
        raise ToolError(f"JSON 解析失败：第 {e.lineno} 行 第 {e.colno} 列，{e.msg}")
    try:
        value = get_by_path(parsed, expr)
    except Exception as e:
        raise ToolError(f"提取失败：{e}")
    return {
        'value': value,
        'result': json.dumps(value, ensure_ascii=False, indent=4),
    }
