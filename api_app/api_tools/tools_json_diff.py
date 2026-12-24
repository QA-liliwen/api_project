import json

import json_tools

from api_app.api_tools.tools_base import ToolError, get_str_param, register_tool


# 新旧 JSON 差异比对
@register_tool('json_diff')
def run(params):
    old_text = get_str_param(params, 'old_json')
    new_text = get_str_param(params, 'new_json')
    try:
        old_obj = json.loads(old_text)
    except json.JSONDecodeError as e:
        raise ToolError(f"旧 JSON 解析失败：第 {e.lineno} 行 第 {e.colno} 列，{e.msg}")
    try:
        new_obj = json.loads(new_text)
    except json.JSONDecodeError as e:
        raise ToolError(f"新 JSON 解析失败：第 {e.lineno} 行 第 {e.colno} 列，{e.msg}")
    diff_res = json_tools.diff(old_obj, new_obj)
    return {
        'diff': diff_res,
        'count': len(diff_res),
        'result': json.dumps(diff_res, ensure_ascii=False, indent=4),
    }
