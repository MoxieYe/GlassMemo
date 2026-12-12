from __future__ import annotations

import calendar
from datetime import datetime, time, timedelta

from .i18n import t


def _add_months(value: datetime, months: int) -> datetime:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def next_occurrence(base: datetime, repeat: str, now: datetime | None = None) -> datetime | None:
    now = now or datetime.now()
    if repeat in ("none", "", None):
        return base
    if repeat == "daily":
        days = (now.date() - base.date()).days
        candidate = base + timedelta(days=max(0, days))
        return candidate if candidate > now else candidate + timedelta(days=1)
    if repeat == "weekly":
        days = (now.date() - base.date()).days
        steps = max(0, days // 7)
        candidate = base + timedelta(weeks=steps)
        return candidate if candidate > now else candidate + timedelta(weeks=1)
    if repeat == "weekdays":
        candidate = base
        # 基准日若落在周末（例如周末创建的工作日提醒），先顺延到下一个工作日；
        # 只在 candidate <= now 时跳周末会漏掉“未来基准日本身就是周末”的情况。
        if candidate.weekday() >= 5:
            candidate += timedelta(days=7 - candidate.weekday())
        guard = 0
        while candidate <= now and guard < 3000:
            candidate += timedelta(days=1)
            while candidate.weekday() >= 5:
                candidate += timedelta(days=1)
            guard += 1
        return candidate
    if repeat == "monthly":
        months = (now.year - base.year) * 12 + (now.month - base.month)
        candidate = _add_months(base, max(0, months))
        while candidate <= now and months < 4000:
            months += 1
            candidate = _add_months(base, months)
        return candidate
    if repeat == "yearly":
        years = now.year - base.year
        candidate = _add_months(base, 12 * max(0, years))
        while candidate <= now and years < 4000:
            years += 1
            candidate = _add_months(base, 12 * years)
        return candidate
    if repeat == "month_end":
        # 每月最后一天：沿用基准时间的时分，逐月推进到月末
        candidate = _end_of_month(base)
        while candidate <= now:
            year, month = (candidate.year + 1, 1) if candidate.month == 12 else (candidate.year, candidate.month + 1)
            candidate = _end_of_month(base.replace(year=year, month=month, day=1))
        return candidate
    # 自定义间隔："day:3" / "week:2" / "month:6" / "year:2"
    unit, _, amount = str(repeat).partition(":")
    if unit in ("day", "week", "month", "year") and amount.isdigit() and int(amount) > 0:
        step = int(amount)
        if unit == "day":
            days = (now.date() - base.date()).days
            candidate = base + timedelta(days=max(0, days // step * step))
            while candidate <= now:
                candidate += timedelta(days=step)
            return candidate
        if unit == "week":
            days = (now.date() - base.date()).days
            candidate = base + timedelta(weeks=max(0, days // (7 * step)) * step)
            while candidate <= now:
                candidate += timedelta(weeks=step)
            return candidate
        months_total = (now.year - base.year) * 12 + (now.month - base.month)
        steps = max(0, months_total // step)
        candidate = _add_months(base, steps * step)
        guard = 0
        while candidate <= now and guard < 4000:
            steps += 1
            guard += 1
            candidate = _add_months(base, steps * step)
        return candidate
    return base


def _end_of_month(value: datetime) -> datetime:
    """该月最后一天的同一时刻。"""
    last = calendar.monthrange(value.year, value.month)[1]
    return value.replace(day=last)


def parse_hhmm(value: str) -> time:
    try:
        hour, minute = str(value).split(":")
        return time(int(hour), int(minute))
    except (ValueError, AttributeError):
        return time(0, 0)


def in_do_not_disturb(now: datetime, start: str, end: str) -> bool:
    begin = parse_hhmm(start)
    finish = parse_hhmm(end)
    current = now.time()
    if begin <= finish:
        return begin <= current < finish
    return current >= begin or current < finish


def humanize_delta(target: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now()
    delta = target - now
    seconds = int(delta.total_seconds())
    if seconds < 0:
        return t("已过")
    if seconds < 60:
        return t("{n}秒后", n=seconds)
    total_minutes = seconds // 60
    if total_minutes < 60:
        return t("{n}分钟后", n=total_minutes)
    hours, minutes = divmod(total_minutes, 60)
    if hours < 24:
        return t("{h}小时{m}分后", h=hours, m=minutes) if minutes else t("{h}小时后", h=hours)
    days = hours // 24
    if days <= 7:
        return t("{n}天后", n=days)
    return target.strftime("%m-%d")


def short_delta(target: datetime, now: datetime | None = None) -> str:
    """紧凑倒计时（23时 / 54分 / 2天），给便签窄标题栏用。"""
    now = now or datetime.now()
    seconds = int((target - now).total_seconds())
    if seconds < 0:
        return t("已过")
    if seconds < 60:
        return t("{n}秒", n=seconds)
    minutes = seconds // 60
    if minutes < 60:
        return t("{n}分", n=minutes)
    hours = minutes // 60
    if hours < 24:
        return t("{h}时", h=hours)
    days = hours // 24
    if days <= 7:
        return t("{n}天", n=days)
    return target.strftime("%m-%d")
