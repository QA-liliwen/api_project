from django.db import models


# 测试角色清单（存储/脚本用英文；前端展示时映射回中文，固定 6 角色 × 3 环境 = 18 条）
TEST_ROLES = ['zhihui', 'exam', 'content', 'org', 'student', 'afterschool']


# ==================== 0x 公共基础 ====================


# 域名
class DB_Domain(models.Model):
    name = models.CharField('域名名称', null=True, blank=True, max_length=200, unique=True)
    domain = models.CharField('域名', null=True, blank=True, max_length=200, unique=True)
    app_server = models.CharField('App登录域名', null=True, blank=True, max_length=200)
    is_default = models.BooleanField('默认项', default=False)
    is_del = models.BooleanField('是否删除', default=False)

    class Meta:
        verbose_name = '01_域名表'
        verbose_name_plural = '01_域名表'

    def __str__(self):
        return f"{self.name} {self.domain}"


# 环境
class DB_Env(models.Model):
    name = models.CharField('域名名称', null=True, blank=True, max_length=50, unique=True)
    env = models.CharField('环境', null=True, blank=True, max_length=200, unique=True)
    is_default = models.BooleanField('默认项', default=False)
    is_del = models.BooleanField('是否删除', default=False)

    class Meta:
        verbose_name = '02_环境表'
        verbose_name_plural = '02_环境表'

    def __str__(self):
        return f"{self.name} {self.env}"


# SQL 连接配置
class DB_SqlEnv(models.Model):
    env_name = models.CharField('环境名称', max_length=50, unique=True)  # 与 DB_Domain.domain 对应，如 devapi1.lingshi.com
    host = models.CharField('主机', max_length=200)
    port = models.IntegerField('端口', default=3306)
    user = models.CharField('账号', max_length=100)
    password = models.CharField('密码', max_length=200)
    is_del = models.BooleanField('是否删除', default=False)

    class Meta:
        verbose_name = '03_SQL连接表'
        verbose_name_plural = '03_SQL连接表'

    def __str__(self):
        return f"{self.env_name} {self.host}:{self.port}"


# 工具箱
# tool_key 同时作为前端组件映射 key 与后端注册表 key，上线后不得修改
class DB_Tool(models.Model):
    name = models.CharField('工具名称', max_length=100)
    tool_key = models.CharField('工具标识', max_length=50, unique=True)
    category = models.CharField('分类', max_length=50, null=True, blank=True)
    description = models.TextField('工具说明', null=True, blank=True)
    is_del = models.BooleanField('是否删除', default=False)
    sort = models.IntegerField('序号', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = '04_工具表'
        verbose_name_plural = '04_工具表'

    def __str__(self):
        return f"{self.id} {self.name} ({self.tool_key})"


# ==================== 1x 自动化测试 ====================


# 一级标签
class DB_FirstTag(models.Model):
    name = models.CharField('一级标签名称', max_length=100, unique=True)
    is_del = models.BooleanField('是否删除', default=False)
    sort = models.IntegerField("序号", null=True, blank=True)

    class Meta:
        verbose_name = '11_一级标签'
        verbose_name_plural = '11_一级标签'

    def __str__(self):
        return f"{self.id} {self.name}"


# 二级标签
class DB_SecondTag(models.Model):
    first_tag = models.ForeignKey('DB_FirstTag', verbose_name='一级标签', on_delete=models.SET_NULL, null=True, blank=True)
    name = models.CharField('二级标签名称', null=True, blank=True, max_length=100)
    is_del = models.BooleanField('是否删除', default=False)
    sort = models.IntegerField("序号", null=True, blank=True)

    class Meta:
        verbose_name = '12_二级标签'
        verbose_name_plural = '12_二级标签'

    def __str__(self):
        return f"{self.first_tag_id}_{self.id} {self.name}"


# 接口数据
class DB_Interface(models.Model):
    name = models.CharField('接口名称', max_length=200)
    tag = models.ForeignKey('DB_FirstTag', verbose_name='一级标签', on_delete=models.SET_NULL, null=True, blank=True)
    url = models.CharField('请求URL', max_length=500)
    method = models.CharField('请求方法', max_length=10)
    headers = models.JSONField('请求头', default=dict, blank=True)
    params = models.JSONField('请求参数', default=dict, blank=True)
    description = models.TextField('描述', blank=True)
    is_del = models.BooleanField('是否删除', default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    sort = models.IntegerField('序号', null=True, blank=True, default=0)

    class Meta:
        verbose_name = '13_接口表'
        verbose_name_plural = '13_接口表'

    def __str__(self):
        return f"{self.id} {self.name} ({self.url})"


# 测试项
class DB_TestItem(models.Model):
    name = models.CharField('测试项名称', max_length=200, unique=True)
    second_tag = models.ForeignKey('DB_SecondTag', verbose_name='二级标签', on_delete=models.SET_NULL, null=True, blank=True)
    type = models.IntegerField('项目类型', choices=[(1, '单接口用例'), (2, '多接口脚本')], default=1)
    interface = models.ForeignKey('DB_Interface', verbose_name='关联接口', on_delete=models.SET_NULL, null=True, blank=True)
    cases = models.JSONField("用例数据", default=list, blank=True)
    script_content = models.TextField('脚本内容', blank=True, default='')
    script_filename = models.CharField('脚本文件名', max_length=255, blank=True, default='')
    script_inputs = models.TextField('多接口入参', blank=True, default='')
    doc_link = models.CharField('文档链接', max_length=500, blank=True, default='')
    sql_database = models.CharField('SQL库名', max_length=200, blank=True, default='')
    role = models.CharField('测试角色', max_length=50, blank=True, default='')
    system = models.CharField('测试端', max_length=10, blank=True, default='')
    description = models.TextField('描述', blank=True)
    is_del = models.BooleanField('是否删除', default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    sort = models.IntegerField("序号", null=True, blank=True)

    class Meta:
        verbose_name = '14_测试项表'
        verbose_name_plural = '14_测试项表'

    def __str__(self):
        return f"{self.id} {self.name}"


# 测试记录表
class DB_run_result(models.Model):
    test_items = models.CharField("测试项ID列表", max_length=500, blank=True, default="")
    description = models.TextField('描述', blank=True)
    status = models.CharField("状态", max_length=20, default="running")
    total = models.IntegerField("总用例数", null=True, blank=True)
    passed = models.IntegerField("通过", null=True, blank=True)
    failed = models.IntegerField("失败", null=True, blank=True)
    skipped = models.IntegerField("跳过", null=True, blank=True)
    jenkins_build_url = models.CharField("Jenkins构建链接", max_length=500, blank=True, null=True, default="")

    started_at = models.DateTimeField("开始时间", null=True, blank=True)
    finished_at = models.DateTimeField("结束时间", null=True, blank=True)
    duration_seconds = models.FloatField("执行耗时(秒)", null=True, blank=True)

    executor = models.CharField("执行人", max_length=100, blank=True, default="")
    trigger_source = models.CharField("触发来源", max_length=50, blank=True, default="web")
    env = models.CharField("执行环境", max_length=50, blank=True, default="")

    cases_json_file = models.CharField("用例JSON文件名", max_length=255, blank=True, null=True, default="")
    log_file = models.CharField("日志文件名", max_length=255, blank=True, null=True, default="")
    report_file = models.CharField("测试报告文件名", max_length=255, blank=True, null=True, default="")

    class Meta:
        verbose_name = '15_测试记录表'
        verbose_name_plural = '15_测试记录表'

    def __str__(self):
        return f"{self.id} {self.description} {self.test_items}"


# 测试账号（按 环境+角色 维护映射；执行时按 环境+角色 解析用户名，批量获取 token）
class DB_TestAccount(models.Model):
    env = models.ForeignKey('DB_Env', verbose_name='测试环境', on_delete=models.SET_NULL, null=True, blank=True)
    role = models.CharField('角色', max_length=50, default='')
    username = models.CharField('测试用户名', max_length=100)
    is_del = models.BooleanField('是否删除', default=False)

    class Meta:
        verbose_name = '16_测试账号表'
        verbose_name_plural = '16_测试账号表'
        unique_together = ('env', 'role')

    def __str__(self):
        return f"{self.env_id}_{self.role}_{self.username}"


# 请求头模板
class DB_HeaderTemplate(models.Model):
    name = models.CharField('请求头模板名称', null=True, blank=True, max_length=100)
    system = models.CharField('系统类型', max_length=10, blank=True, default='')
    headers = models.JSONField('请求头内容', default=dict, blank=True)
    is_del = models.BooleanField('是否删除', default=False)

    class Meta:
        verbose_name = '17_请求头模板表'
        verbose_name_plural = '17_请求头模板表'

    def __str__(self):
        return f"{self.name}"


# ==================== 2x 数据流（接口流 / api_flow） ====================


# 接口请求工具表
class DB_request_tools(models.Model):
    name = models.CharField('工具名字', max_length=200, default='新工具')
    des = models.TextField('工具描述', blank=True, default='')
    category = models.CharField('分类', max_length=50, blank=True, default='')
    all_inputs = models.JSONField('所有输入设置', default=list, blank=True)
    is_del = models.BooleanField('是否删除', default=False)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '21_接口流工具表'
        verbose_name_plural = '21_接口流工具表'

    def __str__(self):
        return str(self.name)


# 接口请求信息
class DB_request_steps(models.Model):
    tool = models.ForeignKey(
        'DB_request_tools',
        verbose_name='所属工具',
        on_delete=models.CASCADE,
        related_name='steps',
    )
    name = models.CharField('步骤名称', max_length=200, blank=True, default='')
    filter_id = models.CharField('过滤id', max_length=100, blank=True, default='')
    method = models.CharField('步骤类型', max_length=10, blank=True, default='r')
    ifdo = models.BooleanField('是否执行', default=True)
    order = models.IntegerField('执行顺序', default=10)
    delay_before = models.IntegerField('执行前延迟(秒)', default=0)
    delay_after = models.IntegerField('执行后延迟(秒)', default=0)
    docounts = models.IntegerField('执行次数', default=1)
    retry = models.IntegerField('重试次数', default=0)
    timeout = models.IntegerField('最大等待时间(秒)', default=60)
    # HTTP 请求配置
    request_method = models.CharField('请求方式', max_length=10, blank=True, default='GET')
    request_url = models.TextField('请求URL', blank=True, default='https://')
    request_headers = models.TextField('请求头', blank=True, default='{}')
    request_body_method = models.CharField('请求体类型', max_length=40, blank=True, default='raw_json')
    request_body = models.TextField('请求体', blank=True, default='')
    request_assert_str = models.TextField('响应断言字符串', blank=True, default='')
    extract_rules = models.JSONField('步骤提取规则', default=list, blank=True)
    final_extract_rules = models.JSONField('最终产出提取规则', default=list, blank=True)
    request_group = models.IntegerField('分组-登录态持久化', default=0)
    request_sign = models.BooleanField('是否加密验签', default=False)
    request_cert = models.BooleanField('是否带证书', default=False)
    request_proxy = models.BooleanField('是否加代理', default=False)

    class Meta:
        verbose_name = '22_接口流步骤表'
        verbose_name_plural = '22_接口流步骤表'
        ordering = ['order', 'id']

    def __str__(self):
        return f"[{self.tool_id}] {self.order}_{self.name}"


# 接口工具全局变量表
class DB_request_PAR(models.Model):
    name = models.CharField('变量名', max_length=100, unique=True)
    code = models.TextField('变量值', blank=True, default='')
    description = models.CharField('说明', max_length=200, blank=True, default='')
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '23_接口流全局变量表'
        verbose_name_plural = '23_接口流全局变量表'

    def __str__(self):
        return str(self.name)


# 接口流运行日志表
class DB_request_run_log(models.Model):
    tool = models.ForeignKey(
        'DB_request_tools',
        verbose_name='所属工具',
        on_delete=models.CASCADE,
        related_name='run_logs',
    )
    domain_name = models.CharField('执行域名', max_length=200, blank=True, default='')
    env_name = models.CharField('执行环境', max_length=100, blank=True, default='')
    status = models.CharField('执行状态', max_length=20, default='success')
    message = models.TextField('结果摘要/报错信息', blank=True, default='')
    duration_ms = models.IntegerField('总耗时(ms)', default=0)
    user_inputs = models.JSONField('入参快照', default=dict, blank=True)
    final_result = models.JSONField('最终产出结果', default=dict, blank=True)
    step_logs = models.JSONField('步骤执行明细', default=list, blank=True)
    created_at = models.DateTimeField('执行时间', auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = '24_接口流运行日志表'
        verbose_name_plural = '24_接口流运行日志表'
        ordering = ['-id']
        indexes = [
            models.Index(fields=['tool', '-id']),
        ]

    @classmethod
    def prune_old_logs(cls, tool_id, keep=50):
        """按工具仅保留最近 keep 条运行日志"""
        old_ids = list(
            cls.objects.filter(tool_id=tool_id)
            .order_by('-id')
            .values_list('id', flat=True)[keep:]
        )
        if old_ids:
            cls.objects.filter(id__in=old_ids).delete()

    def __str__(self):
        return f"#{self.id} tool={self.tool_id} [{self.status}]"


# 业务巡检配置表 — 页面一级菜单数据源
class DB_LogBusiness(models.Model):
    name = models.CharField('业务名称', max_length=100, unique=True)
    code = models.CharField('业务标识', max_length=50, unique=True)
    sls_endpoint = models.CharField('SLS Endpoint', max_length=200, default='cn-hangzhou.log.aliyuncs.com')
    sls_project = models.CharField('SLS Project', max_length=100, blank=True, default='')
    sls_logstore = models.CharField('SLS Logstore', max_length=100, blank=True, default='')
    topic_exclude_prefixes = models.JSONField('排除Topic前缀', default=list, blank=True)
    topic_include_prefixes = models.JSONField('白名单Topic前缀', default=list, blank=True)
    extra_topic_filter = models.CharField('附加SLS检索子句', max_length=500, blank=True, default='')
    subject_envs = models.JSONField('URL环境过滤', default=list, blank=True)
    default_dev_owner = models.CharField('默认开发', max_length=50, blank=True, default='')
    default_qa_owner = models.CharField('默认测试', max_length=50, blank=True, default='')
    enabled_scopes = models.JSONField('巡检范围', default=list, blank=True)
    analysis_params = models.JSONField('窗口与阈值配置', default=dict, blank=True)
    tapd_workspace_id = models.CharField('TAPD工作区ID', max_length=50, blank=True, default='')
    tapd_iteration_id = models.CharField('默认TAPD迭代ID', max_length=50, blank=True, default='')
    tapd_iteration_name = models.CharField('默认TAPD迭代名称', max_length=100, blank=True, default='')
    wecom_group = models.CharField('企微群名/Webhook', max_length=200, blank=True, default='')
    dingtalk_webhook = models.CharField('钉钉群Webhook', max_length=300, blank=True, default='')
    dingtalk_secret = models.CharField('钉钉加签Secret', max_length=200, blank=True, default='')
    is_active = models.BooleanField('参与定时巡检', default=True)
    is_del = models.BooleanField('是否删除', default=False)
    sort = models.IntegerField('排序', default=0)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '31_日志巡检业务表'
        verbose_name_plural = '31_日志巡检业务表'
        ordering = ['sort', 'id']

    def __str__(self):
        return f"{self.name} ({self.code})"


# 巡检执行记录表
class DB_LogInspectionRun(models.Model):
    TRIGGER_CHOICES = [
        ('scheduled', '定时'),
        ('manual', '手动'),
    ]
    STATUS_CHOICES = [
        ('running', '运行中'),
        ('success', '成功'),
        ('partial', '部分成功'),
        ('failed', '失败'),
    ]

    business = models.ForeignKey(
        'DB_LogBusiness',
        verbose_name='所属业务',
        on_delete=models.CASCADE,
        related_name='inspection_runs',
    )
    trigger_type = models.CharField('触发方式', max_length=20, choices=TRIGGER_CHOICES, default='manual')
    triggered_by = models.CharField('触发人', max_length=50, blank=True, default='')
    status = models.CharField('执行状态', max_length=20, choices=STATUS_CHOICES, default='running', db_index=True)
    window_start = models.DateTimeField('主窗口开始')
    window_end = models.DateTimeField('主窗口结束')
    section_statuses = models.JSONField('各类型状态', default=dict, blank=True)
    timing = models.JSONField('阶段耗时', default=dict, blank=True)
    overview_data = models.JSONField('巡检概览数据', default=dict, blank=True)
    error_message = models.TextField('整体异常信息', blank=True, default='')
    started_at = models.DateTimeField('开始时间', auto_now_add=True, db_index=True)
    finished_at = models.DateTimeField('结束时间', null=True, blank=True)

    class Meta:
        verbose_name = '32_日志巡检执行记录表'
        verbose_name_plural = '32_日志巡检执行记录表'
        ordering = ['-id']
        indexes = [
            models.Index(fields=['business', '-id']),
        ]

    def __str__(self):
        return f"#{self.id} {self.business.name} [{self.status}]"


# 候选 Bug 表 — 中间区域卡片数据源
class DB_LogBugCandidate(models.Model):
    REVIEW_STATUS_CHOICES = [
        ('pending', '待处理'),
        ('submitted', '已提单'),
        ('ignored', '已忽略'),
    ]

    run = models.ForeignKey(
        'DB_LogInspectionRun',
        verbose_name='所属巡检批次',
        on_delete=models.CASCADE,
        related_name='candidates',
    )
    business = models.ForeignKey(
        'DB_LogBusiness',
        verbose_name='所属业务',
        on_delete=models.CASCADE,
        related_name='candidates',
    )
    scope_type = models.CharField('巡检类型', max_length=30, db_index=True)
    fingerprint = models.CharField('去重指纹', max_length=128, db_index=True)
    candidate_code = models.CharField('候选编号', max_length=50)
    priority = models.CharField('优先级', max_length=10, default='P2')
    title = models.CharField('标题', max_length=300)
    module_name = models.CharField('模块名', max_length=100, blank=True, default='')
    environment = models.CharField('环境', max_length=200, blank=True, default='')
    account = models.CharField('账号', max_length=200, blank=True, default='')
    problem = models.TextField('问题描述', blank=True, default='')
    expected = models.TextField('预期结果', blank=True, default='')
    actual = models.TextField('实际结果', blank=True, default='')
    code_location = models.CharField('代码位置摘要', max_length=300, blank=True, default='')
    log_samples = models.TextField('日志举例', blank=True, default='')
    code_paths = models.TextField('代码问题路径', blank=True, default='')
    log_evidence = models.JSONField('结构化SLS证据包', default=dict, blank=True)
    review_status = models.CharField(
        '审核状态',
        max_length=20,
        choices=REVIEW_STATUS_CHOICES,
        default='pending',
        db_index=True,
    )
    ignore_reason = models.CharField('忽略原因', max_length=300, blank=True, default='')
    tapd_bug_id = models.CharField('TAPD Bug ID', max_length=50, blank=True, default='')
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '33_日志巡检候选Bug表'
        verbose_name_plural = '33_日志巡检候选Bug表'
        ordering = ['id']
        indexes = [
            models.Index(fields=['run', 'scope_type', 'review_status']),
            models.Index(fields=['business', 'fingerprint']),
        ]

    def __str__(self):
        return f"{self.candidate_code} {self.title[:40]}"


# TAPD 提单审计表
class DB_LogTapdSubmitLog(models.Model):
    candidate = models.ForeignKey(
        'DB_LogBugCandidate',
        verbose_name='关联候选',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='submit_logs',
    )
    workspace_id = models.CharField('TAPD工作区', max_length=50, blank=True, default='')
    tapd_bug_id = models.CharField('TAPD Bug ID', max_length=50, blank=True, default='')
    submitted_by = models.CharField('提交人', max_length=50, blank=True, default='')
    request_fields = models.JSONField('提单字段快照', default=dict, blank=True)
    response_raw = models.JSONField('TAPD原始响应', default=dict, blank=True)
    is_success = models.BooleanField('是否成功', default=False)
    error_message = models.TextField('失败原因', blank=True, default='')
    created_at = models.DateTimeField('提交时间', auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = '34_日志巡检TAPD提单审计表'
        verbose_name_plural = '34_日志巡检TAPD提单审计表'
        ordering = ['-id']

    def __str__(self):
        return f"#{self.id} bug={self.tapd_bug_id or '-'} ok={self.is_success}"


# ==================== 4x 定时任务 ====================


# 定时任务配置表
class DB_ScheduledTask(models.Model):
    TASK_TYPE_CHOICES = [
        ('log_inspector', '日志巡检'),
        ('custom_script', '自定义脚本'),
    ]
    SCHEDULE_MODE_CHOICES = [
        ('interval', '固定间隔'),
        ('daily', '每天'),
        ('weekly', '每周'),
        ('cron', '自定义 Cron'),
    ]
    OVERLAP_POLICY_CHOICES = [
        ('skip', '上轮未完跳过'),
        ('allow', '允许触发'),
    ]
    STATUS_CHOICES = [
        ('pending', '待执行'),
        ('running', '执行中'),
        ('success', '成功'),
        ('partial', '部分完成'),
        ('failed', '失败'),
        ('skipped', '已跳过'),
    ]

    name = models.CharField('任务名称', max_length=100)
    task_type = models.CharField('任务类型', max_length=30, choices=TASK_TYPE_CHOICES, default='log_inspector', db_index=True)
    description = models.CharField('任务说明', max_length=300, blank=True, default='')
    schedule_mode = models.CharField('频率模式', max_length=20, choices=SCHEDULE_MODE_CHOICES, default='daily')
    schedule_config = models.JSONField('频率配置', default=dict, blank=True)
    task_params = models.JSONField('任务参数', default=dict, blank=True)
    overlap_policy = models.CharField('防重入策略', max_length=20, choices=OVERLAP_POLICY_CHOICES, default='skip')
    is_enabled = models.BooleanField('是否启用', default=True, db_index=True)
    next_run_at = models.DateTimeField('下次预计触发时间', null=True, blank=True, db_index=True)
    last_run_at = models.DateTimeField('上次实际触发时间', null=True, blank=True)
    last_status = models.CharField('上次执行状态', max_length=20, choices=STATUS_CHOICES, default='pending')
    is_del = models.BooleanField('是否删除', default=False)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '41_定时任务表'
        verbose_name_plural = '41_定时任务表'
        ordering = ['-id']

    def __str__(self):
        return f"#{self.id} {self.name} ({self.task_type})"


# 定时任务执行记录表
class DB_ScheduledTaskLog(models.Model):
    TRIGGER_CHOICES = [
        ('scheduled', '定时触发'),
        ('manual', '手动触发'),
    ]
    STATUS_CHOICES = [
        ('running', '执行中'),
        ('success', '成功'),
        ('partial', '部分完成'),
        ('failed', '失败'),
        ('skipped', '已跳过'),
    ]

    task = models.ForeignKey(
        'DB_ScheduledTask',
        verbose_name='所属定时任务',
        on_delete=models.CASCADE,
        related_name='run_logs',
    )
    trigger_type = models.CharField('触发方式', max_length=20, choices=TRIGGER_CHOICES, default='scheduled')
    status = models.CharField('执行状态', max_length=20, choices=STATUS_CHOICES, default='running', db_index=True)
    target_run_ids = models.JSONField('关联执行ID', default=dict, blank=True)
    summary = models.JSONField('执行摘要', default=dict, blank=True)
    message = models.TextField('执行说明/异常', blank=True, default='')
    started_at = models.DateTimeField('开始时间', auto_now_add=True, db_index=True)
    finished_at = models.DateTimeField('结束时间', null=True, blank=True)
    duration_seconds = models.FloatField('耗时(秒)', null=True, blank=True)

    class Meta:
        verbose_name = '42_定时任务执行记录表'
        verbose_name_plural = '42_定时任务执行记录表'
        ordering = ['-id']
        indexes = [
            models.Index(fields=['task', '-id']),
        ]

    def __str__(self):
        return f"#{self.id} task={self.task_id} [{self.status}]"
