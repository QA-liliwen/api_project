import json
import re

from api_app.api_tools.tools_base import ToolError, get_str_param, register_tool


# 正则检查（re.findall）
@register_tool('regex_check')
def run(params):
    pattern = get_str_param(params, 'pattern')
    text = get_str_param(params, 'text')
    try:
        matches = re.findall(pattern, text)
    except re.error as e:
        raise ToolError(f"正则语法错误：{e}")
    return {
        'matches': matches,
        'count': len(matches),
        'result': json.dumps(matches, ensure_ascii=False, indent=4),
    }
