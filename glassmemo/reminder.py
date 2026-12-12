from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QObject, QTimer, Signal

from .config import CONFIG
from .constants import REPEAT_UNITS
from .i18n import current_language, short_date, t
from .logging_setup import get_logger
from .reminder_time import in_do_not_disturb, next_occurrence
from .storage import Event, NoteStore

REPEAT_LABEL = {
    "none": "一次性",
    "daily": "每天",
    "weekdays": "工作日",
    "weekly": "每周",
    "monthly": "每月",
    "yearly": "每年",
    "month_end": "每月最后一天",
    "custom": "自定义间隔",
}

_UNIT_LABEL = dict(REPEAT_UNITS)


def repeat_label(repeat: str) -> str:
    """把 "day:3" 这类编码翻译成「每 3 天」。"""
    base, _, amount = str(repeat or "none").partition(":")
    if amount:
        count = int(amount) if amount.isdigit() else 1
        unit = t(_UNIT_LABEL.get(base, base))
        # 英文单位默认用复数，数量为 1 时去掉词尾 s（Every 1 day）
        if current_language() == "en" and count == 1 and unit.endswith("s"):
            unit = unit[:-1]
        return t("每 {count} {unit}", count=count, unit=unit)
    return t(REPEAT_LABEL.get(base, "一次性"))

LATE_WINDOW_HOURS = 12


def clock_24h() -> bool:
    return bool(CONFIG.reminder.get("clock_24h", True))


def format_clock(value: datetime) -> str:
    if clock_24h():
        return value.strftime("%H:%M")
    hour = value.hour % 12 or 12
    meridiem = t("上午") if value.hour < 12 else t("下午")
    return f"{hour}:{value.minute:02d} {meridiem}"


def describe(event: Event, now: datetime | None = None, occurrence: datetime | None = None) -> str:
    """生成日程描述。

    occurrence 用于提醒刚触发的瞬间：周期性日程重新推算时会把「今天 10:00」
    显示成「明天 10:00」（尤其提前量为 0 时）。引擎把本次实际触发的时间显式
    传进来，通知和列表才能对应同一次提醒。
    """
    now = now or datetime.now()
    base = occurrence if occurrence is not None else next_occurrence(event.at, event.repeat, now)
    repeat = repeat_label(event.repeat)
    head = event.title or t("提醒")
    if base is None:
        return head
    stamp = f"{short_date(base)} {format_clock(base)}"
    if event.lead_minutes:
        target = base - timedelta(minutes=event.lead_minutes)
        if target <= now:
            if base <= now:
                tail = t("已提醒") if event.fired_at else t("已过期")
                head = t("{head}（{tail}）", head=head, tail=tail)
            else:
                head = t("{head}（{clock} 提前提醒）", head=head, clock=format_clock(target))
        else:
            day_label = t("今天") if base.date() == now.date() else short_date(base)
            head = t("{head}（{day} {clock}）", head=head, day=day_label, clock=format_clock(target))
    elif base > now:
        day_label = t("今天") if base.date() == now.date() else short_date(base)
        head = t("{head}（{day} {clock}）", head=head, day=day_label, clock=format_clock(base))
    elif occurrence is not None:
        # 到点触发的通知：展示本次提醒时间，而不是“已提醒”或下一次时间
        head = t("{head}（{clock}）", head=head, clock=format_clock(base))
    else:
        tail = t("已提醒") if event.fired_at else t("已过期")
        head = t("{head}（{tail}）", head=head, tail=tail)
    return f"{head} · {repeat} · {stamp}"


class ReminderEngine(QObject):
    tick = Signal()
    fired = Signal(object)

    def __init__(self, store: NoteStore, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._check)
        self._firing = False

    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def is_dnd(self, now: datetime | None = None) -> bool:
        settings = CONFIG.reminder
        if not settings["do_not_disturb_enabled"]:
            return False
        return in_do_not_disturb(now or datetime.now(), settings["do_not_disturb_from"], settings["do_not_disturb_to"])

    def _check(self) -> None:
        self.tick.emit()
        if self._firing or not CONFIG.reminder["enabled"]:
            return
        now = datetime.now()
        muted = self.is_dnd(now)
        lookback = now - timedelta(hours=LATE_WINDOW_HOURS)
        self._firing = True
        try:
            for event in list(self.store.all_events()):
                if not event.enabled or event.done:
                    continue
                try:
                    # 「稍后提醒」期间跳过；到点后清空标记并重新触发同一次提醒
                    if event.snooze_until is not None:
                        if now < event.snooze_until:
                            continue
                        event.snooze_until = None
                        event.fired_at = None
                        self.store.update_event(event.id)
                    target = self._due_occurrence(event, now, lookback)
                    if target is None:
                        continue
                    trigger_at = target - timedelta(minutes=event.lead_minutes)
                    if event.fired_at is not None and event.fired_at >= trigger_at:
                        continue
                    stale = (now - target).total_seconds() > LATE_WINDOW_HOURS * 3600
                    event.fired_at = now
                    # 不要用本次 target 覆盖 event.at：每月 31 日这类日期会被
                    # _add_months 夹到 28/30 日，下一次推算就永久漂移了。
                    # 保留原始起点，每次都用它 + fired_at 去重即可。
                    self.store.update_event(event.id)
                    if not muted and not stale:
                        # 连同本次实际触发时间一起发出，避免通知里显示成下一次
                        self.fired.emit((event, target))
                except Exception:
                    # 单条日程数据异常不能中断整轮检查，否则其它提醒也不会响
                    get_logger("reminder").exception("检查日程 %s 时出错", event.id)
        finally:
            self._firing = False

    @staticmethod
    def _due_occurrence(event: Event, now: datetime, lookback: datetime) -> datetime | None:
        """找出最近一次已到触发时间、且没有超过补发窗口的日程。

        不能只看 ``next_occurrence``：它对“准时提醒”（提前量为 0）会跳过
        恰好到点的那一次，对周期性日程也会漏掉程序启动前刚错过的提醒。
        从补发窗口起点向后找，正好覆盖这两种情况。
        """
        lead = timedelta(minutes=event.lead_minutes)
        cursor = next_occurrence(event.at, event.repeat, lookback)
        due = None
        guard = 0
        while cursor is not None and guard < 64:
            if cursor - lead > now:
                break
            due = cursor
            following = next_occurrence(event.at, event.repeat, cursor)
            if following is None or following <= cursor:
                break
            cursor = following
            guard += 1
        return due

    def describe(self, event: Event) -> str:
        return describe(event)


def note_label(event: Event, store: NoteStore) -> str:
    if not event.note_id:
        return t("主控面板日程")
    note = store.notes.get(event.note_id)
    if note is None:
        return t("琉璃便签")
    return note.title or t("未命名便签")


def notification_payload(
    event: Event, store: NoteStore, occurrence: datetime | None = None
) -> tuple[str, str]:
    title = event.title or t("琉璃便签提醒")
    lines = [describe(event, occurrence=occurrence)]
    note = store.notes.get(event.note_id) if event.note_id else None
    if note is not None and note.title:
        lines.insert(0, t("来自便签：{title}", title=note.title))
    snippet = (note.text or "").strip().replace("\n", " ") if note else ""
    if snippet:
        lines.append(snippet[:60])
    return title, "\n".join(lines)
