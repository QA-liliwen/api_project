from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('api_app', '0031_flow_data_migrate'),
    ]

    operations = [
        # 1. DB_request_tools 清理旧字段并收紧约束
        migrations.RemoveField(
            model_name='db_request_tools',
            name='all_inputs',
        ),
        migrations.RemoveField(
            model_name='db_request_tools',
            name='log',
        ),
        migrations.RenameField(
            model_name='db_request_tools',
            old_name='all_inputs_json',
            new_name='all_inputs',
        ),
        migrations.AlterField(
            model_name='db_request_tools',
            name='name',
            field=models.CharField(default='新工具', max_length=200, verbose_name='工具名字'),
        ),
        migrations.AlterField(
            model_name='db_request_tools',
            name='des',
            field=models.TextField(blank=True, default='', verbose_name='工具描述'),
        ),
        # 2. DB_request_steps 清理旧字段、切换正式外键并收紧约束
        migrations.RemoveField(
            model_name='db_request_steps',
            name='tool_id',
        ),
        migrations.RemoveField(
            model_name='db_request_steps',
            name='request_extract_re',
        ),
        migrations.RemoveField(
            model_name='db_request_steps',
            name='request_extract_path',
        ),
        migrations.RemoveField(
            model_name='db_request_steps',
            name='final_res_re',
        ),
        migrations.RenameField(
            model_name='db_request_steps',
            old_name='tool_ref',
            new_name='tool',
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='tool',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='steps', to='api_app.db_request_tools', verbose_name='所属工具'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='name',
            field=models.CharField(blank=True, default='', max_length=200, verbose_name='步骤名称'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='filter_id',
            field=models.CharField(blank=True, default='', max_length=100, verbose_name='过滤id'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='method',
            field=models.CharField(blank=True, default='r', max_length=10, verbose_name='步骤类型'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='order',
            field=models.IntegerField(default=10, verbose_name='执行顺序'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='delay_before',
            field=models.IntegerField(default=0, verbose_name='执行前延迟(秒)'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='delay_after',
            field=models.IntegerField(default=0, verbose_name='执行后延迟(秒)'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='timeout',
            field=models.IntegerField(default=60, verbose_name='最大等待时间(秒)'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='request_method',
            field=models.CharField(blank=True, default='GET', max_length=10, verbose_name='请求方式'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='request_url',
            field=models.TextField(blank=True, default='https://', verbose_name='请求URL'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='request_headers',
            field=models.TextField(blank=True, default='{}', verbose_name='请求头'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='request_body_method',
            field=models.CharField(blank=True, default='raw_json', max_length=40, verbose_name='请求体类型'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='request_body',
            field=models.TextField(blank=True, default='', verbose_name='请求体'),
        ),
        migrations.AlterField(
            model_name='db_request_steps',
            name='request_assert_str',
            field=models.TextField(blank=True, default='', verbose_name='响应断言字符串'),
        ),
        migrations.AlterModelOptions(
            name='db_request_steps',
            options={'ordering': ['order', 'id'], 'verbose_name': '13_接口流步骤表', 'verbose_name_plural': '13_接口流步骤表'},
        ),
        # 3. DB_request_PAR 收紧约束
        migrations.AlterField(
            model_name='db_request_par',
            name='name',
            field=models.CharField(max_length=100, unique=True, verbose_name='变量名'),
        ),
        migrations.AlterField(
            model_name='db_request_par',
            name='code',
            field=models.TextField(blank=True, default='', verbose_name='变量值'),
        ),
    ]
