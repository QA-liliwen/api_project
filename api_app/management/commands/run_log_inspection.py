# -*- coding: utf-8 -*-
"""定时/手动命令行巡检入口：
python manage.py run_log_inspection [--business exam_all] [--days 7] [--triggered-by cron]
"""
from django.core.management.base import BaseCommand, CommandError

from api_app.log_inspector.log_runner import InspectionAlreadyRunningError, run_business_inspection
from api_app.models import DB_LogBusiness


class Command(BaseCommand):
    help = "执行日志巡检（默认执行全部已启用业务，可通过 --business 指定单个业务 code）"

    def add_arguments(self, parser):
        parser.add_argument(
            "--business",
            dest="business_code",
            default="",
            help="指定单个业务 code（如 exam_all）；不传则执行所有 is_active=True 且未删除的业务",
        )
        parser.add_argument(
            "--days",
            dest="window_days",
            type=int,
            default=None,
            help="覆盖默认巡检主窗口天数（如 7）",
        )
        parser.add_argument(
            "--triggered-by",
            dest="triggered_by",
            default="cron",
            help="触发人标识（默认 cron）",
        )
        parser.add_argument(
            "--trigger-type",
            dest="trigger_type",
            choices=["scheduled", "manual"],
            default="scheduled",
            help="触发方式（默认 scheduled）",
        )
        parser.add_argument(
            "--notify-wecom",
            dest="notify_wecom",
            action="store_true",
            default=False,
            help="显式开启企微推送（trigger_type=scheduled 时默认开启）",
        )
        parser.add_argument(
            "--notify-dingtalk",
            dest="notify_dingtalk",
            action="store_true",
            default=False,
            help="显式开启钉钉推送（trigger_type=scheduled 时默认开启）",
        )

    def handle(self, *args, **options):
        code = (options.get("business_code") or "").strip()
        window_days = options.get("window_days")
        triggered_by = options.get("triggered_by") or "cron"
        trigger_type = options.get("trigger_type") or "scheduled"

        qs = DB_LogBusiness.objects.filter(is_del=False)
        if code:
            qs = qs.filter(code=code)
            if not qs.exists():
                raise CommandError(f"未找到业务 code={code!r}（或已软删除）")
        else:
            qs = qs.filter(is_active=True)

        businesses = list(qs.order_by("sort", "id"))
        if not businesses:
            self.stdout.write(self.style.WARNING("当前没有可执行的日志巡检业务。"))
            return

        for biz in businesses:
            self.stdout.write(f"开始巡检业务：{biz.name} ({biz.code}) ...")
            try:
                run = run_business_inspection(
                    biz,
                    trigger_type=trigger_type,
                    triggered_by=triggered_by,
                    window_days=window_days,
                    notify_wecom=(trigger_type == "scheduled" or bool(options.get("notify_wecom"))),
                    notify_dingtalk=(trigger_type == "scheduled" or bool(options.get("notify_dingtalk"))),
                )
            except InspectionAlreadyRunningError as exc:
                self.stderr.write(self.style.WARNING(f"  跳过：{exc}"))
                continue

            total_cands = run.candidates.count()
            elapsed = (run.timing or {}).get("total_elapsed_s", 0)
            style = self.style.SUCCESS if run.status == "success" else self.style.WARNING
            self.stdout.write(
                style(
                    f"  完成：run_id={run.id} status={run.status} "
                    f"candidates={total_cands} elapsed={elapsed}s"
                )
            )
            if run.error_message:
                self.stderr.write(f"  错误信息：{run.error_message[:300]}")
