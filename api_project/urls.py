"""
URL configuration for api_project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.shortcuts import render
from django.urls import path, re_path
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from api_app.api_test.apitest_views import *
from api_app.api_tools.tools_views import *
from api_app.views_token import token_single, token_user, token_batch
from api_app.api_flow.flow_views import (
    change_par,
    flow_globals_delete,
    flow_globals_list,
    flow_globals_save,
    flow_meta,
    flow_run,
    flow_step_add,
    flow_step_delete,
    flow_step_save,
    flow_step_variables,
    flow_steps_reorder,
    flow_tool_clone,
    flow_tool_create,
    flow_tool_delete,
    flow_tool_detail,
    flow_tool_save,
    flow_tools_list,
    legacy_request_tools_redirect,
    legacy_run_tools_redirect,
    legacy_set_tools_redirect,
    request_help,
)
from api_app.log_inspector.log_views import (
    log_business_delete,
    log_business_save,
    log_businesses,
    log_candidate_clear_submit,
    log_candidate_generate_curl,
    log_candidate_ignore,
    log_candidate_submit_tapd,
    log_candidates,
    log_run_detail,
    log_run_trigger,
    log_runs,
)
from api_app.scheduler.sched_views import (
    schedule_delete,
    schedule_list,
    schedule_logs,
    schedule_meta,
    schedule_preview,
    schedule_run_now,
    schedule_save,
    schedule_toggle,
    schedule_upload_script,
)


# 前端入口不缓存：构建产物文件名带哈希，入口若被浏览器缓存会一直加载旧版本脚本
@never_cache
@ensure_csrf_cookie
def spa_index(request):
    return render(request, 'index.html')

urlpatterns = [
    path('admin/', admin.site.urls),
    path('update_run_result/', update_run_result),
    path('get_top_menu/', get_top_menu),    # 顶部一级标签行
    path('get_second_tags/', get_second_tags),  # 左侧二级标签行
    path('get_grouped_test_items/', get_grouped_test_items),

    path('upload_case/', upload_case),  # 上传用例xlsx
    path('upload_script/', upload_script),  # 上传多接口脚本.py
    path('download_script/', download_script),  # 下载脚本文件
    path('download_resource/', download_resource),  # 下载固定资源（制作教程/用例模板）
    path('get_run_config/', get_run_config),    # 获取执行配置下拉数据
    path('get_test_accounts/', get_test_accounts),  # 获取角色映射（环境×角色→账号）
    path('update_test_accounts/', update_test_accounts),  # 保存角色映射（全量覆盖）
    path('execute_run/', execute_run),  # 执行测试（本地/Jenkins，由 run_mode 区分）
    path('get_test_item_detail/', get_test_item_detail),  # 获取测试项详情（编辑回填）
    path('get_interfaces/', get_interfaces),    # 获取接口列表（编辑下拉）
    path('get_interface_list/', get_interface_list),  # 接口列表页
    path('get_interface_detail/', get_interface_detail),  # 接口详情
    path('update_interface/', update_interface),  # 更新接口
    path('delete_interface/', delete_interface),  # 软删除接口
    path('get_run_result_list/', get_run_result_list),  # 测试结果列表页
    path('download_log/', download_log),  # 下载日志文件
    path('download_jenkins_log/', download_jenkins_log),  # 下载 Jenkins 归档日志（代理）
    path('update_test_item/', update_test_item),  # 更新测试项

    path('get_tools/', get_tools),  # 工具箱工具列表
    path('run_tool/', run_tool),  # 工具统一执行入口

    # 统一 Token 服务接口（单账号单端 / 单账号全端 / 多账号批量）
    path('api/token/single/', token_single),
    path('api/token/user/', token_user),
    path('api/token/batch/', token_batch),

    # api_flow（接口流 / 原数据工厂 - REST JSON API）
    path('api/flow/meta/', flow_meta),
    path('api/flow/tools/', flow_tools_list),
    path('api/flow/tools/create/', flow_tool_create),
    path('api/flow/tools/<int:tool_id>/', flow_tool_detail),
    path('api/flow/tools/<int:tool_id>/save/', flow_tool_save),
    path('api/flow/tools/<int:tool_id>/delete/', flow_tool_delete),
    path('api/flow/tools/<int:tool_id>/clone/', flow_tool_clone),
    path('api/flow/tools/<int:tool_id>/steps/add/', flow_step_add),
    path('api/flow/tools/<int:tool_id>/steps/reorder/', flow_steps_reorder),
    path('api/flow/steps/<int:step_id>/save/', flow_step_save),
    path('api/flow/steps/<int:step_id>/delete/', flow_step_delete),
    path('api/flow/steps/<int:step_id>/variables/', flow_step_variables),
    path('api/flow/run/', flow_run),
    path('api/flow/globals/', flow_globals_list),
    path('api/flow/globals/save/', flow_globals_save),
    path('api/flow/globals/delete/', flow_globals_delete),
    # 兼容旧入口重定向与示例回调 / 教程下载
    path('change_par/', change_par),
    path('request_help/', request_help),
    path('request_tools/', legacy_request_tools_redirect),
    re_path(r'^set_tools/(?P<id>\d+)/$', legacy_set_tools_redirect),
    re_path(r'^run_tools/(?P<id>\d+)/$', legacy_run_tools_redirect),

    # 日志巡检平台（log_inspector）
    path('api/log_inspector/businesses/', log_businesses),
    path('api/log_inspector/businesses/save/', log_business_save),
    path('api/log_inspector/businesses/delete/', log_business_delete),
    path('api/log_inspector/runs/', log_runs),
    path('api/log_inspector/runs/trigger/', log_run_trigger),
    path('api/log_inspector/runs/detail/', log_run_detail),
    path('api/log_inspector/candidates/', log_candidates),
    path('api/log_inspector/candidates/ignore/', log_candidate_ignore),
    path('api/log_inspector/candidates/submit_tapd/', log_candidate_submit_tapd),
    path('api/log_inspector/candidates/clear_submit/', log_candidate_clear_submit),
    path('api/log_inspector/candidates/generate_curl/', log_candidate_generate_curl),

    # 定时任务中心（scheduler）
    path('api/schedules/meta/', schedule_meta),
    path('api/schedules/list/', schedule_list),
    path('api/schedules/save/', schedule_save),
    path('api/schedules/toggle/', schedule_toggle),
    path('api/schedules/delete/', schedule_delete),
    path('api/schedules/preview/', schedule_preview),
    path('api/schedules/run_now/', schedule_run_now),
    path('api/schedules/logs/', schedule_logs),
    path('api/schedules/upload_script/', schedule_upload_script),

    re_path(r'^.*$', spa_index),  # Vue 前端路由兜底
]
