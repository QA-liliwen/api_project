from api_app.api_tools.tools_token_service import (
    DIM_BASE,
    DOMAIN_PASSWORD_PROFILE,
    extract_server_id,
    get_batch_tokens,
)


# ===== 批量获取 token（自动化测试兼容入口，底层统一走 api_tools.backend.token_service） =====
# domain:   域名
# env_seg:  环境段
# app_server: app 登录域名
# usernames: 用户名列表
# trustee_usernames: 托管角色（afterschool）的账号集合，其 app token 走托管身份 token（登录沾光/switch 切换）
# trustee_notes: 可选出参 dict，回填托管账号的获取说明（提取成功/跳过原因），供执行日志统一注释
# systems: 可选按需登端，默认 ('oss', 'app')
# error_notes: 可选出参 dict，回填失败原因 {(username, system): error_msg}
# use_cache: 自动化回归默认 False（实时登录），按需可开启 10 分钟缓存
# 返回 {用户名: {'oss': token, 'app': token}}
def fetch_tokens(
    domain,
    env_seg,
    app_server,
    usernames,
    trustee_usernames=(),
    trustee_notes=None,
    systems=('oss', 'app'),
    error_notes=None,
    use_cache=False,
    force_refresh=False,
):
    res = get_batch_tokens(
        usernames=usernames,
        domain=domain,
        env=env_seg,
        app_server=app_server,
        systems=systems,
        trustee_usernames=trustee_usernames,
        include_app_roles=False,
        use_cache=use_cache,
        force_refresh=force_refresh,
    )
    tokens = {}
    for username in sorted(set(usernames or ())):
        item = res['tokens'].get(username)
        if not item:
            continue
        tokens[username] = {
            'oss': item['oss_token'],
            'app': item['app_token'],
        }
        if trustee_notes is not None and item['is_trustee'] and item['note']:
            trustee_notes[username] = item['note']
        if error_notes is not None:
            for sys_name, err in item['errors'].items():
                error_notes[(username, sys_name)] = err
    return tokens
