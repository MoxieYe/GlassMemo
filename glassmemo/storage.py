from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Iterable

from PySide6.QtCore import QObject, QTimer, Signal

from .config import atomic_write_json, read_json
from .logging_setup import get_logger
from .constants import (
    DEFAULT_NOTE_COLOR,
    DEFAULT_NOTE_SIZE,
    MAX_NOTE_SIZE,
    MIN_NOTE_SIZE,
    NOTES_FILE,
    SCHEMA_VERSION,
)
from .reminder_time import next_occurrence

iso = datetime.fromisoformat


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def to_iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value else None


def _to_datetime(value, fallback: datetime | None = None) -> datetime | None:
    """尽量把 JSON 里的时间转成 datetime，坏数据不要带崩整份笔记。"""
    if isinstance(value, datetime):
        return value
    if not value:
        return fallback
    try:
        return iso(str(value))
    except (TypeError, ValueError):
        return fallback


def _to_int(value, fallback: int, minimum: int | None = None, maximum: int | None = None) -> int:
    """坐标/尺寸的容错转换：0 是合法坐标，不能像 `value or default` 那样被吞掉。"""
    try:
        result = int(value)
    except (TypeError, ValueError):
        result = fallback
    if minimum is not None:
        result = max(minimum, result)
    if maximum is not None:
        result = min(maximum, result)
    return result


@dataclass
class Event:
    id: str = field(default_factory=new_id)
    title: str = ""
    at: datetime = field(default_factory=datetime.now)
    repeat: str = "none"
    lead_minutes: int = 5
    enabled: bool = True
    note_id: str | None = None
    done: bool = False
    fired_at: datetime | None = None
    # 「稍后提醒」的到期时间；到点后引擎会清空它并重新触发同一次提醒
    snooze_until: datetime | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "at": to_iso(self.at),
            "repeat": self.repeat,
            "lead_minutes": self.lead_minutes,
            "enabled": self.enabled,
            "note_id": self.note_id,
            "done": self.done,
            "fired_at": to_iso(self.fired_at),
            "snooze_until": to_iso(self.snooze_until),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Event":
        return cls(
            id=str(data.get("id") or new_id()),
            title=str(data.get("title") or ""),
            at=_to_datetime(data.get("at"), datetime.now()),
            repeat=str(data.get("repeat") or "none"),
            lead_minutes=_to_int(data.get("lead_minutes"), 0, minimum=0),
            enabled=bool(data.get("enabled", True)),
            note_id=data.get("note_id"),
            done=bool(data.get("done", False)),
            fired_at=_to_datetime(data.get("fired_at")),
            snooze_until=_to_datetime(data.get("snooze_until")),
        )

    def next_fire(self) -> datetime | None:
        return next_occurrence(self.at, self.repeat)

    def countdown_target(self) -> datetime | None:
        if self.snooze_until is not None:
            return self.snooze_until
        base = self.next_fire()
        return base - timedelta(minutes=self.lead_minutes) if base else None


@dataclass
class Note:
    id: str = field(default_factory=new_id)
    title: str = ""
    text: str = ""
    color: str = DEFAULT_NOTE_COLOR
    opacity: float | None = None
    font_size: int | None = None
    x: int = 80
    y: int = 80
    width: int = DEFAULT_NOTE_SIZE[0]
    height: int = DEFAULT_NOTE_SIZE[1]
    pinned: bool = True
    locked: bool = False
    visible: bool = True
    collapsed: bool = False
    created: datetime = field(default_factory=datetime.now)
    updated: datetime = field(default_factory=datetime.now)
    reminders: list[Event] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "text": self.text,
            "color": self.color,
            "opacity": self.opacity,
            "font_size": self.font_size,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "pinned": self.pinned,
            "locked": self.locked,
            "visible": self.visible,
            "collapsed": self.collapsed,
            "created": to_iso(self.created),
            "updated": to_iso(self.updated),
            "reminders": [item.to_dict() for item in self.reminders],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Note":
        note = cls(
            id=str(data.get("id") or new_id()),
            title=str(data.get("title") or ""),
            text=str(data.get("text") or ""),
            color=str(data.get("color") or DEFAULT_NOTE_COLOR),
            opacity=_opt_float(data.get("opacity")),
            font_size=_opt_int(data.get("font_size")),
            # 0 是合法坐标（屏幕左上角），不能用 `or 80` 把它改成 80
            x=_to_int(data.get("x"), 80),
            y=_to_int(data.get("y"), 80),
            width=_to_int(
                data.get("width"), DEFAULT_NOTE_SIZE[0], MIN_NOTE_SIZE[0], MAX_NOTE_SIZE[0]
            ),
            height=_to_int(
                data.get("height"), DEFAULT_NOTE_SIZE[1], MIN_NOTE_SIZE[1], MAX_NOTE_SIZE[1]
            ),
            pinned=bool(data.get("pinned", True)),
            locked=bool(data.get("locked", False)),
            visible=bool(data.get("visible", True)),
            collapsed=bool(data.get("collapsed", False)),
            created=_to_datetime(data.get("created"), datetime.now()),
            updated=_to_datetime(data.get("updated"), datetime.now()),
        )
        for raw in data.get("reminders") or []:
            if isinstance(raw, dict):
                raw = {**raw, "note_id": note.id}
                note.reminders.append(Event.from_dict(raw))
        return note

    def touch(self) -> None:
        self.updated = datetime.now()


def _opt_float(value) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _opt_int(value) -> int | None:
    try:
        return None if value is None else int(value)
    except (TypeError, ValueError):
        return None


class NoteStore(QObject):
    changed = Signal()
    note_added = Signal(str)
    note_removed = Signal(str)
    note_updated = Signal(str)
    note_geometry_changed = Signal(str)

    def __init__(self, path=NOTES_FILE) -> None:
        super().__init__()
        self.path = path
        self.notes: dict[str, Note] = {}
        self.events: dict[str, Event] = {}
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self._flush)
        self.load()

    def load(self) -> None:
        logger = get_logger("storage")
        try:
            raw = read_json(self.path)
            if raw is None:
                if self.path.exists():
                    logger.warning("便签数据不可用，本次以空数据启动（原文件已备份）")
                raw = {}
            if not isinstance(raw, dict):
                raw = {}
        except Exception:
            logger.exception("读取便签数据失败，本次以空数据启动")
            raw = {}
        self.notes.clear()
        self.events.clear()
        skipped = 0
        try:
            for item in raw.get("notes") or []:
                if isinstance(item, dict):
                    try:
                        note = Note.from_dict(item)
                        self.notes[note.id] = note
                        for reminder in note.reminders:
                            self.events[reminder.id] = reminder
                    except Exception:
                        skipped += 1
                        logger.exception("跳过一条无法解析的便签")
            for item in raw.get("events") or []:
                if isinstance(item, dict):
                    try:
                        event = Event.from_dict(item)
                        self.events[event.id] = event
                    except Exception:
                        skipped += 1
                        logger.exception("跳过一条无法解析的日程")
        except Exception:
            logger.exception("解析便签数据时出错")
        if skipped:
            logger.warning("共跳过 %d 条损坏数据，原文件备份仍保留在 data 目录", skipped)

    def _flush(self) -> bool:
        logger = get_logger("storage")
        try:
            bound = {item.id for note in self.notes.values() for item in note.reminders}
            notes_payload = []
            for note in self.notes.values():
                try:
                    notes_payload.append(note.to_dict())
                except Exception:
                    logger.exception("便签 %s 序列化失败，本次跳过写入", note.id)
            events_payload = []
            for event in self.events.values():
                if event.note_id and event.id in bound:
                    continue
                try:
                    events_payload.append(event.to_dict())
                except Exception:
                    logger.exception("日程 %s 序列化失败，本次跳过写入", event.id)
            payload = {
                "version": SCHEMA_VERSION,
                "notes": notes_payload,
                # 便签内嵌的提醒随 note.to_dict() 一起保存；这里只补写其余日程，
                # 否则 note_id 指向已删除便签的日程会在下次落盘时被静默丢弃
                "events": events_payload,
            }
            ok = atomic_write_json(self.path, payload, backups=3)
            if not ok:
                logger.error("便签数据保存失败，数据仍保留在内存中，稍后会重试")
            return ok
        except Exception:
            logger.exception("保存便签数据时出错")
            return False

    def touch(self) -> None:
        self._save_timer.start()

    def flush(self) -> None:
        self._save_timer.stop()
        self._flush()

    def note_list(self) -> list[Note]:
        return sorted(self.notes.values(), key=lambda item: item.created)

    def create_note(self, note: Note | None = None, offset: int = 0) -> Note:
        note = note or Note()
        if offset:
            note.x += 28 * offset
            note.y += 28 * offset
        self.notes[note.id] = note
        for reminder in note.reminders:
            self.events[reminder.id] = reminder
        self.touch()
        self.note_added.emit(note.id)
        self.changed.emit()
        return note

    def delete_note(self, note_id: str) -> None:
        note = self.notes.pop(note_id, None)
        if note is None:
            return
        for reminder in note.reminders:
            self.events.pop(reminder.id, None)
        self.touch()
        self.note_removed.emit(note_id)
        self.changed.emit()

    def update_note(self, note_id: str, geometry: bool = False) -> None:
        note = self.notes.get(note_id)
        if note is None:
            return
        note.touch()
        self.touch()
        if geometry:
            self.note_geometry_changed.emit(note_id)
        else:
            self.note_updated.emit(note_id)
        self.changed.emit()

    def set_note_color(self, note_id: str, color: str, apply_all: bool = False) -> None:
        if apply_all:
            targets: Iterable[Note] = list(self.notes.values())
        else:
            note = self.notes.get(note_id)
            if note is None:
                return
            targets = [note]
        for note in targets:
            note.color = color
            note.touch()
            self.note_updated.emit(note.id)
        self.touch()
        self.changed.emit()

    def add_event(self, event: Event) -> Event:
        self.events[event.id] = event
        note = self.notes.get(event.note_id) if event.note_id else None
        if note is not None:
            note.reminders.append(event)
        self.touch()
        self.changed.emit()
        return event

    def remove_event(self, event_id: str) -> None:
        event = self.events.pop(event_id, None)
        if event is None:
            return
        note = self.notes.get(event.note_id) if event.note_id else None
        if note is not None and event in note.reminders:
            note.reminders.remove(event)
        self.touch()
        self.changed.emit()

    def update_event(self, event_id: str) -> None:
        self.touch()
        self.changed.emit()

    def postpone_event(self, event_id: str, minutes: int) -> None:
        """把已触发的提醒推迟 N 分钟，不改 ``at``。

        以前是直接把 ``at`` 往后挪，重复日程（每天 9:00）会被推成每天 9:10；
        现在用独立的 ``snooze_until`` 记录暂缓时间，原基准时间保持不变。
        """
        event = self.events.get(event_id)
        if event is None:
            return
        event.snooze_until = datetime.now() + timedelta(minutes=max(1, int(minutes)))
        event.fired_at = None
        event.enabled = True
        event.done = False
        self.touch()
        self.changed.emit()

    def all_events(self) -> list[Event]:
        return list(self.events.values())

    def events_for_note(self, note_id: str) -> list[Event]:
        return [event for event in self.events.values() if event.note_id == note_id]

    def upcoming(self, days: int = 7, now: datetime | None = None) -> list[Event]:
        now = now or datetime.now()
        horizon = now + timedelta(days=days)
        items = []
        for event in self.events.values():
            target = event.countdown_target()
            if event.enabled and not event.done and target and now <= target <= horizon:
                items.append((target, event))
        items.sort(key=lambda pair: pair[0])
        return [event for _, event in items]

    def next_reminder(self, note: Note | None = None) -> tuple[datetime, Event] | None:
        now = datetime.now()
        best: tuple[datetime, Event] | None = None
        for event in self.all_events():
            if note is not None and event.note_id != note.id:
                continue
            if not event.enabled or event.done:
                continue
            target = event.countdown_target()
            if target is None or target <= now:
                continue
            if best is None or target < best[0]:
                best = (target, event)
        return best

    def stats(self) -> dict:
        now = datetime.now()
        today_count = 0
        active = 0
        for event in self.events.values():
            if event.done:
                continue
            active += 1
            if not event.enabled:
                continue
            target = event.countdown_target()
            if target is not None and target.date() == now.date():
                today_count += 1
        return {"notes": len(self.notes), "events": active, "today": today_count}


_STORE: NoteStore | None = None


def get_store() -> NoteStore:
    """单例存储。延迟到首次调用时创建，保证 QApplication 已经就绪。"""
    global _STORE
    if _STORE is None:
        _STORE = NoteStore()
    return _STORE


class _StoreProxy:
    """兼容旧代码的 ``from .storage import STORE`` 用法。"""

    def __getattr__(self, name):
        return getattr(get_store(), name)

    def __setattr__(self, name, value):
        setattr(get_store(), name, value)


STORE = _StoreProxy()
