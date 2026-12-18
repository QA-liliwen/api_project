from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ('api_app', '0029_reorder_verbose_names'),
    ]

    operations = [
        # 1. 新增接口流运行日志表
        migrations.CreateModel(
            name='DB_request_run_log',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('domain_name', models.CharField(blank=True, default='', max_length=200, verbose_name='执行域名')),
                ('env_name', models.CharField(blank=True, default='', max_length=100, verbose_name='执行环境')),
                ('status', models.CharField(default='success', max_length=20, verbose_name='执行状态')),
                ('message', models.TextField(blank=True, default='', verbose_name='结果摘要/报错信息')),
                ('duration_ms', models.IntegerField(default=0, verbose_name='总耗时(ms)')),
                ('user_inputs', models.JSONField(blank=True, default=dict, verbose_name='入参快照')),
                ('final_result', models.JSONField(blank=True, default=dict, verbose_name='最终产出结果')),
                ('step_logs', models.JSONField(blank=True, default=list, verbose_name='步骤执行明细')),
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True, verbose_name='执行时间')),
                ('tool', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='run_logs', to='api_app.db_request_tools', verbose_name='所属工具')),
            ],
            options={
                'verbose_name': '15_接口流运行日志表',
                'verbose_name_plural': '15_接口流运行日志表',
                'ordering': ['-id'],
                'indexes': [models.Index(fields=['tool', '-id'], name='api_app_db__tool_id_7a74a5_idx')],
            },
        ),
        # 2. DB_request_tools 扩字段
        migrations.AddField(
            model_name='db_request_tools',
            name='all_inputs_json',
            field=models.JSONField(blank=True, default=list, verbose_name='所有输入设置'),
        ),
        migrations.AddField(
            model_name='db_request_tools',
            name='category',
            field=models.CharField(blank=True, default='', max_length=50, verbose_name='分类'),
        ),
        migrations.AddField(
            model_name='db_request_tools',
            name='is_del',
            field=models.BooleanField(default=False, verbose_name='是否删除'),
        ),
        migrations.AddField(
            model_name='db_request_tools',
            name='created_at',
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now, verbose_name='创建时间'),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='db_request_tools',
            name='updated_at',
            field=models.DateTimeField(auto_now=True, verbose_name='更新时间'),
        ),
        # 3. DB_request_steps 扩字段（使用临时外键 tool_ref 避开旧 CharField 列 tool_id 冲突）
        migrations.AddField(
            model_name='db_request_steps',
            name='tool_ref',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, related_name='steps', to='api_app.db_request_tools', verbose_name='所属工具'),
        ),
        migrations.AddField(
            model_name='db_request_steps',
            name='extract_rules',
            field=models.JSONField(blank=True, default=list, verbose_name='步骤提取规则'),
        ),
        migrations.AddField(
            model_name='db_request_steps',
            name='final_extract_rules',
            field=models.JSONField(blank=True, default=list, verbose_name='最终产出提取规则'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='request_url',
            field=models.TextField(blank=True, default='https://', null=True, verbose_name='请求URL'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='request_headers',
            field=models.TextField(blank=True, default='{}', null=True, verbose_name='请求头'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='request_body',
            field=models.TextField(blank=True, default='', null=True, verbose_name='请求体'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='request_assert_str',
            field=models.TextField(blank=True, default='', null=True, verbose_name='响应断言字符串'),
        ),
        # 4. DB_request_PAR 扩字段
        migrations.AddField(
            model_name='db_request_par',
            name='description',
            field=models.CharField(blank=True, default='', max_length=200, verbose_name='说明'),
        ),
        migrations.AddField(
            model_name='db_request_par',
            name='updated_at',
            field=models.DateTimeField(auto_now=True, verbose_name='更新时间'),
        ),
        migrations.AlterField(
            model_name='db_request_par',
            name='name',
            field=models.CharField(blank=True, default='', max_length=100, null=True, verbose_name='变量名'),
        ),
        migrations.AlterField(
            model_name='db_request_par',
            name='code',
            field=models.TextField(blank=True, default='', null=True, verbose_name='变量值'),
        ),
    ]
