import json

from django.http import JsonResponse

from api_app.api_tools.backend.token_service import (
    get_batch_tokens,
    get_token,
    get_user_tokens,
)


def _parse_json_post(request):
    if request.method != 'POST':
        return None, JsonResponse({'code': -1, 'message': '仅支持 POST 请求'}, status=405)
    if not request.body:
        return {}, None
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, JsonResponse({'code': -1, 'message': '请求体不是合法 JSON'}, status=400)
    if not isinstance(data, dict):
        return None, JsonResponse({'code': -1, 'message': '请求体必须是 JSON 对象'}, status=400)
    return data, None


def _to_bool(val, default=False):
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    return str(val).strip().lower() in ('1', 'true', 'yes', 'on')


# POST /api/token/single/  —— 获取单账号指定单端（oss / app）Token
def token_single(request):
    data, err_resp = _parse_json_post(request)
    if err_resp:
        return err_resp
    try:
        res = get_token(
            username=data.get('username', ''),
            system=data.get('system', 'oss'),
            domain_id=data.get('domain_id'),
            env_id=data.get('env_id'),
            domain=data.get('domain'),
            env=data.get('env'),
            app_server=data.get('app_server'),
            is_trustee=_to_bool(data.get('is_trustee'), False),
            use_cache=_to_bool(data.get('use_cache'), True),
            force_refresh=_to_bool(data.get('force_refresh'), False),
        )
    except ValueError as e:
        return JsonResponse({'code': -1, 'message': str(e)}, status=400)
    except Exception as e:
        return JsonResponse({'code': -1, 'message': f'获取 Token 异常: {e}'}, status=500)

    if not res['ok']:
        return JsonResponse({'code': -1, 'message': res['error'] or '获取 Token 失败', 'data': res})
    return JsonResponse({'code': 0, 'message': '获取成功', 'data': res})


# POST /api/token/user/  —— 获取单账号全端（默认 oss + app，也可指定 systems）Token
def token_user(request):
    data, err_resp = _parse_json_post(request)
    if err_resp:
        return err_resp
    try:
        res = get_user_tokens(
            username=data.get('username', ''),
            domain_id=data.get('domain_id'),
            env_id=data.get('env_id'),
            domain=data.get('domain'),
            env=data.get('env'),
            app_server=data.get('app_server'),
            systems=data.get('systems') or data.get('system') or ('oss', 'app'),
            is_trustee=_to_bool(data.get('is_trustee'), False),
            use_cache=_to_bool(data.get('use_cache'), True),
            force_refresh=_to_bool(data.get('force_refresh'), False),
        )
    except ValueError as e:
        return JsonResponse({'code': -1, 'message': str(e)}, status=400)
    except Exception as e:
        return JsonResponse({'code': -1, 'message': f'获取 Token 异常: {e}'}, status=500)

    if not res['ok']:
        return JsonResponse({'code': -1, 'message': res['error'] or '部分或全部端获取 Token 失败', 'data': res})
    return JsonResponse({'code': 0, 'message': '获取成功', 'data': res})


# POST /api/token/batch/  —— 批量获取多账号 Token（支持直接传 usernames 或 use_env_roles=true）
def token_batch(request):
    data, err_resp = _parse_json_post(request)
    if err_resp:
        return err_resp
    usernames = data.get('usernames')
    if usernames is not None and not isinstance(usernames, list):
        return JsonResponse({'code': -1, 'message': 'usernames 必须是数组'}, status=400)
    trustee_usernames = data.get('trustee_usernames') or []
    if not isinstance(trustee_usernames, list):
        return JsonResponse({'code': -1, 'message': 'trustee_usernames 必须是数组'}, status=400)

    try:
        res = get_batch_tokens(
            usernames=usernames or [],
            domain_id=data.get('domain_id'),
            env_id=data.get('env_id'),
            domain=data.get('domain'),
            env=data.get('env'),
            app_server=data.get('app_server'),
            systems=data.get('systems') or ('oss', 'app'),
            trustee_usernames=trustee_usernames,
            use_env_roles=_to_bool(data.get('use_env_roles'), False),
            use_cache=_to_bool(data.get('use_cache'), True),
            force_refresh=_to_bool(data.get('force_refresh'), False),
        )
    except ValueError as e:
        return JsonResponse({'code': -1, 'message': str(e)}, status=400)
    except Exception as e:
        return JsonResponse({'code': -1, 'message': f'批量获取 Token 异常: {e}'}, status=500)

    if not res['ok']:
        return JsonResponse({'code': -1, 'message': res['error'] or '部分账号获取 Token 失败', 'data': res})
    return JsonResponse({'code': 0, 'message': '获取成功', 'data': res})
