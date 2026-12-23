import json
import os
import re

import pinyin
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, HttpResponse, HttpResponseRedirect, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from api_app.api_flow.request_build import build
from api_app.models import (
    DB_Domain,
    DB_Env,
    DB_TestAccount,
    DB_request_PAR,
    DB_request_run_log,
    DB_request_steps,
    DB_request_tools,
)


def _ok(data=None, msg='ok'):
    return JsonResponse({'code': 0, 'msg': msg, 'data': data if data is not None else {}})


def _err(msg, status=200):
    return JsonResponse({'code': -1, 'msg': str(msg), 'data': {}}, status=status)


def _parse_json_body(request):
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode('utf-8'))
    except Exception:
        return {}


def _serialize_step(step):
    return {
        'id': step.id,
        'tool_id': step.tool_id,
        'name': step.name or '',
        'filter_id': step.filter_id or '',
        'method': step.method or 'r',
        'ifdo': bool(step.ifdo),
        'order': int(step.order or 0),
        'delay_before': int(step.delay_before or 0),
        'delay_after': int(step.delay_after or 0),
        'docounts': int(step.docounts or 1),
        'retry': int(step.retry or 0),
        'timeout': int(step.timeout or 60),
        'request_method': str(step.request_method or 'GET').upper(),
        'request_url': step.request_url or '',
        'request_headers': step.request_headers or '{}',
        'request_body_method': step.request_body_method or 'raw_json',
        'request_body': step.request_body or '',
        'request_assert_str': step.request_assert_str or '',
        'extract_rules': step.extract_rules if isinstance(step.extract_rules, list) else [],
        'final_extract_rules': step.final_extract_rules if isinstance(step.final_extract_rules, list) else [],
        'request_group': int(step.request_group or 0),
        'request_sign': bool(step.request_sign),
        'request_cert': bool(step.request_cert),
        'request_proxy': bool(step.request_proxy),
    }


def _normalize_inputs(all_inputs):
    """确保每个表单控件都有唯一 par_name（为空时按中文首字母自动生成，重名时自动追加序号）"""
    if not isinstance(all_inputs, list):
        return []
    used = set()
    normalized = []
    for raw in all_inputs:
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        par_name = str(item.get('par_name') or '').strip()
        if not par_name:
            base = pinyin.get_initial(str(item.get('des') or 'param')).replace(' ', '').strip() or 'param'
            base = re.sub(r'[^A-Za-z0-9_]', '', base) or 'param'
        else:
            base = par_name
        par_name = base
        idx = 2
        while par_name in used:
            par_name = f'{base}_{idx}'
            idx += 1
        item['par_name'] = par_name
        used.add(par_name)
        normalized.append(item)
    return normalized


# ==================== 兼容保留：测试用回调 & 教程下载 & 旧路由重定向 ====================


@csrf_exempt
def change_par(request):
    """修改全局变量，供 1 号示例「工具模板」本地联调测试用"""
    name = request.POST.get('name') or request.GET.get('name', '')
    code = request.POST.get('code') or request.GET.get('code', '')
    if not DB_request_PAR.objects.filter(name=name).exists():
        DB_request_PAR.objects.create(name=name, code=code)
        new_code = code
    else:
        old_code = DB_request_PAR.objects.filter(name=name).first().code
        if old_code in ['', ' ', None]:
            new_code = code
        else:
            new_code = f'{old_code}-{code}'
        DB_request_PAR.objects.filter(name=name).update(code=new_code)
    return HttpResponse(json.dumps({'name': name, 'code': new_code}, ensure_ascii=False), content_type='application/json')


def request_help(request):
    """下载数据工厂使用教程 Word 文档"""
    doc_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'templates', 'api_flow', 'DataFactory.docx',
    )
    if not os.path.exists(doc_path):
        return _err('教程文档不存在', status=404)
    response = FileResponse(open(doc_path, 'rb'))
    response['Content-Type'] = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    response['Content-Disposition'] = (
        'attachment;filename=' + '数据工厂创建教程'.encode('utf-8').decode('ISO-8859-1') + '.docx'
    )
    return response


def legacy_request_tools_redirect(request):
    return HttpResponseRedirect('/api_flow/')


def legacy_set_tools_redirect(request, id):
    return HttpResponseRedirect(f'/api_flow/{id}/edit/')


def legacy_run_tools_redirect(request, id):
    return HttpResponseRedirect(f'/api_flow/{id}/run/')


# ==================== 元数据（域名 / 环境 / 预置角色账号） ====================


def flow_meta(request):
    domains = list(
        DB_Domain.objects.filter(is_del=False)
        .order_by('-is_default', 'id')
        .values('id', 'name', 'domain', 'app_server', 'is_default')
    )
    envs = list(
        DB_Env.objects.filter(is_del=False)
        .order_by('-is_default', 'id')
        .values('id', 'name', 'env', 'is_default')
    )
    accounts = list(
        DB_TestAccount.objects.filter(is_del=False)
        .order_by('env_id', 'id')
        .values('id', 'env_id', 'role', 'username')
    )
    return _ok({'domains': domains, 'envs': envs, 'accounts': accounts})


# ==================== 工具管理 CRUD + 克隆 ====================


def flow_tools_list(request):
    keyword = (request.GET.get('keyword') or '').strip().lower()
    category = (request.GET.get('category') or '').strip()

    all_qs = DB_request_tools.objects.filter(is_del=False).order_by('id')
    # 始终返回全量分类，避免选中某个分类后下拉框丢失其他分类选项
    categories = sorted({t.category for t in all_qs if t.category})
    qs = all_qs.filter(category=category) if category else all_qs

    items = []
    for tool in qs:
        if keyword and keyword not in (tool.name or '').lower() and keyword not in (tool.des or '').lower():
            continue
        last_log = DB_request_run_log.objects.filter(tool_id=tool.id).first()
        items.append({
            'id': tool.id,
            'name': tool.name,
            'des': tool.des or '',
            'category': tool.category or '',
            'step_count': tool.steps.count(),
            'input_count': len(tool.all_inputs) if isinstance(tool.all_inputs, list) else 0,
            'updated_at': tool.updated_at.strftime('%Y-%m-%d %H:%M:%S') if tool.updated_at else '',
            'last_status': last_log.status if last_log else '',
        })
    return _ok({'tools': items, 'categories': categories})


@csrf_exempt
def flow_tool_create(request):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    data = _parse_json_body(request)
    name = str(data.get('name') or '').strip()
    if not name:
        return _err('工具名称不能为空')
    tool = DB_request_tools.objects.create(
        name=name,
        des=str(data.get('des') or '').strip(),
        category=str(data.get('category') or '').strip(),
        all_inputs=[],
    )
    return _ok({'id': tool.id, 'name': tool.name}, msg='创建成功')


def flow_tool_detail(request, tool_id):
    tool = DB_request_tools.objects.filter(id=tool_id, is_del=False).first()
    if not tool:
        return _err('工具不存在或已删除')
    steps = [_serialize_step(s) for s in tool.steps.all().order_by('order', 'id')]
    return _ok({
        'tool': {
            'id': tool.id,
            'name': tool.name,
            'des': tool.des or '',
            'category': tool.category or '',
            'all_inputs': tool.all_inputs if isinstance(tool.all_inputs, list) else [],
            'updated_at': tool.updated_at.strftime('%Y-%m-%d %H:%M:%S') if tool.updated_at else '',
        },
        'steps': steps,
    })


@csrf_exempt
def flow_tool_save(request, tool_id):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    tool = DB_request_tools.objects.filter(id=tool_id, is_del=False).first()
    if not tool:
        return _err('工具不存在或已删除')
    data = _parse_json_body(request)
    if 'name' in data:
        name = str(data.get('name') or '').strip()
        if not name:
            return _err('工具名称不能为空')
        tool.name = name
    if 'des' in data:
        tool.des = str(data.get('des') or '')
    if 'category' in data:
        tool.category = str(data.get('category') or '').strip()
    if 'all_inputs' in data:
        tool.all_inputs = _normalize_inputs(data.get('all_inputs'))
    tool.save()
    return _ok({'id': tool.id, 'all_inputs': tool.all_inputs}, msg='保存成功')


@csrf_exempt
def flow_tool_delete(request, tool_id):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    updated = DB_request_tools.objects.filter(id=tool_id, is_del=False).update(is_del=True)
    if not updated:
        return _err('工具不存在或已删除')
    return _ok({'id': tool_id}, msg='删除成功')


@csrf_exempt
def flow_tool_clone(request, tool_id):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    src = DB_request_tools.objects.filter(id=tool_id, is_del=False).first()
    if not src:
        return _err('源工具不存在')
    with transaction.atomic():
        new_tool = DB_request_tools.objects.create(
            name=f'{src.name} (副本)',
            des=src.des,
            category=src.category,
            all_inputs=src.all_inputs if isinstance(src.all_inputs, list) else [],
        )
        for s in src.steps.all().order_by('order', 'id'):
            DB_request_steps.objects.create(
                tool=new_tool,
                name=s.name,
                filter_id=s.filter_id,
                method=s.method,
                ifdo=s.ifdo,
                order=s.order,
                delay_before=s.delay_before,
                delay_after=s.delay_after,
                docounts=s.docounts,
                retry=s.retry,
                timeout=s.timeout,
                request_method=s.request_method,
                request_url=s.request_url,
                request_headers=s.request_headers,
                request_body_method=s.request_body_method,
                request_body=s.request_body,
                request_assert_str=s.request_assert_str,
                extract_rules=s.extract_rules,
                final_extract_rules=s.final_extract_rules,
                request_group=s.request_group,
                request_sign=s.request_sign,
                request_cert=s.request_cert,
                request_proxy=s.request_proxy,
            )
    return _ok({'id': new_tool.id, 'name': new_tool.name}, msg='克隆成功')


# ==================== 步骤管理 CRUD + 排序 + 可用变量 ====================


@csrf_exempt
def flow_step_add(request, tool_id):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    tool = DB_request_tools.objects.filter(id=tool_id, is_del=False).first()
    if not tool:
        return _err('工具不存在')
    max_order = 0
    last_step = tool.steps.order_by('-order').first()
    if last_step:
        max_order = int(last_step.order or 0)
    data = _parse_json_body(request)
    step = DB_request_steps.objects.create(
        tool=tool,
        order=max_order + 10,
        name=str(data.get('name') or '新步骤').strip(),
        request_method='POST',
        request_url='https://#domain#/',
        request_headers='{}',
        request_body_method='raw_json',
        request_body='{}',
    )
    return _ok({'step': _serialize_step(step)}, msg='新增步骤成功')


@csrf_exempt
def flow_step_save(request, step_id):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    step = DB_request_steps.objects.filter(id=step_id).first()
    if not step:
        return _err('步骤不存在')
    data = _parse_json_body(request)

    str_fields = [
        'name', 'filter_id', 'method', 'request_method', 'request_url',
        'request_headers', 'request_body_method', 'request_body', 'request_assert_str',
    ]
    for f in str_fields:
        if f in data:
            val = '' if data[f] is None else str(data[f])
            if f == 'request_method':
                val = val.strip().upper() or 'GET'
            setattr(step, f, val)

    int_fields = ['order', 'delay_before', 'delay_after', 'docounts', 'retry', 'timeout', 'request_group']
    for f in int_fields:
        if f in data:
            try:
                setattr(step, f, int(data[f]))
            except (TypeError, ValueError):
                pass

    bool_fields = ['ifdo', 'request_sign', 'request_cert', 'request_proxy']
    for f in bool_fields:
        if f in data:
            setattr(step, f, bool(data[f]))

    if 'request_headers' in data:
        hdr_text = str(data.get('request_headers') or '').strip()
        if hdr_text:
            try:
                parsed_hdr = json.loads(hdr_text)
                if not isinstance(parsed_hdr, dict):
                    return _err('请求头必须是 JSON 对象（如 {"XX-Token": "{#token#}"}）')
            except Exception as e:
                return _err(f'请求头不是合法 JSON：{e}')

    if 'extract_rules' in data and isinstance(data['extract_rules'], list):
        step.extract_rules = [
            {
                'name': str(r.get('name') or '').strip(),
                'type': str(r.get('type') or 'jsonpath').strip().lower(),
                'expr': str(r.get('expr') or '').strip(),
            }
            for r in data['extract_rules']
            if isinstance(r, dict) and (str(r.get('name') or '').strip() or str(r.get('expr') or '').strip())
        ]
    if 'final_extract_rules' in data and isinstance(data['final_extract_rules'], list):
        step.final_extract_rules = [
            {
                'name': str(r.get('name') or '').strip(),
                'type': str(r.get('type') or 'jsonpath').strip().lower(),
                'expr': str(r.get('expr') or '').strip(),
            }
            for r in data['final_extract_rules']
            if isinstance(r, dict) and (str(r.get('name') or '').strip() or str(r.get('expr') or '').strip())
        ]

    step.save()
    return _ok({'step': _serialize_step(step)}, msg='保存步骤成功')


@csrf_exempt
def flow_step_delete(request, step_id):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    deleted, _ = DB_request_steps.objects.filter(id=step_id).delete()
    if not deleted:
        return _err('步骤不存在')
    return _ok({'id': step_id}, msg='删除步骤成功')


@csrf_exempt
def flow_steps_reorder(request, tool_id):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    data = _parse_json_body(request)
    step_ids = data.get('step_ids') or []
    if not isinstance(step_ids, list):
        return _err('step_ids 参数格式错误')
    with transaction.atomic():
        for idx, sid in enumerate(step_ids, start=1):
            DB_request_steps.objects.filter(id=sid, tool_id=tool_id).update(order=idx * 10)
    return _ok({'count': len(step_ids)}, msg='排序已保存')


def flow_step_variables(request, step_id):
    step = DB_request_steps.objects.select_related('tool').filter(id=step_id).first()
    if not step:
        return _err('步骤不存在')

    tool = step.tool
    globals_list = [
        {'name': p.name, 'token': f'#{p.name}#', 'desc': p.description or p.code[:40]}
        for p in DB_request_PAR.objects.all().order_by('id')
    ]
    builtin_vars = [
        {'name': 'domain', 'token': '#domain#', 'desc': '所选主域名（如 devapi1.lingshi.com）'},
        {'name': 'env', 'token': '#env#', 'desc': '所选环境段（如 vs2 / xs / ws）'},
        {'name': 'app_server', 'token': '#app_server#', 'desc': '所选 App 登录域名'},
        {'name': 'timestamp', 'token': '#timestamp#', 'desc': '当前 10 位秒级时间戳'},
        {'name': 'loop_index', 'token': '#loop_index#', 'desc': '当前循环次数（从 1 开始）'},
    ]

    user_vars = []
    has_account = False
    for inp in (tool.all_inputs if isinstance(tool.all_inputs, list) else []):
        if not isinstance(inp, dict) or not inp.get('par_name'):
            continue
        pn = inp['par_name']
        des = inp.get('des') or pn
        user_vars.append({'name': pn, 'token': f'{{#{pn}#}}', 'desc': des})
        if inp.get('type') == 'account':
            user_vars.append({'name': f'{pn}.token', 'token': f'{{#{pn}.token#}}', 'desc': f'{des} Token'})
            user_vars.append({'name': f'{pn}.serverId', 'token': f'{{#{pn}.serverId#}}', 'desc': f'{des} serverId'})
            if not has_account:
                user_vars.append({'name': 'token', 'token': '{#token#}', 'desc': '主账号 Token 简写'})
                user_vars.append({'name': 'serverId', 'token': '{#serverId#}', 'desc': '主账号 serverId 简写'})
                has_account = True

    temp_vars = []
    before_steps = DB_request_steps.objects.filter(
        tool_id=tool.id,
    ).filter(
        Q(order__lt=step.order) | Q(order=step.order, id__lt=step.id)
    ).order_by('order', 'id')
    for bs in before_steps:
        for r in (bs.extract_rules if isinstance(bs.extract_rules, list) else []):
            if isinstance(r, dict) and r.get('name'):
                rname = str(r['name']).strip()
                temp_vars.append({
                    'name': rname,
                    'token': f'[#{rname}#]',
                    'desc': f'来自步骤 [{bs.name}]',
                })

    return _ok({
        'builtin_vars': builtin_vars,
        'global_vars': globals_list,
        'user_vars': user_vars,
        'temp_vars': temp_vars,
    })


# ==================== 工具执行 ====================


def _filter_steps_by_radio(tool, user_data):
    all_steps = list(tool.steps.all().order_by('order', 'id'))
    all_inputs = tool.all_inputs if isinstance(tool.all_inputs, list) else []
    del_filter = set()
    for ai in all_inputs:
        if not isinstance(ai, dict) or ai.get('type') != 'radio':
            continue
        par_name = ai.get('par_name')
        actual = user_data.get(par_name)
        for opt in ai.get('data') or []:
            fid = opt.get('filter_id')
            if fid not in ('', None, ' ', False) and str(actual) == str(opt.get('value')):
                del_filter.add(str(fid))
    return [s for s in all_steps if str(s.filter_id or '') not in del_filter]


@csrf_exempt
def flow_run(request):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    data = _parse_json_body(request)
    tool_id = data.get('tool_id')
    user_data = data.get('user_data') or {}
    domain_id = data.get('domain_id') or None
    env_id = data.get('env_id') or None
    force_refresh_token = bool(data.get('force_refresh_token', False))

    tool = DB_request_tools.objects.filter(id=tool_id, is_del=False).first()
    if not tool:
        return _err('工具不存在或已删除')

    steps = _filter_steps_by_radio(tool, user_data)
    res = build(
        user_data,
        steps,
        all_inputs=tool.all_inputs,
        domain_id=domain_id,
        env_id=env_id,
        force_refresh_token=force_refresh_token,
    )
    return JsonResponse({
        'code': 0 if res.get('code') == 0 else -1,
        'msg': res.get('msg', ''),
        'data': res,
    })


# ==================== 全局变量 CRUD ====================


def flow_globals_list(request):
    rows = [
        {
            'id': p.id,
            'name': p.name,
            'code': p.code or '',
            'description': p.description or '',
            'updated_at': p.updated_at.strftime('%Y-%m-%d %H:%M:%S') if p.updated_at else '',
        }
        for p in DB_request_PAR.objects.all().order_by('id')
    ]
    return _ok({'globals': rows})


@csrf_exempt
def flow_globals_save(request):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    data = _parse_json_body(request)
    gid = data.get('id')
    name = str(data.get('name') or '').strip()
    code = str(data.get('code') or '')
    desc = str(data.get('description') or '').strip()
    if not name:
        return _err('变量名不能为空')

    if gid:
        obj = DB_request_PAR.objects.filter(id=gid).first()
        if not obj:
            return _err('变量不存在')
        if DB_request_PAR.objects.filter(name=name).exclude(id=gid).exists():
            return _err(f'变量名 [{name}] 已存在')
        obj.name = name
        obj.code = code
        obj.description = desc
        obj.save()
    else:
        if DB_request_PAR.objects.filter(name=name).exists():
            return _err(f'变量名 [{name}] 已存在')
        obj = DB_request_PAR.objects.create(name=name, code=code, description=desc)
    return _ok({'id': obj.id}, msg='保存成功')


@csrf_exempt
def flow_globals_delete(request):
    if request.method != 'POST':
        return _err('仅支持 POST 请求')
    data = _parse_json_body(request)
    gid = data.get('id')
    deleted, _ = DB_request_PAR.objects.filter(id=gid).delete()
    if not deleted:
        return _err('变量不存在')
    return _ok({'id': gid}, msg='删除成功')

