# -*- coding: utf-8 -*-
"""纯 Python 定时频率校验、中文描述与下次触发时间计算（零外部依赖，默认东八区本地时间）。"""
import calendar
from datetime import datetime, timedelta
import re

from django.utils import timezone

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_WEEKDAY_LABELS = {
    1: "周一",
    2: "周二",
    3: "周三",
    4: "周四",
    5: "周五",
    6: "周六",
    7: "周日",
}


def _to_local_aware(dt=None):
    base = dt if dt is not None else timezone.now()
    if timezone.is_naive(base):
        base = timezone.make_aware(base, timezone.get_current_timezone())
    return timezone.localtime(base)


def _parse_hhmm(value):
    text = str(value or "").strip()
    m = _TIME_RE.match(text)
    if not m:
        raise ValueError(f"时间格式不正确：{text!r}，应为 HH:MM（如 09:30）")
    return int(m.group(1)), int(m.group(2)), f"{m.group(1)}:{m.group(2)}"


def _parse_cron_field(expr, min_val, max_val, *, is_dow=False):
    text = str(expr or "").strip()
    if not text:
        raise ValueError("Cron 字段不能为空")
    values = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"Cron 字段语法错误：{expr!r}")
        if "/" in part:
            pieces = part.split("/")
            if len(pieces) != 2 or not pieces[1].isdigit() or int(pieces[1]) <= 0:
                raise ValueError(f"Cron 步长非法：{part!r}")
            step = int(pieces[1])
            range_part = pieces[0]
        else:
            step = 1
            range_part = part

        if range_part == "*":
            start, end = min_val, max_val
        elif "-" in range_part:
            bounds = range_part.split("-")
            if len(bounds) != 2 or not bounds[0].isdigit() or not bounds[1].isdigit():
                raise ValueError(f"Cron 范围非法：{part!r}")
            start, end = int(bounds[0]), int(bounds[1])
            if start > end:
                raise ValueError(f"Cron 范围起点大于终点：{part!r}")
        elif range_part.isdigit():
            start = int(range_part)
            end = max_val if "/" in part else start
        else:
            raise ValueError(f"Cron 表达式不支持的写法：{part!r}")

        if start < min_val or end > max_val:
            raise ValueError(f"Cron 取值越界：{part!r}（允许 {min_val}~{max_val}）")

        for v in range(start, end + 1, step):
            if is_dow and v == 7:
                values.add(0)
            else:
                values.add(v)
    if not values:
        raise ValueError(f"Cron 字段未匹配任何值：{expr!r}")
    return sorted(values)


def parse_cron_expression(expr):
    """解析标准 5 位 Cron（分 时 日 月 周，周支持 0/7=周日, 1=周一..6=周六）。"""
    parts = str(expr or "").strip().split()
    if len(parts) != 5:
        raise ValueError("Cron 表达式必须为标准 5 位（分 时 日 月 周），例如：*/30 9-21 * * 1-5")
    minutes = _parse_cron_field(parts[0], 0, 59)
    hours = _parse_cron_field(parts[1], 0, 23)
    doms = _parse_cron_field(parts[2], 1, 31)
    months = _parse_cron_field(parts[3], 1, 12)
    dows = _parse_cron_field(parts[4], 0, 7, is_dow=True)
    return {
        "minutes": minutes,
        "hours": hours,
        "doms": set(doms),
        "months": months,
        "dows": set(dows),
        "dom_wild": parts[2] == "*",
        "dow_wild": parts[4] == "*",
    }


def normalize_schedule(schedule_mode, schedule_config):
    """校验并规范化频率配置，返回 (mode, normalized_config)。"""
    mode = str(schedule_mode or "").strip()
    cfg = schedule_config if isinstance(schedule_config, dict) else {}

    if mode == "interval":
        try:
            every = int(cfg.get("every") or 0)
        except (TypeError, ValueError):
            raise ValueError("间隔数值必须为正整数")
        unit = str(cfg.get("unit") or "minutes").strip()
        if unit not in ("minutes", "hours"):
            raise ValueError("间隔单位仅支持 minutes 或 hours")
        if every < 1:
            raise ValueError("间隔数值必须大于等于 1")
        if unit == "minutes" and every > 10080:
            raise ValueError("分钟间隔不能超过 10080（7天）")
        if unit == "hours" and every > 168:
            raise ValueError("小时间隔不能超过 168（7天）")
        return mode, {"every": every, "unit": unit}

    if mode == "daily":
        raw_times = cfg.get("times")
        if not raw_times and cfg.get("time"):
            raw_times = [cfg.get("time")]
        if not isinstance(raw_times, list) or not raw_times:
            raise ValueError("每天模式至少需要配置 1 个触发时间点")
        normalized = sorted({_parse_hhmm(t)[2] for t in raw_times if str(t or "").strip()})
        if not normalized:
            raise ValueError("每天模式至少需要配置 1 个合法时间点")
        return mode, {"times": normalized}

    if mode == "weekly":
        raw_days = cfg.get("days")
        if not isinstance(raw_days, list) or not raw_days:
            raise ValueError("每周模式请至少勾选 1 个星期")
        days = []
        for d in raw_days:
            try:
                iv = int(d)
            except (TypeError, ValueError):
                raise ValueError(f"星期值非法：{d!r}")
            if iv < 1 or iv > 7:
                raise ValueError("星期值必须在 1（周一）到 7（周日）之间")
            days.append(iv)
        days = sorted(set(days))
        _h, _m, hhmm = _parse_hhmm(cfg.get("time") or "09:00")
        return mode, {"days": days, "time": hhmm}

    if mode == "cron":
        expr = " ".join(str(cfg.get("expr") or "").strip().split())
        parse_cron_expression(expr)
        return mode, {"expr": expr}

    raise ValueError(f"不支持的频率模式：{mode!r}")


def describe_schedule(schedule_mode, schedule_config):
    """生成前端展示用的中文可读频率描述。"""
    try:
        mode, cfg = normalize_schedule(schedule_mode, schedule_config)
    except ValueError:
        return "频率配置无效"

    if mode == "interval":
        unit_label = "分钟" if cfg["unit"] == "minutes" else "小时"
        return f"每隔 {cfg['every']} {unit_label}"
    if mode == "daily":
        return f"每天 {', '.join(cfg['times'])}"
    if mode == "weekly":
        days = cfg["days"]
        if days == [1, 2, 3, 4, 5]:
            day_text = "工作日（周一至周五）"
        elif days == [1, 2, 3, 4, 5, 6, 7]:
            day_text = "每天"
        elif days == [6, 7]:
            day_text = "周末（周六、周日）"
        else:
            day_text = "、".join(_WEEKDAY_LABELS[d] for d in days)
        return f"每{day_text} {cfg['time']}"
    if mode == "cron":
        return f"Cron：{cfg['expr']}"
    return mode


def _next_cron_time(parsed, after_local):
    """查找严格晚于 after_local 的下一个满足 5 位 Cron 的本地时间（上限向后扫 4 年）。"""
    cur = (after_local + timedelta(minutes=1)).replace(second=0, microsecond=0)
    limit_year = cur.year + 4
    months = parsed["months"]
    hours = parsed["hours"]
    minutes = parsed["minutes"]
    doms = parsed["doms"]
    dows = parsed["dows"]
    dom_wild = parsed["dom_wild"]
    dow_wild = parsed["dow_wild"]

    def _day_matches(dt_obj):
        # Python weekday(): Mon=0..Sun=6 -> cron dow: Sun=0, Mon=1..Sat=6
        cron_dow = (dt_obj.weekday() + 1) % 7
        dom_ok = dt_obj.day in doms
        dow_ok = cron_dow in dows
        if dom_wild and dow_wild:
            return True
        if dom_wild:
            return dow_ok
        if dow_wild:
            return dom_ok
        return dom_ok or dow_ok

    while cur.year <= limit_year:
        if cur.month not in months:
            next_months = [m for m in months if m > cur.month]
            if next_months:
                cur = cur.replace(month=next_months[0], day=1, hour=0, minute=0)
            else:
                cur = cur.replace(year=cur.year + 1, month=months[0], day=1, hour=0, minute=0)
            continue

        if not _day_matches(cur):
            cur = (cur + timedelta(days=1)).replace(hour=0, minute=0)
            continue

        if cur.hour not in hours:
            next_hours = [h for h in hours if h > cur.hour]
            if next_hours:
                cur = cur.replace(hour=next_hours[0], minute=0)
            else:
                cur = (cur + timedelta(days=1)).replace(hour=0, minute=0)
            continue

        if cur.minute not in minutes:
            next_mins = [m for m in minutes if m > cur.minute]
            if next_mins:
                cur = cur.replace(minute=next_mins[0])
            else:
                cur = (cur + timedelta(hours=1)).replace(minute=0)
            continue

        return cur

    raise ValueError("该 Cron 表达式在未来 4 年内没有可匹配的触发时间")


def compute_next_run(schedule_mode, schedule_config, after=None):
    """计算严格晚于 after 的下一次触发时间（timezone-aware）。"""
    mode, cfg = normalize_schedule(schedule_mode, schedule_config)
    base = _to_local_aware(after)

    if mode == "interval":
        delta = timedelta(minutes=cfg["every"]) if cfg["unit"] == "minutes" else timedelta(hours=cfg["every"])
        return (base + delta).replace(second=0, microsecond=0)

    if mode == "daily":
        candidates = []
        for t in cfg["times"]:
            h, m, _ = _parse_hhmm(t)
            dt = base.replace(hour=h, minute=m, second=0, microsecond=0)
            if dt <= base:
                dt = dt + timedelta(days=1)
            candidates.append(dt)
        return min(candidates)

    if mode == "weekly":
        h, m, _ = _parse_hhmm(cfg["time"])
        days_set = set(cfg["days"])
        for offset in range(0, 8):
            day_dt = (base + timedelta(days=offset)).replace(hour=h, minute=m, second=0, microsecond=0)
            iso_dow = day_dt.isoweekday()  # 1=Mon .. 7=Sun
            if iso_dow in days_set and day_dt > base:
                return day_dt
        raise ValueError("无法计算每周模式的下次触发时间")

    if mode == "cron":
        parsed = parse_cron_expression(cfg["expr"])
        return _next_cron_time(parsed, base)

    raise ValueError(f"不支持的频率模式：{mode!r}")


def preview_next_runs(schedule_mode, schedule_config, count=5, after=None):
    """返回未来 count 次预计触发时间（本地时间字符串列表）。"""
    mode, cfg = normalize_schedule(schedule_mode, schedule_config)
    cursor = _to_local_aware(after)
    results = []
    for _ in range(max(1, min(20, int(count or 5)))):
        nxt = compute_next_run(mode, cfg, after=cursor)
        results.append(timezone.localtime(nxt).strftime("%Y-%m-%d %H:%M"))
        cursor = nxt
    return results
