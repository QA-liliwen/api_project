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
