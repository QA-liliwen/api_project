# -*- coding: utf-8 -*-
"""自动化测试平台包（单接口用例 / 多接口脚本，支持本地与 Jenkins 执行）。

模块清单：
- apitest_views.py          : 自动化测试 HTTP 视图（标签/接口/测试项/执行/回调/日志）
- apitest_executor.py       : 总执行调度 dispatch_run（拉 Token、拼请求头、分流执行）
- apitest_token_fetcher.py  : 批量 Token 获取封装（底层走 tools_token_service）
- apitest_local_single.py   : 单接口本地 pytest 启动器
- apitest_local_custom.py   : 多接口脚本本地运行目录准备与 pytest 启动器
- apitest_jenkins_single.py : 单接口 Jenkins zip 打包与远程触发构建
- apitest_jenkins_custom.py : 多接口脚本 Jenkins zip 打包与触发
- apitest_run_request.py    : 单接口 pytest 执行核心与响应断言
- apitest_sql_assert.py     : sql: 断言解析与 MySQL 查询执行器
- apitest_log_config.py     : pytest 业务日志格式与落盘路径配置
- conftest.py               : pytest 钩子（前置日志写入与结果回填平台，须保留原名）
"""
