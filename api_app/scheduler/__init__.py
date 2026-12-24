# -*- coding: utf-8 -*-
"""定时任务中心包（内置轻量后台轮询调度，支持日志巡检与自定义脚本定时执行）。

模块清单：
- sched_views.py     : 定时任务 HTTP 接口（CRUD、启停、时间预览、立即执行、记录、脚本上传）
- sched_cron.py      : 纯 Python 频率校验、中文描述与下次/未来 5 次北京时间计算
- sched_executors.py : 任务执行器注册表（log_inspector 巡检、custom_script 子进程执行）
- sched_engine.py    : 10 秒轮询守护线程、DB 原子抢占、防重入与超时释放
- tests/             : 定时任务单元测试套件
"""
