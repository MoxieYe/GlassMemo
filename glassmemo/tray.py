from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction, QCursor
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .config import CONFIG
from .i18n import retranslate_tree, t
from .storage import Event
from .theme import app_icon


class GlassMemoTray(QSystemTrayIcon):
    def __init__(self, app) -> None:
        super().__init__(app.qapp)
        self.app = app
        self.setIcon(app_icon(128))
        self.setToolTip(t("琉璃便签 GlassMemo"))
        self.activated.connect(self._on_activated)
        self.messageClicked.connect(self._on_message_clicked)
        self._build_menu()
        self._pulse = QTimer(self)
        self._pulse.setInterval(700)
        self._pulse.timeout.connect(self._pulse_icon)
        self.show()

    def _build_menu(self) -> None:
        menu = QMenu()
        self.tray_menu = menu

        def action(text: str, slot, checkable: bool = False) -> QAction:
            item = QAction(text, menu)
            item.setCheckable(checkable)
            item.triggered.connect(slot)
            menu.addAction(item)
            return item

        action("主控面板", self.app.show_panel)
        action("新建便签", self.app.create_note)
        action("新建日程", self.app.open_panel_schedule)
        menu.addSeparator()
        action("显示全部便签", self.app.show_all_notes)
        action("隐藏全部便签", self.app.hide_all_notes)
        menu.addSeparator()
        self.autostart_action = action("开机自启动", self._toggle_autostart, checkable=True)
        self.autostart_action.setChecked(bool(CONFIG.startup.get("autostart")))
        action("总设置面板…", lambda: self.app.open_settings("appearance"))
        action("测试通知", self._test_notification)
        menu.addSeparator()
        action("退出琉璃便签", self.app.quit)
        self.setContextMenu(menu)
        retranslate_tree(menu)

    def refresh(self) -> None:
        self._pulse_icon()

    def _toggle_autostart(self, checked: bool) -> None:
        self.app.set_autostart(checked)
        self.autostart_action.setChecked(bool(CONFIG.startup.get("autostart")))

    def _test_notification(self) -> None:
        try:
            sample = Event(
                title=t("测试通知"),
                at=datetime.now() + timedelta(minutes=5),
                repeat="none",
                lead_minutes=5,
            )
            self.app.notify_now(sample)
            if not CONFIG.reminder.get("notify", True) or not QSystemTrayIcon.supportsMessages():
                self.showMessage(t("琉璃便签"), t("系统通知已关闭或被静音，可在设置中开启"), app_icon(64), 5000)
        except Exception:
            pass

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            panel = self.app.panel
            if panel is not None and panel.isVisible():
                panel.hide_panel()
            else:
                self.app.show_panel()
        elif reason == QSystemTrayIcon.Context:
            self.tray_menu.popup(QCursor.pos())

    def _on_message_clicked(self) -> None:
        self.app.activation_requested(self.app._last_notified)
        self._pulse.stop()
        self.setIcon(app_icon(128))

    def _pulse_icon(self) -> None:
        self.setIcon(app_icon(96))
