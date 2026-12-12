from __future__ import annotations

import sys
from datetime import datetime

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from .config import CONFIG
from .i18n import t
from .logging_setup import get_logger
from .reminder import ReminderEngine, notification_payload
from .storage import STORE, Event, Note
from .theme import app_icon, app_qss


class GlassMemoController(QObject):
    def __init__(self, qapp: QApplication) -> None:
        super().__init__(qapp)
        self.qapp = qapp
        self.store = STORE
        self.engine = ReminderEngine(self.store, self)
        self.windows: dict[str, object] = {}
        self.panel = None
        self.tray = None
        self.settings_dialog = None
        self._reminder_dialog = None
        self._last_notified = None
        self._quitting = False
        self._app_css = ""
        self._restyle_timer = QTimer(self)
        self._restyle_timer.setSingleShot(True)
        self._restyle_timer.setInterval(90)
        self._restyle_timer.timeout.connect(self._flush_restyle)

    def start(self) -> None:
        self._apply_theme()
        CONFIG.subscribe(lambda group, key: self._on_config_change(group, key))
        CONFIG.verify_autostart_entry()

        from .panel import MainPanel
        from .settings_dialog import SettingsDialog
        from .tray import GlassMemoTray

        self.panel = MainPanel(self)
        try:
            self.tray = GlassMemoTray(self)
        except Exception:
            # 无系统托盘的环境（部分极简会话）不该拖垮启动，退化为面板模式
            get_logger("controller").exception("托盘初始化失败，将以面板模式运行")
            self.tray = None
        self.settings_dialog = SettingsDialog(self)
        self.settings_dialog.hide()

        self.store.note_added.connect(self._on_note_added)
        self.store.note_removed.connect(self._on_note_removed)
        self.engine.tick.connect(self._on_tick)
        self.engine.fired.connect(self.on_reminder_fired)
        self.engine.start()

        if CONFIG.startup.get("restore_notes", True):
            for note in self.store.note_list():
                if not note.visible:
                    continue
                try:
                    self.open_note(note, activate=False)
                except Exception:
                    # 单张便签的窗口数据异常不能阻止整个程序启动
                    get_logger("controller").exception("恢复便签 %s 失败", note.id)

        if CONFIG.startup.get("start_minimized", True):
            self.panel.hide_panel()
        else:
            self.panel.show_panel()
        if self.tray is None and not self.panel.isVisible():
            # 没有托盘时面板是唯一入口，不能藏在后台
            self.panel.show_panel()
        self.refresh_panel()

    def _apply_theme(self) -> None:
        css = app_qss(CONFIG)
        # 整份全局样式表重新解析一次要上百毫秒，内容没变就别再喂给 Qt，
        # 否则拖动透明度滑块时每一步都会卡一下
        if css != self._app_css:
            self._app_css = css
            self.qapp.setStyleSheet(css)
        self.qapp.setWindowIcon(app_icon(128))

    def _on_config_change(self, group: str, key: str | None) -> None:
        if group == "startup" and key in ("autostart", None):
            if self.tray is not None:
                self.tray.autostart_action.setChecked(CONFIG.is_autostart_installed())
            if self.panel is not None:
                self.panel.refresh()
            return
        if group != "appearance":
            return
        # 拖动透明度/圆角滑块时 CONFIG 会连续几十次通知，全局重设样式加面板刷新
        # 每次都要数十毫秒，这里按 ~11 次/秒合并，拖动才跟手。
        if not self._restyle_timer.isActive():
            self._restyle_timer.start()

    def _flush_restyle(self) -> None:
        self._apply_theme()
        for window in list(self.windows.values()):
            window.apply_appearance()
        if self.panel is not None:
            self.panel.refresh()

    def _on_note_added(self, note_id: str) -> None:
        note = self.store.notes.get(note_id)
        if note is not None and note.visible:
            self.open_note(note)

    def _on_note_removed(self, note_id: str) -> None:
        window = self.windows.pop(note_id, None)
        if window is not None:
            window.close()
        self.refresh_panel()

    def _on_tick(self) -> None:
        for window in list(self.windows.values()):
            try:
                if window.isVisible():
                    window.refresh_countdown()
            except Exception:
                get_logger("controller").exception("刷新便签倒计时失败")
        try:
            if self.panel and self.panel.isVisible():
                self.panel.tick()
        except Exception:
            get_logger("controller").exception("刷新主控面板失败")

    def open_note(self, note: Note, activate: bool = True) -> object:
        window = self.windows.get(note.id)
        if window is None:
            from .note_window import NoteWindow

            window = NoteWindow(note, self)
            window.closed.connect(self._on_window_closed)
            window.reminder_requested.connect(self.open_reminder_dialog)
            self.windows[note.id] = window
        if not note.visible:
            note.visible = True
            self.store.update_note(note.id, geometry=True)
        window.show()
        if activate:
            window.raise_()
            window.activateWindow()
        self.refresh_panel()
        return window

    def sync_note_windows(self) -> None:
        """导入/替换数据后，让已打开的便签窗口改用存储里的新对象。"""
        for note_id, window in list(self.windows.items()):
            note = self.store.notes.get(note_id)
            if note is not None:
                window.adopt_note(note)
            if note is None or not note.visible:
                window.close()
        self.refresh_panel()

    def _on_window_closed(self, note_id: str) -> None:
        self.windows.pop(note_id, None)
        note = self.store.notes.get(note_id)
        # 退出应用时 Qt 会顺手关掉所有窗口，这不代表用户想收起便签，
        # 否则下次启动就恢复不出来了
        if note is not None and note.visible and not self._quitting:
            note.visible = False
            self.store.update_note(note_id, geometry=True)
        self.refresh_panel()

    def create_note(self, at_center: bool = True) -> object:
        appearance = CONFIG.appearance
        note = Note(color=appearance["note_color"])
        existing = len(self.store.notes)
        note.x += 26 * existing
        note.y += 24 * existing
        self.store.create_note(note)
        window = self.windows.get(note.id)
        if window is None:
            window = self.open_note(note)
        window.title_edit.setFocus()
        return window

    def duplicate_note(self, note_id: str) -> None:
        source = self.store.notes.get(note_id)
        if source is None:
            return
        clone = Note(
            title=source.title,
            text=source.text,
            color=source.color,
            opacity=source.opacity,
            font_size=source.font_size,
            x=source.x + 32,
            y=source.y + 32,
            width=source.width,
            height=source.height,
            pinned=source.pinned,
            visible=False,
        )
        for event in self.store.events_for_note(source.id):
            clone.reminders.append(
                Event(
                    note_id=clone.id,
                    title=event.title,
                    at=event.at,
                    repeat=event.repeat,
                    lead_minutes=event.lead_minutes,
                    enabled=event.enabled,
                )
            )
        self.store.create_note(clone)
        window = self.open_note(clone)
        window.title_edit.setFocus()

    def set_autostart(self, enabled: bool) -> bool:
        ok = CONFIG.set_autostart(bool(enabled))
        if ok:
            if self.panel:
                self.panel.refresh()
            if self.tray is not None:
                self.tray.autostart_action.setChecked(bool(CONFIG.startup.get("autostart")))
        return ok

    def apply_color_all(self, color: str) -> None:
        self.store.set_note_color("", color, apply_all=True)
        for window in self.windows.values():
            window.apply_appearance()
        self.refresh_panel()

    def delete_note(self, note_id: str) -> None:
        window = self.windows.pop(note_id, None)
        if window is not None:
            window.closed.disconnect()
            window.close()
        if note_id in self.store.notes:
            self.store.delete_note(note_id)
        self.refresh_panel()

    def show_all_notes(self) -> None:
        for note in self.store.note_list():
            self.open_note(note, activate=False)

    def hide_all_notes(self) -> None:
        for window in list(self.windows.values()):
            window.close()

    def toggle_note_visibility(self, note_id: str) -> None:
        note = self.store.notes.get(note_id)
        if note is None:
            return
        if note_id in self.windows and self.windows[note_id].isVisible():
            self.windows[note_id].close()
        else:
            self.open_note(note)

    def refresh_panel(self) -> None:
        if self.panel:
            self.panel.refresh()

    def open_reminder_dialog(self, note_id: str, parent=None):
        from .reminder_dialog import ReminderDialog

        dialog = ReminderDialog(self, note_id=note_id, parent=parent or self.panel)
        dialog.show()
        self._reminder_dialog = dialog
        return dialog

    def open_panel_schedule(self):
        from .reminder_dialog import ReminderDialog

        dialog = ReminderDialog(self, note_id=None, parent=self.panel)
        dialog.show()
        self._reminder_dialog = dialog
        return dialog

    def open_settings(self, tab: str = "appearance") -> None:
        if self.settings_dialog is None:
            from .settings_dialog import SettingsDialog

            self.settings_dialog = SettingsDialog(self)
        self.settings_dialog.select_tab(tab)
        self.settings_dialog.show()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()

    def on_reminder_fired(self, payload) -> None:
        # 引擎发出的是 (event, 本次触发时间)，测试通知则直接给 Event
        event, occurrence = payload if isinstance(payload, tuple) else (payload, None)
        settings = CONFIG.reminder
        try:
            title, body = notification_payload(event, self.store, occurrence=occurrence)
        except Exception:
            get_logger("controller").exception("生成提醒文案失败，使用兜底文案")
            title, body = event.title or t("琉璃便签提醒"), t("有一条提醒到时间了")
        self._last_notified = event.id
        if settings["notify"] and self.tray is not None and QSystemTrayIcon.isSystemTrayAvailable():
            try:
                self.tray.showMessage(title, body, self.tray.icon(), 9000)
            except Exception:
                pass
        window = self.windows.get(event.note_id) if event.note_id else None
        if settings["flash"]:
            try:
                if window is not None:
                    window.flash()
                elif self.panel:
                    self.panel.flash_panel()
            except Exception:
                pass
        if settings["beep"]:
            try:
                QApplication.beep()
            except Exception:
                pass
        if self.panel is not None:
            try:
                self.panel.show_alert(event, occurrence)
            except Exception:
                get_logger("controller").exception("显示提醒操作条失败")

    def postpone_reminder(self, event_id: str, minutes: int = 10) -> None:
        self.store.postpone_event(event_id, minutes)
        self.refresh_panel()

    def complete_reminder(self, event_id: str) -> None:
        event = self.store.events.get(event_id)
        if event is None:
            return
        event.done = True
        event.enabled = False
        event.snooze_until = None
        self.store.update_event(event_id)
        self.refresh_panel()

    def notify_now(self, event) -> None:
        self.on_reminder_fired(event)

    def activation_requested(self, event_id: str | None) -> None:
        if not event_id:
            return
        event = self.store.events.get(event_id)
        if event is None:
            return
        if event.note_id:
            note = self.store.notes.get(event.note_id)
            if note is not None:
                window = self.open_note(note)
                window.flash(4)
        else:
            self.show_panel()

    def show_panel(self) -> None:
        if self.panel:
            self.panel.show_panel()
            self.refresh_panel()

    def persist(self) -> None:
        logger = get_logger("controller")
        for window in list(self.windows.values()):
            try:
                window._flush_text()
            except Exception:
                logger.exception("退出前保存便签文本失败")
        try:
            self.store.flush()
        except Exception:
            logger.exception("退出前保存便签数据失败")
        # 面板/设置窗口可能一直开着，尺寸要在退出前落盘
        if self.panel is not None:
            try:
                self.panel.save_size()
            except Exception:
                logger.exception("退出前保存面板尺寸失败")
        if self.settings_dialog is not None:
            try:
                self.settings_dialog.save_size()
            except Exception:
                logger.exception("退出前保存设置窗口尺寸失败")
        try:
            CONFIG.save()
        except Exception:
            logger.exception("退出前保存设置失败")

    def quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        try:
            self.engine.stop()
        except Exception:
            get_logger("controller").exception("停止提醒引擎失败")
        self.persist()
        self.qapp.quit()


def screen_center(width: int, height: int) -> tuple[int, int]:
    screen = QGuiApplication.primaryScreen()
    area = screen.availableGeometry() if screen else None
    if area is None:
        return 0, 0
    return (area.center().x() - width // 2, area.center().y() - height // 2)


def python_executable() -> str:
    return sys.executable


def now_label() -> str:
    return datetime.now().strftime("%H:%M")
