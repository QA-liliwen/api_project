# -*- coding: utf-8 -*-
"""日志巡检平台包（阿里云 SLS 自动巡检、候选 Bug 聚合、TAPD 提单与企微/钉钉推送）。

模块清单：
- log_views.py           : 日志巡检 HTTP 接口（业务/批次/候选/忽略/TAPD 提单/删记录/生成 cURL）
- log_defaults.py        : 默认配置常量（SLS Endpoint、学科环境、TAPD 人员下拉选项）
- log_sls_client.py      : 阿里云 SLS 客户端（凭证读取、SQL 翻页、并发切片、traceId 拉原日志）
- log_sanitize.py        : 手机号与 Token/JWT/密钥二次脱敏工具
- log_runner.py          : 巡检编排引擎（防重入锁、遍历分析器、批量补全 cURL、落库与推送）
- log_tapd_service.py    : TAPD 提单客户端（按测试人员切 Token、短迭代 ID 补全、审计日志）
- log_wecom_service.py   : 企业微信群机器人巡检摘要 Markdown 构造与推送
- log_dingtalk_service.py: 钉钉群机器人巡检摘要 Markdown 构造与推送（支持关键词与可选加签）
- analyzers/             : 5 个可插拔 SLS 分析器插件子包
- tests/                 : 日志巡检单元测试套件
"""
