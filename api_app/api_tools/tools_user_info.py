from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import re
import threading
import time
from uuid import uuid4

import requests

from api_app.api_tools.tools_auth_client import (
    _APP_COMMON_HEADERS,
    DIM_LOGIN_BASE,
    ENV_CONFIG,
    FIXED_PASSWORDS,
    TEMP_PW_FRESH_SECONDS,
    _app_identity,
    _direct_request,
    _session_headers,
    encode_login_param,
    ensure_temp_password,
    get_dim_token,
    temp_pw_age,
)
from api_app.api_tools.tools_base import ToolError, get_choice_param, get_str_param, register_tool
from api_app.api_tools.tools_server_env_map import server_env

CAMPUS_SESSION_KEY = 'user_info_campus'
CAMPUS_SESSION_TTL = 15 * 60
PRINCIPAL_ROLE = 'groupAdmin'
EXAMPLE_ROLES = {'老师': 'groupTeacher', '学生': 'groupMember'}
OSS_CENTER_HOSTS = {'test': 'esastage2.51tyty.com', 'prod': 'center.51tyty.com'}
OSS_ORIGINS = {'test': 'https://stage2ossm.51tyty.com', 'prod': 'https://school.lingshi.com'}

# 仅在单次 run() 生命周期内按线程复用 Keep-Alive Session，减少重复 TCP/TLS 握手
_THREAD_LOCAL = threading.local()


@contextmanager
def _pooled_http():
    created = []
    lock = threading.Lock()
    prev_pool = getattr(_THREAD_LOCAL, 'pool', None)
    _THREAD_LOCAL.pool = (created, lock)
    try:
        yield
    finally:
        _THREAD_LOCAL.pool = prev_pool
        for sess in created:
            try:
                sess.close()
            except Exception:
                pass


def _http_request(method, url, **kwargs):
    pool = getattr(_THREAD_LOCAL, 'pool', None)
    if pool is None:
        return _direct_request(method, url, **kwargs)
    created, lock = pool
    sess = getattr(_THREAD_LOCAL, 'http_session', None)
    if sess is None or sess not in created:
        sess = requests.Session()
        sess.trust_env = False
        with lock:
            created.append(sess)
        _THREAD_LOCAL.http_session = sess
    return sess.request(method, url, **kwargs)


def _run_with_pool(pool, fn, *args, **kwargs):
    _THREAD_LOCAL.pool = pool
    try:
        return fn(*args, **kwargs)
    finally:
        _THREAD_LOCAL.pool = None


def _valid_id(value):
    return bool(re.fullmatch(r'[1-9][0-9]*', str(value or '')))


def _app_auth_host(env):
    return 'center.51tyty.com' if env == 'prod' else ENV_CONFIG[env]['app_server']


def _tool_auth(state, system, method, path, *, current=None, target_id=None, payload=None, stage=''):
    env = state['env']
    config = ENV_CONFIG[env]
    if system == 'oss':
        host = OSS_CENTER_HOSTS.get(env, config['app_server']) if current else _app_auth_host(env)
        headers = {
            'apptype': '10', 'devicetype': '5', 'lan': 'ch', 'language': 'ch',
            'timezone': 'GMT+0800', 'deviceuniqueid': state['device_id'],
            'content-type': 'application/json;charset=UTF-8',
            'domain': f'https://{host}/center/services/rest',
            'instid': '', 'serverid': '',
        }
        if env in OSS_ORIGINS:
            headers.update(origin=OSS_ORIGINS[env], referer=OSS_ORIGINS[env] + '/')
        if current:
            token, inst_id, server_id, _ = _app_identity(current)
            # OSS 网关切换用目标 instId，但 serverId 和 Token 仍属于来源校区。
            headers.update(token=token, instid=target_id or inst_id, serverid=server_id)
        url = f"{config['oss_base']}/schsys/apiProxy/auth/{path}"
        params = None
    else:
        host = _app_auth_host(env) if current else config['app_server']
        headers = (_session_headers(*_app_identity(current), host, current['user']['username']) if current
                   else {**_APP_COMMON_HEADERS, 'host': host, 'serverid': '0',
                         'requestuniqueid': f"{state['username']}__0_106"})
        url = f'https://{host}/center/services/rest/auth/{path}'
        params = {'serino': int(time.time() * 1000) % 1000000 if current else 319}
    try:
        response = _http_request(method, url, headers=headers, params=params,
                                 json=payload, timeout=10, allow_redirects=False)
        body = response.json()
    except (requests.RequestException, ValueError):
        raise ToolError('请求认证服务失败') from None
    code = str(body.get('code')) if isinstance(body, dict) else ''
    if code == '-1001':
        raise ToolError(f'会话已失效，请重新查询{f"（{stage}）" if stage else ""}')
    if response.status_code != 200 or code != '0':
        detail = f'（{code}）' if re.fullmatch(r'-?[0-9]+', code) else ''
        # 带上游 message 与失败阶段，便于区分是登录、查校区还是切校区失败
        upstream = str(body.get('message') or '').strip() if isinstance(body, dict) else ''
        where = f'，{stage}' if stage else ''
        raise ToolError(f'认证服务返回失败{detail}{where}{f"：{upstream}" if upstream else ""}')
    return body


def _read_identity(body, username):
    user = body.get('user') or {}
    identity = {k: str(user.get(k) or '') for k in ('instId', 'serverId', 'userId', 'instCode', 'role')}
    token = body.get('token')
    if not isinstance(token, str) or not token or not identity['role'] or not all(
            _valid_id(identity[k]) for k in ('instId', 'serverId', 'userId')):
        raise ToolError('认证响应缺少有效的校区身份或 Token')
    identity['username'] = str(user.get('username') or username)
    return {'token': token, 'user': identity}


def _campus_key(user):
    return f"{str(user.get('instId') or '')}:{str(user.get('serverId') or '')}"


def _directory(state, system, current):
    schools = _tool_auth(state, system, 'GET', 'schools', current=current, stage='查校区').get('schoolVos') or []
    school_ids = list(dict.fromkeys(str(s['instId']) for s in schools
                                    if isinstance(s, dict) and _valid_id(s.get('instId'))))
    if len(school_ids) > 1:
        pool = getattr(_THREAD_LOCAL, 'pool', None)
        with ThreadPoolExecutor(max_workers=min(4, len(school_ids))) as executor:
            futures = [
                executor.submit(
                    _run_with_pool, pool, _tool_auth, state, system, 'GET',
                    f'school/{school_id}/campuses', current=current, stage='查校区',
                )
                for school_id in school_ids
            ]
            campus_pages = [f.result() for f in futures]
    else:
        campus_pages = [
            _tool_auth(state, system, 'GET', f'school/{school_id}/campuses', current=current, stage='查校区')
            for school_id in school_ids
        ]

    options = {}
    for data in campus_pages:
        for group in data.get('data') or []:
            for campus in group.get('courses') or []:
                if not all(_valid_id(campus.get(k)) for k in ('instId', 'serverId')):
                    continue
                key = _campus_key(campus)
                is_main = (str(group.get('isMainSchool')).lower() == 'true'
                           and str(group.get('instId')) == str(campus['instId']))
                options[key] = {
                    'key': key, 'instId': str(campus['instId']), 'serverId': str(campus['serverId']),
                    'instCode': str(campus.get('instCode') or campus.get('instName') or ''),
                    'courseName': str(campus.get('courseName') or campus.get('title') or ''),
                    'env': server_env(state['env'], campus['serverId']),
                    'main': is_main or options.get(key, {}).get('main', False),
                }
    return options


def _eligible_accounts(rows, inst_id, role, *, example=False):
    return {str(a['userId']): a for a in rows if isinstance(a, dict)
            and str(a.get('instId')) == inst_id and a.get('role') == role and _valid_id(a.get('userId'))
            and (str(a.get('enabled')).lower() == 'true' if example
                 else str(a.get('enabled')).lower() in ('true', 'none'))}


def _checked_switch(body, username, target, user_id, role):
    switched = _read_identity(body, username)
    user = switched['user']
    if _campus_key(user) != _campus_key(target) or (user['userId'], user['role']) != (user_id, role):
        raise ToolError('切换响应的校区或身份与目标不一致')
    return switched


def _switch_location(state, system, current, target):
    user = current['user']
    if _campus_key(user) == target['key']:
        return current
    inst_id = target['instId']
    response = _tool_auth(state, system, 'GET', f'{inst_id}/accounts', current=current, stage='查目标校区身份')
    eligible = _eligible_accounts(response.get('accounts') or [], inst_id, user['role'])
    if len(eligible) != 1:
        raise ToolError('目标校区没有唯一可用的同角色身份')
    user_id = next(iter(eligible))
    payload = {'instId': inst_id, 'userId': user_id} if system == 'oss' else None
    body = _tool_auth(state, system, 'PUT', f'account/switch/{inst_id}/{user_id}',
                      current=current, target_id=inst_id, payload=payload, stage='切校区')
    return _checked_switch(body, user['username'], target, user_id, user['role'])


def _example_request(method, app_server, path, current, principal_token):
    cur = _app_identity(current)
    if not all(cur):
        raise ToolError('校区会话身份不完整，请重新查询账号')
    headers = _session_headers(*cur, app_server, current['user']['username'])
    try:
        response = _http_request(
            method, f'https://{app_server}/center/services/rest/auth/example/{path}',
            params={'serino': int(time.time() * 1000) % 1000000, 'token': principal_token},
            headers=headers, data=b'' if method == 'PUT' else None,
            timeout=10, allow_redirects=False,
        )
        body = response.json()
    except (requests.RequestException, ValueError):
        # 请求 URL 含校长 Token，不把底层异常或响应原文返回给页面。
        raise ToolError('示例角色接口请求失败，请稍后重试') from None
    code = str(body.get('code')) if isinstance(body, dict) else ''
    if code == '-1001':
        raise ToolError('该校区会话已失效，请重新查询账号')
    if response.status_code != 200 or code != '0':
        suffix = f'（{code}）' if code.lstrip('-').isdigit() else ''
        raise ToolError(f'示例角色接口返回失败{suffix}')
    return body


def _result_row(label, identity=None, *, error=''):
    if not identity:
        return {'label': label, 'error': str(error)}
    user = identity['user']
    return {'label': label, 'userId': user['userId'], 'serverId': user['serverId'],
            'role': user['role'], 'token': identity['token']}


def _switch_example(state, current, principal, user_id, role, username):
    inst_id = principal['user']['instId']
    body = _example_request('PUT', _app_auth_host(state['env']),
                            f'account/switch/{inst_id}/{user_id}', current, principal['token'])
    return _checked_switch(body, username, principal['user'], user_id, role)


def _with_examples(state, principal):
    state['principal'] = principal
    host = _app_auth_host(state['env'])
    try:
        body = _example_request('GET', host, 'accounts', principal, principal['token'])
    except ToolError as exc:
        return [_result_row(f'App {label}', error=exc) for label in EXAMPLE_ROLES]
    current = principal
    rows = []
    for label, role in EXAMPLE_ROLES.items():
        try:
            accounts = _eligible_accounts(body.get('accounts') or [], principal['user']['instId'],
                                          role, example=True)
            if len(accounts) != 1:
                raise ToolError(f'该校区没有唯一可用的{label}示例身份')
            user_id, account = next(iter(accounts.items()))
            current = _switch_example(state, current, principal, user_id, role,
                                      account.get('username') or state['username'])
            state['sessions']['app'] = current
            rows.append(_result_row(f'App {label}', current))
        except ToolError as exc:
            rows.append(_result_row(f'App {label}', error=exc))
    return rows


def _render_system(state, system, target):
    sessions = state['sessions']
    label = 'OSS' if system == 'oss' else 'App'
    if system == 'app' and state['examples']:
        label = 'App 校长'
    rows = []
    try:
        current = sessions.get(system)
        if not current:
            raise ToolError(state['login_errors'][system])
        if system == 'app' and state['examples'] and current['user']['role'] != PRINCIPAL_ROLE:
            # 下一次切校区前先恢复当前校区的校长身份。
            principal = state['principal']
            current = _switch_example(state, current, principal, principal['user']['userId'],
                                      PRINCIPAL_ROLE, state['username'])
            sessions['app'] = state['principal'] = current
        current = _switch_location(state, system, current, target)
        sessions[system] = current
        rows.append(_result_row(label, current))
        if system == 'app' and state['examples']:
            rows.extend(_with_examples(state, current))
    except ToolError as exc:
        rows.append(_result_row(label, error=exc))
        if system == 'app' and state['examples']:
            rows.extend(_result_row(f'App {name}', error='未取得该校区的校长身份')
                        for name in EXAMPLE_ROLES)
    return rows


def _render_selection(state, selected):
    target = state['campuses'].get(selected)
    systems = ('app', 'oss') if state['extended'] else ('app',)
    if len(systems) > 1:
        pool = getattr(_THREAD_LOCAL, 'pool', None)
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = {
                system: executor.submit(_run_with_pool, pool, _render_system, state, system, target)
                for system in systems
            }
            rows = []
            for system in systems:
                rows.extend(futures[system].result())
            return rows
    return _render_system(state, systems[0], target)


def _load_campus_state(params, session, env, username):
    context_id = get_str_param(params, 'context_id')
    state = session.get(CAMPUS_SESSION_KEY)
    if (not state or 'campuses' not in state
            or (state['id'], state['env'], state['username']) != (context_id, env, username)):
        raise ToolError('查询会话已失效，请重新查询账号')
    if state['expires'] <= time.time():
        session.pop(CAMPUS_SESSION_KEY, None)
        raise ToolError('查询会话已过期，请重新查询账号')
    return state


# 账号密码：固定密码优先，未收录的走 DIM 临时密码（缓存优先，与执行器同一套逻辑）
# 返回 (密码, 是否来自临时密码缓存)；force=True 跳过缓存强制重申
def _account_password(state, username, force=False):
    fixed = FIXED_PASSWORDS.get(state['env'], {}).get(username)
    if fixed:
        return fixed, False

    def dim_token():
        if not state.get('dim_token'):
            state['dim_token'] = get_dim_token(DIM_LOGIN_BASE)
        return state['dim_token']

    password, error, _note, from_cache = ensure_temp_password(
        username, state['env'], ENV_CONFIG[state['env']]['dim_base'], dim_token, force=force)
    if not password:
        raise ToolError(f'临时密码不可用（{error}）')
    return password, from_cache


def _login_systems(state, systems, username, payload):
    # App 与 OSS 最终都经过同一认证中心，并发登录同一账号会触发服务端并发锁（-8001），须串行
    for system in systems:
        try:
            body = _tool_auth(state, system, 'PUT', 'password/login', payload=payload, stage='密码登录')
            state['sessions'][system] = _read_identity(body, username)
            state['login_errors'].pop(system, None)
        except ToolError as exc:
            state['login_errors'][system] = str(exc)


def _start_query(params, session, env, username):
    session.pop(CAMPUS_SESSION_KEY, None)
    extended = username.lower().startswith('admin')
    systems = ('app', 'oss') if extended else ('app',)
    state = {'id': uuid4().hex, 'device_id': str(uuid4()), 'env': env, 'username': username,
             'extended': extended, 'sessions': {}, 'campuses': {}, 'login_errors': {}, 'warnings': []}
    password, from_cache = _account_password(state, username)
    payload = {'PasswordLoginArgu': {'loginKey': encode_login_param(username, password)}}
    _login_systems(state, systems, username, payload)
    if from_cache and not state['sessions']:
        # 缓存密码刚申请不久就登不上，多半是还没生效：重申拿到的是同一个新密码，白耗申请次数与失败次数
        age = temp_pw_age(env, username)
        if age is not None and age < TEMP_PW_FRESH_SECONDS:
            state['warnings'].append(
                f'临时密码 {int(age // 60)} 分钟前刚申请，可能尚未生效，请稍后重新查询；'
                '稍后查询会复用同一密码，不会重复申请')
        else:
            # 本地缓存的临时密码可能已失效：强制重申一次再登录
            password = _account_password(state, username, force=True)[0]
            payload = {'PasswordLoginArgu': {'loginKey': encode_login_param(username, password)}}
            _login_systems(state, systems, username, payload)
    elif not from_cache and not state['sessions'] and any(
            '-13002' in error for error in state['login_errors'].values()):
        state['warnings'].append(
            '新申请的临时密码可能尚未生效（实测需数分钟），请稍后重新查询；稍后查询会复用同一密码，不会重复申请')
    # 本次实际使用的密码回显到页面，标明是固定密码还是 DIM 临时密码
    state['credential'] = {'label': '固定密码' if FIXED_PASSWORDS.get(env, {}).get(username) else '临时密码',
                           'value': password}

    sessions = state['sessions']
    state['examples'] = extended and ((sessions.get('app') or {}).get('user') or {}).get('role') == PRINCIPAL_ROLE
    # 校长身份返回的目录范围较大；有两个校长会话时优先用 App。
    for system in sorted(sessions, key=lambda kind: sessions[kind]['user']['role'] != PRINCIPAL_ROLE):
        try:
            options = _directory(state, system, sessions[system])
        except ToolError:
            continue
        if options:
            state['campuses'] = options
            break

    if not sessions:
        return state, ''
    current_user = next(iter(sessions.values()))['user']
    current_key = _campus_key(current_user)
    if not state['campuses']:
        state['warnings'].append('未获取可切换的校区列表，仅展示当前登录校区')
    state['campuses'].setdefault(current_key, {
        'key': current_key, 'instId': current_user['instId'], 'serverId': current_user['serverId'],
        'instCode': current_user['instCode'], 'courseName': '当前登录校区',
        'env': server_env(state['env'], current_user['serverId']), 'main': False,
    })
    # 不按主校区标记做选择：直接展示实际登录的那个校区
    return state, current_key


@register_tool('user_info', uses_session=True)
def run(params, *, session=None):
    if session is None:
        raise ToolError('用户信息查询需要会话')
    username = get_str_param(params, 'username').strip()
    env = get_choice_param(params, 'env', tuple(ENV_CONFIG), default='test')
    action = get_choice_param(params, 'action', ('all', 'switch'), default='all')
    with _pooled_http():
        if action == 'switch':
            state = _load_campus_state(params, session, env, username)
            selected = get_str_param(params, 'campus')
            if selected not in state['campuses']:
                raise ToolError('目标校区不在本次查询列表中')
        else:
            state, selected = _start_query(params, session, env, username)

        rows = _render_selection(state, selected)
    if selected:
        state['expires'] = time.time() + CAMPUS_SESSION_TTL
        session[CAMPUS_SESSION_KEY] = state
    return {'context_id': state['id'] if selected else '', 'campuses': list(state['campuses'].values()),
            'selected': selected, 'rows': rows, 'credential': state.get('credential'),
            'warnings': state['warnings']}
