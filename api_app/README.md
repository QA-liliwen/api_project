# `api_app` 后端代码结构索引

本目录按平台业务域拆分为 5 个子包，所有业务模块文件统一采用 **`分类_干什么.py`** 命名规范（Django/pytest 框架约定文件如 `models.py`、`admin.py`、`apps.py`、`conftest.py` 保留原名）。

---

## 一、根目录 `api_app/`（Django 核心与对外公共入口）

| 文件 | 职责 |
| --- | --- |
| `models.py` | 全项目数据模型定义（`0x` 公共、`1x` 自动化测试、`2x` 接口流、`3x` 日志巡检、`4x` 定时任务） |
| `admin.py` | Django Admin 后台模型注册与列表配置 |
| `apps.py` | Django App 配置（`ready()` 启动内置定时任务调度线程） |
| `views_token.py` | 对外统一 Token 服务 HTTP 接口（`/api/token/user\|batch/`，底层调用 `api_tools/tools_token_service.py`） |

---

## 二、`api_test/`（自动化测试平台 · 前缀 `apitest_`）

| 文件 | 职责 |
| --- | --- |
| `apitest_views.py` | 自动化测试 HTTP 接口（标签/接口/测试项 CRUD、用例/脚本上传、触发执行、结果回调、日志下载） |
| `apitest_executor.py` | 总执行调度 `dispatch_run()`（拉 Token、组装请求头、按单/多接口分流至本地或 Jenkins） |
| `apitest_token_fetcher.py` | 自动化测试批量 Token 获取兼容封装（底层统一走 `tools_token_service`） |
| `apitest_local_single.py` | 单接口用例本地 pytest 子进程启动器 |
| `apitest_local_custom.py` | 多接口脚本本地独立运行目录准备与 pytest 启动器 |
| `apitest_jenkins_single.py` | 单接口用例 Jenkins zip 打包（`pack_test_bundle`）与远程构建触发 |
| `apitest_jenkins_custom.py` | 多接口脚本 Jenkins zip 打包（`pack_custom_bundle`）与触发入口 |
| `apitest_run_request.py` | 单接口 pytest 核心执行脚本与响应/状态码/路径断言 |
| `apitest_sql_assert.py` | `sql:` 断言语法解析与 MySQL 查询断言执行器 |
| `apitest_log_config.py` | pytest 业务日志格式与落盘路径配置 |
| `conftest.py` | pytest 生命周期钩子（前置信息写日志、结束汇总回调 `/update_run_result/`，须保留原名） |

---

## 三、`api_flow/`（接口流平台 · 前缀 `flow_`）

| 文件 | 职责 |
| --- | --- |
| `flow_views.py` | 接口流全部 REST 接口（工具/步骤/全局变量 CRUD、运行执行、兼容跳转、教程下载） |
| `flow_build.py` | 接口流步骤顺序执行引擎（发请求、重试、循环、延迟、变量提取与断言） |
| `flow_helpers.py` | 全局变量组装、`#变量#` 替换、账号自动注 Token 与 JSONPath/正则提取辅助 |

---

## 四、`api_tools/`（工具集合与公共鉴权底层 · 前缀 `tools_`）

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 显式导入各小工具触发注册，并提供 `dispatch_tool()` 分发函数 |
| `tools_views.py` | 工具集合统一 HTTP 入口（`/get_tools/`、`/run_tool/`） |
| `tools_base.py` | 工具注册装饰器 `@register_tool`、参数校验辅助与 `ToolError` |
| `tools_auth_client.py` | **公共底层**：DIM 临时密码申请与本地缓存、OSS/App 登录及托管跨身份 switch 客户端 |
| `tools_token_service.py` | **公共底层**：统一 Token 服务核心逻辑（被 `views_token`、`api_flow`、`api_test` 共用） |
| `tools_server_env_map.py` | 各环境 `serverId -> 站点环境段`（如 `1201 -> vs2`）映射表 |
| `tools_user_info.py` | 用户信息合集工具（查账号多校区、切校区、校长/老师/学生示例角色 Token） |
| `tools_json_format.py` | JSON 格式化 / 压缩 / 转义 / 去转义 |
| `tools_json_diff.py` | 新旧 JSON 差异比对 |
| `tools_jsonpath_extract.py` | JSONPath / 斜杠路径提取测试 |
| `tools_regex_check.py` | 正则表达式匹配检查 |
| `tools_timestamp_convert.py` | 时间戳 ↔ 日期字符串互转 |

---

## 五、`log_inspector/` + `management/`（日志巡检平台 · 前缀 `log_` / `analyzer_`）

| 文件 | 职责 |
| --- | --- |
| `log_views.py` | 日志巡检全部 HTTP 接口（业务配置、批次触发/查询、候选审核/忽略、TAPD 提单/删记录、生成 cURL） |
| `log_defaults.py` | 默认配置常量（SLS Endpoint、排除前缀、学科列表、TAPD 测试人员/处理人选项） |
| `log_sls_client.py` | 阿里云 SLS 客户端（`.env` 凭证读取、SQL 翻页、并发二分切片、`traceId` 批量拉原始日志） |
| `log_sanitize.py` | 手机号与 Token / JWT / 密钥二次脱敏工具 |
| `log_runner.py` | 巡检编排引擎（防重入锁、遍历分析器、批量补全 cURL、落库与触发企微/钉钉推送） |
| `log_tapd_service.py` | TAPD 提单服务（按测试人员切 Token、短迭代 ID 自动补全、审计落库） |
| `log_wecom_service.py` | 企业微信群机器人巡检摘要 Markdown 构造（北京时间）与推送 |
| `log_dingtalk_service.py` | 钉钉群机器人巡检摘要 Markdown 构造（北京时间）与推送（支持关键词与可选加签） |
| `analyzers/analyzer_base.py` | 分析器基类、注册表、稳定指纹、`log_evidence` 与 `build_sample_curl` 构造 |
| `analyzers/analyzer_error_api.py` | 报错接口 Top 10 分析器（`error`） |
| `analyzers/analyzer_timeout_api.py` | 超时接口 Top 10 分析器（`timeout`） |
| `analyzers/analyzer_open_error.py` | 习题打开异常上报分析器（`open_error`） |
| `analyzers/analyzer_phone_security.py` | 日志明文手机号安全扫描分析器（`phone_security`） |
| `analyzers/analyzer_token_surge.py` | 单 Token 请求激增检测分析器（`token_surge`） |
| `tests/` | 日志巡检 5 份单元测试套件 |
| `management/commands/run_log_inspection.py` | Django 命令行巡检入口（`python manage.py run_log_inspection`） |

---

## 六、`scheduler/`（定时任务中心 · 前缀 `sched_`）

| 文件 | 职责 |
| --- | --- |
| `sched_views.py` | 定时任务全部 HTTP 接口（元数据、CRUD、启停、时间预览、立即执行、执行记录、自定义脚本上传） |
| `sched_cron.py` | 纯 Python 频率校验、中文描述与下次/未来 5 次北京时间计算（固定间隔/每天/每周/5位 Cron） |
| `sched_executors.py` | 执行器注册表（`log_inspector` 巡检执行、`custom_script` 子进程跑 `.py/.bat/.cmd/.ps1`） |
| `sched_engine.py` | 内置 10 秒轮询守护线程、DB 原子抢占、防重入与超时释放 |
| `tests/test_scheduler.py` | 定时任务全链路单元测试 |

---

## 七、数据与非代码目录

| 目录 | 说明 |
| --- | --- |
| `migrations/` | Django 数据库结构迁移记录 |
| `data/` | 使用文档（`Jenkins配置.md`、`单接口用例制作教程.md`）及运行时生成文件（`logs/`、`xlsx/`、`single_cases/`、`custom_scripts/`、`custom_runs/`、`custom_var/`、`schedule_scripts/`、`temp/`） |
| `templates/api_flow/DataFactory.docx` | 接口流使用教程下载文档（供 `/request_help/` 返回） |
