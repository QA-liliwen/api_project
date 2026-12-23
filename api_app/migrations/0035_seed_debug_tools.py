from django.db import migrations


SEED_TOOLS = [
    {
        'tool_key': 'json_diff',
        'name': 'JSON 比对',
        'category': '数据处理',
        'description': '对比两段 JSON 的新增、删除与修改差异',
        'sort': 21,
    },
    {
        'tool_key': 'jsonpath_extract',
        'name': 'JSONPath 提取测试',
        'category': '数据处理',
        'description': '支持 $.data[0].id、$.data[*].name 与老斜杠路径 ./data/0/id 测试提取',
        'sort': 22,
    },
    {
        'tool_key': 'regex_check',
        'name': '正则检查',
        'category': '其他工具',
        'description': '基于 Python re.findall 实时验证正则表达式提取结果',
        'sort': 30,
    },
]

REORDER_EXISTING = [
    ('user_info', '测试辅助', 10),
    ('json_format', '数据处理', 20),
    ('timestamp_convert', '其他工具', 31),
]


def seed_and_reorder_tools(apps, schema_editor):
    DB_Tool = apps.get_model('api_app', 'DB_Tool')
    for item in SEED_TOOLS:
        DB_Tool.objects.update_or_create(
            tool_key=item['tool_key'],
            defaults={
                'name': item['name'],
                'category': item['category'],
                'description': item['description'],
                'sort': item['sort'],
                'is_del': False,
            },
        )
    for key, cat, sort_val in REORDER_EXISTING:
        DB_Tool.objects.filter(tool_key=key).update(category=cat, sort=sort_val)


def unseed_tools(apps, schema_editor):
    DB_Tool = apps.get_model('api_app', 'DB_Tool')
    DB_Tool.objects.filter(tool_key__in=[x['tool_key'] for x in SEED_TOOLS]).delete()
    DB_Tool.objects.filter(tool_key='user_info').update(category='测试辅助', sort=0)
    DB_Tool.objects.filter(tool_key='json_format').update(category='数据处理', sort=1)
    DB_Tool.objects.filter(tool_key='timestamp_convert').update(category='数据处理', sort=2)


class Migration(migrations.Migration):

    dependencies = [
        ('api_app', '0034_db_logbusiness_db_loginspectionrun_and_more'),
    ]

    operations = [
        migrations.RunPython(seed_and_reorder_tools, unseed_tools),
    ]
