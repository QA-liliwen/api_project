import ast
import json
from django.db import migrations


def _parse_legacy_inputs(raw):
    if isinstance(raw, list):
        items = raw
    elif not raw or not str(raw).strip():
        items = []
    else:
        text = str(raw).strip()
        try:
            items = json.loads(text)
        except Exception:
            try:
                items = ast.literal_eval(text)
            except Exception:
                items = []
    if not isinstance(items, list):
        return []
    normalized = []
    for item in items:
        if isinstance(item, dict):
            item = dict(item)
            if item.get('type') == 'which':
                item['type'] = 'checkbox'
            normalized.append(item)
    return normalized


def _slash_path_to_jsonpath(expr):
    expr = (expr or '').strip()
    if not expr:
        return ''
    if expr.startswith('$'):
        return expr
    parts = [p.strip() for p in expr.split('/') if p.strip() not in ('', '.')]
    if not parts:
        return '$'
    out = ['$']
    for seg in parts:
        if seg.isdigit():
            out.append(f'[{seg}]')
        else:
            out.append(f'.{seg}')
    return ''.join(out)


def _parse_pipe_rules(raw, rule_type):
    if not raw or str(raw).strip() in ('', 'None'):
        return []
    rules = []
    for chunk in str(raw).split('|||'):
        chunk = chunk.strip()
        if not chunk or '=' not in chunk:
            continue
        name, expr = chunk.split('=', 1)
        name = name.strip()
        expr = expr.strip()
        if not name or not expr:
            continue
        if rule_type == 'jsonpath':
            expr = _slash_path_to_jsonpath(expr)
        rules.append({'name': name, 'type': rule_type, 'expr': expr})
    return rules


def forwards_migrate(apps, schema_editor):
    Tool = apps.get_model('api_app', 'DB_request_tools')
    Step = apps.get_model('api_app', 'DB_request_steps')
    Par = apps.get_model('api_app', 'DB_request_PAR')

    valid_tool_ids = set()
    for tool in Tool.objects.all():
        valid_tool_ids.add(tool.id)
        tool.name = (tool.name or '新工具').strip() or '新工具'
        tool.des = tool.des or ''
        tool.all_inputs_json = _parse_legacy_inputs(tool.all_inputs)
        tool.save(update_fields=['name', 'des', 'all_inputs_json'])

    for step in Step.objects.all():
        try:
            tid = int(str(step.tool_id).strip())
        except (TypeError, ValueError):
            tid = None
        if tid not in valid_tool_ids:
            step.delete()
            continue

        step.tool_ref_id = tid
        step.name = step.name or ''
        step.filter_id = step.filter_id or ''
        step.method = step.method or 'r'
        step.request_method = (step.request_method or 'GET').strip().upper()
        step.request_url = step.request_url if step.request_url is not None else 'https://'
        step.request_headers = step.request_headers if step.request_headers is not None else '{}'
        step.request_body_method = step.request_body_method or 'raw_json'
        step.request_body = step.request_body or ''
        step.request_assert_str = step.request_assert_str or ''

        extract_rules = []
        extract_rules.extend(_parse_pipe_rules(step.request_extract_re, 'regex'))
        extract_rules.extend(_parse_pipe_rules(step.request_extract_path, 'jsonpath'))
        step.extract_rules = extract_rules
        step.final_extract_rules = _parse_pipe_rules(step.final_res_re, 'regex')

        step.save(update_fields=[
            'tool_ref', 'name', 'filter_id', 'method',
            'request_method', 'request_url', 'request_headers',
            'request_body_method', 'request_body', 'request_assert_str',
            'extract_rules', 'final_extract_rules',
        ])

    seen_names = set()
    for par in Par.objects.order_by('id'):
        name = (par.name or '').strip() or f'var_{par.id}'
        if name in seen_names:
            name = f'{name}_{par.id}'
        seen_names.add(name)
        par.name = name
        par.code = par.code or ''
        par.save(update_fields=['name', 'code'])


def backwards_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('api_app', '0030_flow_schema_expand'),
    ]

    operations = [
        migrations.RunPython(forwards_migrate, backwards_noop),
    ]
