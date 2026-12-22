import re
import time
from api_app.models import DB_request_PAR
from api_app.api_tools.backend.token_service import (
    get_token,
    get_user_tokens,
    resolve_env_context,
)


# 组装全局变量字典：DB_request_PAR + 环境只读变量(#domain#/#env#/#app_server#) + 动态变量(#timestamp#/#loop_index#)
def build_global_vars(domain_id=None, env_id=None):
    global_vars = {}
    for par_obj in DB_request_PAR.objects.all():
        global_vars[par_obj.name] = str(par_obj.code or '')

    env_ctx = resolve_env_context(domain_id=domain_id, env_id=env_id)
    global_vars['domain'] = env_ctx['domain']
    global_vars['app_server'] = env_ctx['app_server']
    global_vars['env'] = env_ctx['env']
    global_vars['env_name'] = env_ctx['env_name']
    global_vars['timestamp'] = str(int(time.time()))
    global_vars['loop_index'] = '1'
    return global_vars, env_ctx


# 替换字符串中的 #全局变量#（仅替换 global_vars 中存在的键）
def replace_global_vars(text, global_vars):
    text = str(text or '')
    if '#' not in text:
        return text
    for par in re.findall(r'#(.*?)#', text):
        if par in global_vars:
            text = text.replace('#%s#' % par, str(global_vars[par]))
    return text


def replace_user_data(user_data, global_vars=None):
    if global_vars is None:
        global_vars, _ = build_global_vars()
    new_data = dict(user_data or {})
    for key, val in new_data.items():
        if isinstance(val, str) and '#' in val:
            new_data[key] = replace_global_vars(val, global_vars)
    print('全局变量替换后的用户变量:', new_data)
    return new_data


# 扫描 all_inputs 中的 account 控件，调统一 token_service 换 Token 并写入 user_data
def inject_account_tokens(all_inputs, user_data, env_ctx, force_refresh_token=False):
    first_done = False
    for item in all_inputs or []:
        if not isinstance(item, dict) or item.get('type') != 'account':
            continue
        par_name = str(item.get('par_name') or '').strip()
        username = str(user_data.get(par_name) or '').strip()
        if not par_name or not username:
            continue

        system = str(item.get('system') or 'oss').strip().lower()
        kwargs = {
            'domain_id': env_ctx['domain_id'],
            'env_id': env_ctx['env_id'],
            'domain': env_ctx['domain'],
            'env': env_ctx['env'],
            'app_server': env_ctx['app_server'],
            'is_trustee': bool(item.get('is_trustee', False)),
            'use_cache': True,
            'force_refresh': bool(force_refresh_token),
        }
        if system in ('oss', 'app'):
            token_res = get_token(username, system=system, **kwargs)
        else:
            token_res = get_user_tokens(username, systems=('oss', 'app'), **kwargs)

        if not token_res.get('ok'):
            return f"账号 [{username}] ({system}) 获取 Token 失败：{token_res.get('error') or '未知错误'}"

        fields = {
            'token': token_res.get('token', ''),
            'serverId': token_res.get('server_id', ''),
            'oss_token': token_res.get('oss_token', ''),
            'oss_serverId': token_res.get('oss_server_id', ''),
            'app_token': token_res.get('app_token', ''),
            'app_serverId': token_res.get('app_server_id', ''),
        }
        for k, v in fields.items():
            user_data[f'{par_name}.{k}'] = v
        # 第一个账号同时提供简写 {#token#} / {#serverId#}
        if not first_done:
            for k, v in fields.items():
                user_data.setdefault(k, v)
            first_done = True
    return ''


# 简单路径取值：支持 $.data[0].id、$.data[*].id 以及老写法 ./data/0/id
def get_by_path(data, expr):
    expr = str(expr or '').strip()
    if expr.startswith('./') or expr.startswith('/'):
        parts = [p for p in expr.split('/') if p not in ('', '.')]
    else:
        clean = expr.lstrip('$').lstrip('.')
        clean = re.sub(r'\[([^\]]+)\]', r'.\1', clean)
        parts = [p.strip().strip("'\"") for p in clean.split('.') if p.strip()]

    cur = data
    for i, part in enumerate(parts):
        if part == '*' and isinstance(cur, list):
            rest = '.'.join(parts[i + 1:])
            return [get_by_path(item, rest) if rest else item for item in cur]
        if isinstance(cur, list):
            cur = cur[int(part)]
        else:
            cur = cur[part]
    return cur


# 按规则列表提取变量（extract_rules 和 final_extract_rules 共用）
# 规则格式: [{"name": "变量名", "type": "jsonpath" 或 "regex", "expr": "表达式"}]
def run_extract_rules(rules, response):
    result = {}
    if not rules:
        return result
    resp_text = str(response.text)
    resp_json = None
    for rule in rules:
        key = str(rule.get('name') or '').strip()
        rule_type = str(rule.get('type') or 'jsonpath').strip().lower()
        expr = str(rule.get('expr') or '').strip()
        if not key or not expr:
            continue
        if rule_type == 'regex':
            matches = re.findall(expr, resp_text)
            if not matches:
                raise Exception(f'正则提取 [{key}] 未匹配到内容: {expr}')
            result[key] = matches[0]
        else:
            if resp_json is None:
                resp_json = response.json()
            result[key] = get_by_path(resp_json, expr)
    return result
