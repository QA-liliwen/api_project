from django.contrib import admin
from .models import *

admin.site.register(DB_Interface)
admin.site.register(DB_TestItem)
admin.site.register(DB_FirstTag)
admin.site.register(DB_SecondTag)
admin.site.register(DB_Domain)
admin.site.register(DB_Env)
admin.site.register(DB_HeaderTemplate)
admin.site.register(DB_TestAccount)

@admin.register(DB_run_result)
class DBRunResultAdmin(admin.ModelAdmin):
    list_display = ('id', 'test_items', 'description', 'started_at', 'finished_at', 'status', 'total', 'passed', 'failed')


@admin.register(DB_Tool)
class DBToolAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'tool_key', 'category', 'sort', 'is_del')
    list_editable = ('sort', 'is_del')
    list_filter = ('category', 'is_del')


@admin.register(DB_SqlEnv)
class DBSqlEnvAdmin(admin.ModelAdmin):
    list_display = ('id', 'env_name', 'host', 'port', 'user', 'is_del')
    list_editable = ('is_del',)


@admin.register(DB_request_tools)
class DBRequestToolsAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'category', 'is_del', 'updated_at')
    list_editable = ('category', 'is_del')
    list_filter = ('category', 'is_del')
    search_fields = ('name', 'des')


@admin.register(DB_request_steps)
class DBRequestStepsAdmin(admin.ModelAdmin):
    list_display = ('id', 'tool', 'order', 'name', 'request_method', 'ifdo', 'request_group')
    list_filter = ('tool', 'ifdo', 'request_method')
    search_fields = ('name', 'request_url')


@admin.register(DB_request_PAR)
class DBRequestParAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'code', 'description', 'updated_at')
    search_fields = ('name', 'description')


@admin.register(DB_request_run_log)
class DBRequestRunLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'tool', 'domain_name', 'env_name', 'status', 'duration_ms', 'created_at')
    list_filter = ('tool', 'status', 'env_name')
    readonly_fields = ('created_at',)


@admin.register(DB_LogBusiness)
class DBLogBusinessAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'name', 'code', 'sls_project', 'sls_logstore',
        'default_dev_owner', 'default_qa_owner', 'tapd_workspace_id',
        'is_active', 'is_del', 'sort',
    )
    list_editable = ('is_active', 'is_del', 'sort')
    list_filter = ('is_active', 'is_del', 'sls_project')
    search_fields = ('name', 'code', 'sls_project', 'sls_logstore', 'default_dev_owner', 'default_qa_owner')


@admin.register(DB_LogInspectionRun)
class DBLogInspectionRunAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'business', 'trigger_type', 'triggered_by',
        'status', 'window_start', 'window_end', 'started_at', 'finished_at',
    )
    list_filter = ('business', 'trigger_type', 'status')
    search_fields = ('business__name', 'triggered_by', 'error_message')
    readonly_fields = ('started_at',)


@admin.register(DB_LogBugCandidate)
class DBLogBugCandidateAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'candidate_code', 'business', 'run', 'scope_type',
        'priority', 'title', 'review_status', 'tapd_bug_id', 'updated_at',
    )
    list_filter = ('business', 'scope_type', 'priority', 'review_status')
    search_fields = ('candidate_code', 'title', 'fingerprint', 'tapd_bug_id', 'module_name')
    readonly_fields = ('updated_at',)


@admin.register(DB_LogTapdSubmitLog)
class DBLogTapdSubmitLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'candidate', 'workspace_id', 'tapd_bug_id', 'submitted_by', 'is_success', 'created_at')
    list_filter = ('is_success', 'workspace_id')
    search_fields = ('tapd_bug_id', 'submitted_by', 'error_message')
    readonly_fields = ('created_at',)


@admin.register(DB_ScheduledTask)
class DBScheduledTaskAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'task_type', 'schedule_mode', 'is_enabled', 'last_status', 'last_run_at', 'next_run_at', 'is_del')
    list_editable = ('is_enabled', 'is_del')
    list_filter = ('task_type', 'schedule_mode', 'is_enabled', 'last_status', 'is_del')
    search_fields = ('name', 'description')


@admin.register(DB_ScheduledTaskLog)
class DBScheduledTaskLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'task', 'trigger_type', 'status', 'duration_seconds', 'started_at', 'finished_at')
    list_filter = ('trigger_type', 'status')
    search_fields = ('task__name', 'message')
    readonly_fields = ('started_at',)
