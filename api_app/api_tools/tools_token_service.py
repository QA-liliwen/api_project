import threading
import time

from api_app.api_tools.tools_base import ToolError
from api_app.api_tools.tools_auth_client import (
    DIM_LOGIN_BASE,
    FIXED_PASSWORDS,
    app_login,
    ensure_temp_password,
    fetch_app_three_roles,
    find_trustee_courses,
    get_dim_token,
    is_trustee_token,
    oss_dologin,
    password_login,
    read_cached_platform_token,
    save_platform_token,
    switch_to_campus,
)

# dim accessToken 统一从测试环境获取
DIM_BASE = DIM_LOGIN_BASE

DOMAIN_PASSWORD_PROFILE = {
    'devapi1.lingshi.com': 'test',
    'preapi1.lingshi.com': 'pre',
    'api1.lingshi.com': 'prod',
}

VALID_SYSTEMS = ('oss', 'app')
TOKEN_CACHE_TTL = 10 * 60  # 10 分钟按端粒度内存缓存
_TOKEN_CACHE = {}
_CACHE_LOCK = threading.Lock()


def extract_server_id(token):
    """从 token 末段提取动态 serverId（与 api_executor 逻辑一致）"""
    if not token or not isinstance(token, str):
        return ''
    return token.split(':')[-1].rstrip('v')


def extract_user_id(token):
    """从 token 首段提取 userId（如 728355:xxx:1201v -> 728355）"""
    if not token or not isinstance(token, str) or ':' not in token:
        return ''
    return token.split(':', 1)[0]


def clear_token_cache():
    """清空进程内 Token 内存缓存"""
    with _CACHE_LOCK:
        _TOKEN_CACHE.clear()


def _cache_key(domain, env_seg, username, is_trustee, system, include_app_roles=False):
    roles_flag = bool(include_app_roles) if system == 'app' else False
    return (domain, env_seg, username, bool(is_trustee), system, roles_flag)


def _cache_get(key):
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _TOKEN_CACHE.get(key)
        if not entry:
            return None
        if now >= entry['expires_at']:
            _TOKEN_CACHE.pop(key, None)
            return None
        return entry


def _cache_set(key, token, *, user_id='', note='', app_roles=None):
    if not token:
        return
    now = time.monotonic()
    with _CACHE_LOCK:
        if len(_TOKEN_CACHE) > 200:
            expired = [k for k, v in _TOKEN_CACHE.items() if now >= v['expires_at']]
            for k in expired:
                _TOKEN_CACHE.pop(k, None)
        _TOKEN_CACHE[key] = {
            'token': token,
            'user_id': str(user_id or extract_user_id(token)),
            'server_id': extract_server_id(token),
            'note': note or '',
            'app_roles': dict(app_roles) if isinstance(app_roles, dict) else {},
            'expires_at': now + TOKEN_CACHE_TTL,
        }


def _normalize_systems(systems):
    if isinstance(systems, str):
        s = systems.strip().lower()
        if s in ('both', 'all'):
            return ('oss', 'app')
        if s in VALID_SYSTEMS:
            return (s,)
        raise ValueError(f"不支持的端类型: {systems}（仅支持 oss / app / both）")
    if not systems:
        return ('oss', 'app')
    normalized = []
    for item in systems:
        s = str(item or '').strip().lower()
        if s in ('both', 'all'):
            for x in VALID_SYSTEMS:
                if x not in normalized:
                    normalized.append(x)
        elif s in VALID_SYSTEMS:
            if s not in normalized:
                normalized.append(s)
        else:
            raise ValueError(f"不支持的端类型: {item}（仅支持 oss / app / both）")
    if not normalized:
        raise ValueError("至少需要指定一个有效的端类型（oss / app）")
    return tuple(normalized)


def resolve_env_context(domain_id=None, env_id=None, domain=None, env=None, app_server=None):
    """解析域名与环境上下文，支持传数据库 ID 或直接传域名/环境字符串；缺省时自动取默认项"""
    domain_str = (domain or '').strip()
    env_str = (env or '').strip()
    app_server_str = (app_server or '').strip()
    resolved_domain_id = None
    resolved_domain_name = ''
    resolved_env_id = None
    resolved_env_name = ''

    need_db_domain = not domain_str or not app_server_str
    need_db_env = not env_str

    if need_db_domain or need_db_env or domain_id is not None or env_id is not None:
        from api_app.models import DB_Domain, DB_Env

        if domain_id is not None and str(domain_id).strip() != '':
            domain_obj = DB_Domain.objects.filter(id=domain_id, is_del=False).first()
            if not domain_obj:
                raise ValueError(f"域名不存在或已删除（domain_id={domain_id}）")
            domain_str = domain_str or (domain_obj.domain or '')
            app_server_str = app_server_str or (domain_obj.app_server or '')
            resolved_domain_id = domain_obj.id
            resolved_domain_name = domain_obj.name or domain_str
        elif domain_str:
            domain_obj = DB_Domain.objects.filter(domain=domain_str, is_del=False).first()
            if domain_obj:
                app_server_str = app_server_str or (domain_obj.app_server or '')
                resolved_domain_id = domain_obj.id
                resolved_domain_name = domain_obj.name or domain_str
        else:
            domain_obj = (
                DB_Domain.objects.filter(is_del=False, is_default=True).first()
                or DB_Domain.objects.filter(is_del=False).order_by('id').first()
            )
            if not domain_obj:
                raise ValueError("未配置可用域名（DB_Domain 为空）")
            domain_str = domain_obj.domain or ''
            app_server_str = app_server_str or (domain_obj.app_server or '')
            resolved_domain_id = domain_obj.id
            resolved_domain_name = domain_obj.name or domain_str

        if env_id is not None and str(env_id).strip() != '':
            env_obj = DB_Env.objects.filter(id=env_id, is_del=False).first()
            if not env_obj:
                raise ValueError(f"环境不存在或已删除（env_id={env_id}）")
            env_str = env_str or (env_obj.env or '')
            resolved_env_id = env_obj.id
            resolved_env_name = env_obj.name or env_str
        elif env_str:
            env_obj = DB_Env.objects.filter(env=env_str, is_del=False).first()
            if env_obj:
                resolved_env_id = env_obj.id
                resolved_env_name = env_obj.name or env_str
        else:
            env_obj = (
                DB_Env.objects.filter(is_del=False, is_default=True).first()
                or DB_Env.objects.filter(is_del=False).order_by('id').first()
            )
            if not env_obj:
                raise ValueError("未配置可用环境（DB_Env 为空）")
            env_str = env_obj.env or ''
            resolved_env_id = env_obj.id
            resolved_env_name = env_obj.name or env_str

    if not domain_str:
        raise ValueError("缺少有效域名")
    if not env_str:
        raise ValueError("缺少有效环境段")

    return {
        'domain_id': resolved_domain_id,
        'domain_name': resolved_domain_name or domain_str,
        'domain': domain_str,
        'app_server': app_server_str,
        'env_id': resolved_env_id,
        'env_name': resolved_env_name or env_str,
        'env': env_str,
    }


def _fetch_batch_core(
    domain,
    env_seg,
    app_server,
    usernames,
    *,
    systems=('oss', 'app'),
    trustee_usernames=(),
    include_app_roles=True,
    use_cache=True,
    force_refresh=False,
):
    """核心批量取 Token 引擎：按需登端、共享同批次 dim_token、支持按端 10 分钟缓存与 App 三角色提取"""
    target_systems = _normalize_systems(systems)
    trustee_set = {str(u).strip() for u in (trustee_usernames or ()) if str(u).strip()}

    unique_users = []
    seen = set()
    for u in usernames or ():
        name = str(u or '').strip()
        if name and name not in seen:
            seen.add(name)
            unique_users.append(name)

    results = {}
    pending = {}  # username -> list of systems to fetch

    for username in unique_users:
        is_trustee = username in trustee_set
        item = {
            'username': username,
            'is_trustee': is_trustee,
            'oss_token': '',
            'oss_user_id': '',
            'oss_server_id': '',
            'app_token': '',
            'app_user_id': '',
            'app_server_id': '',
            'app_roles': {},
            'oss_from_cache': False,
            'app_from_cache': False,
            'errors': {},
            'note': '',
        }
        to_fetch = []
        for sys_name in target_systems:
            if use_cache and not force_refresh:
                cached = _cache_get(
                    _cache_key(domain, env_seg, username, is_trustee, sys_name, include_app_roles)
                )
                if cached:
                    item[f'{sys_name}_token'] = cached['token']
                    item[f'{sys_name}_user_id'] = cached['user_id']
                    item[f'{sys_name}_server_id'] = cached['server_id']
                    item[f'{sys_name}_from_cache'] = True
                    if sys_name == 'app':
                        if cached['note']:
                            item['note'] = cached['note']
                        if cached.get('app_roles'):
                            item['app_roles'] = dict(cached['app_roles'])
                    continue
            to_fetch.append(sys_name)
        results[username] = item
        if to_fetch:
            pending[username] = to_fetch

    if not pending:
        return results

    oss_base = f'https://{domain}/school/{env_seg}'
    dim_base = f'https://{domain}/dim/{env_seg}'
    pw_profile = DOMAIN_PASSWORD_PROFILE.get(domain, '')
    fixed_pw_map = FIXED_PASSWORDS.get(pw_profile, {})
    dim_state = {'token': None}
    temp_pw_map = {}

    def ensure_temp_pw(username, force=False):
        if force or username not in temp_pw_map:
            def dim_token():
                if dim_state['token'] is None:
                    dim_state['token'] = get_dim_token(DIM_BASE)
                return dim_state['token']

            password, error, note, from_cache = ensure_temp_password(
                username, pw_profile, dim_base, dim_token, force=force
            )
            if note:
                print(f"[token_service] 环境[{env_seg}] 账号 {username} 临时密码：{note}")
            temp_pw_map[username] = {'password': password, 'error': error, 'from_cache': from_cache}
        return temp_pw_map[username]

    def login_data(username, system, login_fn=None):
        login_fn = login_fn or {'oss': oss_dologin, 'app': app_login}[system]
        login_base = oss_base if system == 'oss' else app_server
        if not login_base:
            raise ToolError(f"缺少 {system} 登录地址（app_server 未配置）")
        # 第一步：固定密码
        fixed_pw = fixed_pw_map.get(username)
        if fixed_pw:
            try:
                return login_fn(username, fixed_pw, login_base)
            except ToolError:
                pass
        # 第二步：临时密码
        temp = ensure_temp_pw(username)
        if temp['error'] or not temp['password']:
            raise ToolError(f"临时密码不可用（{temp['error']}）")
        try:
            return login_fn(username, temp['password'], login_base)
        except ToolError:
            if not temp['from_cache']:
                raise
        temp = ensure_temp_pw(username, force=True)
        if temp['error'] or not temp['password']:
            raise ToolError(f"临时密码不可用（{temp['error']}）")
        return login_fn(username, temp['password'], login_base)

    auth_host = 'center.51tyty.com' if pw_profile == 'prod' else app_server

    def login_one(username, system):
        if system == 'app' and include_app_roles:
            # 需要拉取 App 三角色（校长/老师/学生）时，优先用 password_login 拿到完整身份
            try:
                pdata = login_data(username, 'app', login_fn=password_login)
                tok = pdata.get('token') or ''
                uid = str((pdata.get('user') or {}).get('userId') or extract_user_id(tok))
                roles = fetch_app_three_roles(pdata, auth_host, username)
                return tok, uid, roles, ''
            except ToolError as e:
                try:
                    data = login_data(username, 'app', login_fn=app_login)
                    tok = data.get('token') or ''
                    uid = str(data.get('userId') or extract_user_id(tok))
                    print(
                        f"[token_service] 环境[{env_seg}] 账号 {username} 的 app token 回落 "
                        f"V2/Login 获取成功（password_login 失败：{e}）"
                    )
                    return tok, uid, {}, ''
                except ToolError as fallback_err:
                    e = fallback_err
                print(f"[token_service] 环境[{env_seg}] 账号 {username} 的 app token 获取失败：{e}")
                return '', '', {}, str(e)

        try:
            data = login_data(username, system)
            tok = data.get('token') or ''
            uid = str(data.get('userId') or (data.get('user') or {}).get('userId') or extract_user_id(tok))
            return tok, uid, {}, ''
        except ToolError as e:
            if system == 'app':
                try:
                    pdata = login_data(username, system, login_fn=password_login)
                    tok = pdata.get('token') or ''
                    uid = str((pdata.get('user') or {}).get('userId') or extract_user_id(tok))
                    print(
                        f"[token_service] 环境[{env_seg}] 账号 {username} 的 app token 回落 "
                        f"password_login 获取成功（V2/Login 失败：{e}）"
                    )
                    return tok, uid, {}, ''
                except ToolError as fallback_err:
                    e = fallback_err
            print(f"[token_service] 环境[{env_seg}] 账号 {username} 的 {system} token 获取失败：{e}")
            return '', '', {}, str(e)

    def login_trustee(username):
        try:
            data = login_data(username, 'app')
        except ToolError as e:
            return '', '', {}, f"跳过（获取失败：{e}）", str(e)

        trustees = find_trustee_courses(data.get('courses'), pw_profile)
        if not trustees:
            msg = '账号无托管身份'
            return '', '', {}, f'跳过（获取失败：{msg}）', msg

        inst = trustees[0]
        tgt_uid = str(inst.get('userId') or '')
        tgt_iid = str(inst.get('instId') or '')
        inst_name = str(inst.get('instName') or '')
        inst_label = f"（{inst_name}）" if inst_name else ''
        token = data.get('token') or ''
        if is_trustee_token(token, inst):
            save_platform_token(tgt_iid, tgt_uid, token)
            roles = {}
            if include_app_roles:
                try:
                    pdata = login_data(username, 'app', login_fn=password_login)
                    if is_trustee_token(pdata.get('token') or '', inst):
                        roles = fetch_app_three_roles(pdata, auth_host, username)
                        token = pdata.get('token') or token
                except ToolError:
                    pass
            return token, extract_user_id(token) or tgt_uid, roles, f"提取成功{inst_label}", ''

        why = None
        pw = fixed_pw_map.get(username)
        if not pw:
            temp = ensure_temp_pw(username)
            pw = temp.get('password') if not temp.get('error') else None
            if not pw:
                why = f"无可用密码（{temp.get('error')}）"
        if pw:
            try:
                pdata = password_login(username, pw, app_server)
                switched, why = switch_to_campus(pdata, app_server, username, tgt_iid, tgt_uid)
                if switched and switched.get('token'):
                    new_t = switched['token']
                    save_platform_token(tgt_iid, tgt_uid, new_t)
                    roles = fetch_app_three_roles(switched, auth_host, username) if include_app_roles else {}
                    uid = str((switched.get('user') or {}).get('userId') or extract_user_id(new_t) or tgt_uid)
                    return new_t, uid, roles, f'提取成功{inst_label}', ''
            except ToolError as e:
                why = f'密码登录失败：{e}'

        tok, ts = read_cached_platform_token(tgt_iid, tgt_uid)
        if tok:
            return tok, extract_user_id(tok) or tgt_uid, {}, f'备用（平台缓存，获取时间 {ts}；自动切换失败：{why}）', ''
        err_msg = f'自动切换失败（{why}）且无备用 token，请在 App 切到托管校区后重跑'
        return '', '', {}, f'跳过（获取失败：{err_msg}）', err_msg

    for username, sys_list in pending.items():
        item = results[username]
        is_trustee = item['is_trustee']
        for sys_name in sys_list:
            if sys_name == 'app' and is_trustee:
                tok, uid, roles, note, err = login_trustee(username)
                item['app_token'] = tok
                item['app_user_id'] = uid or extract_user_id(tok)
                item['app_server_id'] = extract_server_id(tok)
                item['app_roles'] = roles
                item['note'] = note
                if err:
                    item['errors']['app'] = err
                if use_cache and tok:
                    _cache_set(
                        _cache_key(domain, env_seg, username, True, 'app', include_app_roles),
                        tok, user_id=item['app_user_id'], note=note, app_roles=roles,
                    )
            else:
                tok, uid, roles, err = login_one(username, sys_name)
                item[f'{sys_name}_token'] = tok
                item[f'{sys_name}_user_id'] = uid or extract_user_id(tok)
                item[f'{sys_name}_server_id'] = extract_server_id(tok)
                if sys_name == 'app':
                    item['app_roles'] = roles
                if err:
                    item['errors'][sys_name] = err
                if use_cache and tok:
                    _cache_set(
                        _cache_key(domain, env_seg, username, is_trustee, sys_name, include_app_roles),
                        tok, user_id=item[f'{sys_name}_user_id'], app_roles=roles if sys_name == 'app' else None,
                    )

    return results


# ==================== 入口 1：单账号 × 指定单端（oss / app） ====================
def get_token(
    username,
    system='oss',
    *,
    domain_id=None,
    env_id=None,
    domain=None,
    env=None,
    app_server=None,
    is_trustee=False,
    include_app_roles=True,
    use_cache=True,
    force_refresh=False,
):
    """获取单个账号指定单端（oss 或 app）的 Token"""
    username = str(username or '').strip()
    sys_name = str(system or 'oss').strip().lower()
    if sys_name not in VALID_SYSTEMS:
        raise ValueError(f"单端接口仅支持 system='oss' 或 'app'，收到：{system}")
    if not username:
        raise ValueError("用户名不能为空")

    ctx = resolve_env_context(
        domain_id=domain_id, env_id=env_id,
        domain=domain, env=env, app_server=app_server,
    )
    batch = _fetch_batch_core(
        ctx['domain'], ctx['env'], ctx['app_server'], [username],
        systems=(sys_name,),
        trustee_usernames=(username,) if is_trustee else (),
        include_app_roles=include_app_roles,
        use_cache=use_cache,
        force_refresh=force_refresh,
    )
    item = batch[username]
    token = item[f'{sys_name}_token']
    user_id = item[f'{sys_name}_user_id']
    server_id = item[f'{sys_name}_server_id']
    err = item['errors'].get(sys_name, '')

    return {
        'ok': bool(token),
        'username': username,
        'system': sys_name,
        'is_trustee': bool(is_trustee),
        'domain': ctx['domain'],
        'env': ctx['env'],
        'token': token,
        'user_id': user_id,
        'server_id': server_id,
        'oss_token': item['oss_token'],
        'oss_user_id': item['oss_user_id'],
        'oss_server_id': item['oss_server_id'],
        'app_token': item['app_token'],
        'app_user_id': item['app_user_id'],
        'app_server_id': item['app_server_id'],
        'app_roles': item['app_roles'],
        'from_cache': item[f'{sys_name}_from_cache'],
        'note': item['note'],
        'error': err,
    }


# ==================== 入口 2：单账号 × 全端（oss + app，或自定义端组合） ====================
def get_user_tokens(
    username,
    *,
    domain_id=None,
    env_id=None,
    domain=None,
    env=None,
    app_server=None,
    systems=('oss', 'app'),
    is_trustee=False,
    include_app_roles=True,
    use_cache=True,
    force_refresh=False,
):
    """获取单个账号的全端（默认 oss + app）或指定端组合的 Token（含 user_id 与 App 三角色）"""
    username = str(username or '').strip()
    if not username:
        raise ValueError("用户名不能为空")
    target_systems = _normalize_systems(systems)

    ctx = resolve_env_context(
        domain_id=domain_id, env_id=env_id,
        domain=domain, env=env, app_server=app_server,
    )
    batch = _fetch_batch_core(
        ctx['domain'], ctx['env'], ctx['app_server'], [username],
        systems=target_systems,
        trustee_usernames=(username,) if is_trustee else (),
        include_app_roles=include_app_roles,
        use_cache=use_cache,
        force_refresh=force_refresh,
    )
    item = batch[username]
    if target_systems == ('oss',):
        primary_token = item['oss_token']
        primary_uid = item['oss_user_id']
        primary_sid = item['oss_server_id']
        from_cache = item['oss_from_cache']
    elif target_systems == ('app',):
        primary_token = item['app_token']
        primary_uid = item['app_user_id']
        primary_sid = item['app_server_id']
        from_cache = item['app_from_cache']
    else:
        primary_token = item['oss_token'] or item['app_token']
        primary_uid = item['oss_user_id'] or item['app_user_id']
        primary_sid = item['oss_server_id'] or item['app_server_id']
        from_cache = item['oss_from_cache'] and item['app_from_cache']

    all_ok = all(bool(item[f'{s}_token']) for s in target_systems)
    error_summary = '；'.join(f"{k}: {v}" for k, v in item['errors'].items())

    return {
        'ok': all_ok,
        'username': username,
        'systems': list(target_systems),
        'is_trustee': bool(is_trustee),
        'domain': ctx['domain'],
        'env': ctx['env'],
        'token': primary_token,
        'user_id': primary_uid,
        'server_id': primary_sid,
        'oss_token': item['oss_token'],
        'oss_user_id': item['oss_user_id'],
        'oss_server_id': item['oss_server_id'],
        'app_token': item['app_token'],
        'app_user_id': item['app_user_id'],
        'app_server_id': item['app_server_id'],
        'app_roles': item['app_roles'],
        'from_cache': from_cache,
        'note': item['note'],
        'errors': item['errors'],
        'error': error_summary,
    }


# ==================== 入口 3：多账号 × 批量获取 ====================
def get_batch_tokens(
    usernames=None,
    *,
    domain_id=None,
    env_id=None,
    domain=None,
    env=None,
    app_server=None,
    systems=('oss', 'app'),
    trustee_usernames=(),
    use_env_roles=False,
    include_app_roles=True,
    use_cache=True,
    force_refresh=False,
):
    """批量获取多个账号的指定端或全端 Token；支持 use_env_roles=True 直接按环境角色映射表拉取"""
    target_systems = _normalize_systems(systems)
    ctx = resolve_env_context(
        domain_id=domain_id, env_id=env_id,
        domain=domain, env=env, app_server=app_server,
    )

    user_list = [str(u).strip() for u in (usernames or ()) if str(u).strip()]
    trustee_set = {str(u).strip() for u in (trustee_usernames or ()) if str(u).strip()}
    role_map = {}

    if use_env_roles:
        from api_app.models import DB_TestAccount
        if not ctx['env_id']:
            raise ValueError("启用 use_env_roles 时需要可解析的环境配置")
        for acc in DB_TestAccount.objects.filter(env_id=ctx['env_id'], is_del=False):
            if acc.username:
                role_map[acc.role] = acc.username
                user_list.append(acc.username)
                if acc.role == 'afterschool':
                    trustee_set.add(acc.username)

    if not user_list:
        return {
            'ok': True,
            'domain': ctx['domain'],
            'env': ctx['env'],
            'systems': list(target_systems),
            'tokens': {},
            'role_map': role_map,
            'error': '',
        }

    batch = _fetch_batch_core(
        ctx['domain'], ctx['env'], ctx['app_server'], user_list,
        systems=target_systems,
        trustee_usernames=trustee_set,
        include_app_roles=include_app_roles,
        use_cache=use_cache,
        force_refresh=force_refresh,
    )

    failed_parts = []
    for u, item in batch.items():
        for sys_name, err in item['errors'].items():
            failed_parts.append(f"{u}[{sys_name}]: {err}")

    return {
        'ok': len(failed_parts) == 0,
        'domain': ctx['domain'],
        'env': ctx['env'],
        'systems': list(target_systems),
        'tokens': batch,
        'role_map': role_map,
        'error': '；'.join(failed_parts),
    }
