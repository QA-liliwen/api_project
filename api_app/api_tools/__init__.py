# -*- coding: utf-8 -*-
"""工具集合与公共鉴权/Token 服务包。

模块清单：
- tools_views.py          : 工具集合 HTTP 视图（列表与统一执行入口）
- tools_base.py           : 工具注册表 @register_tool、参数辅助与 ToolError
- tools_auth_client.py    : 公共鉴权客户端（DIM 临时密码、OSS/App 登录、托管 switch）
- tools_token_service.py  : 公共统一 Token 服务（单账号/全端/批量 + 内存缓存）
- tools_server_env_map.py : serverId -> 站点环境段映射表
- tools_user_info.py      : 用户信息合集工具（多校区与示例角色 Token）
- tools_json_format.py    : JSON 格式化/压缩/转义/去转义
- tools_json_diff.py      : 新旧 JSON 差异比对
- tools_jsonpath_extract.py: JSONPath / 斜杠路径提取测试
- tools_regex_check.py    : 正则匹配检查工具
- tools_timestamp_convert.py: 时间戳与日期互转工具
"""
from api_app.api_tools.tools_base import SESSION_TOOL_KEYS, TOOL_REGISTRY, ToolError

# 显式导入各工具模块，触发 register_tool 装饰器完成注册
# 新增工具时在此追加一行导入
from api_app.api_tools import tools_json_format          # noqa: F401
from api_app.api_tools import tools_timestamp_convert    # noqa: F401
from api_app.api_tools import tools_user_info            # noqa: F401
from api_app.api_tools import tools_jsonpath_extract     # noqa: F401
from api_app.api_tools import tools_regex_check          # noqa: F401
from api_app.api_tools import tools_json_diff            # noqa: F401


# 按 tool_key 找到 handler 并执行，返回值即接口 data 字段内容
def dispatch_tool(tool_key, params, *, session=None):
    handler = TOOL_REGISTRY.get(tool_key)
    if not handler:
        raise ToolError(f"工具未注册: {tool_key}")
    if tool_key in SESSION_TOOL_KEYS:
        return handler(params or {}, session=session)
    return handler(params or {})
