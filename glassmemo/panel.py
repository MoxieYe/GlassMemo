from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .config import CONFIG
from . import platform
from .i18n import current_language, date_label, plural_s, retranslate_tree, short_date, t
from .reminder import describe
from .reminder_time import humanize_delta
from .storage import Event, Note
from .theme import ACCENT, DANGER, SUCCESS, TEXT_SUB, icon, rgba
from .widgets import GlassEffects, GripHandle, IconButton, LayerStack, Switch, set_style, set_text


class NoteCard(QFrame):
    def __init__(self, panel: "MainPanel", note: Note) -> None:
        super().__init__(panel)
        self.panel = panel
        self.note = note
        self.setObjectName("noteCard")
        self.setCursor(Qt.PointingHandCursor)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(11, 9, 8, 9)
        layout.setSpacing(9)
        self.bar = QFrame(self)
        self.bar.setFixedWidth(4)
        self.bar.setObjectName("noteBar")
        layout.addWidget(self.bar, 0, Qt.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(3)
        self.title = QLabel(self)
        self.title.setProperty("i18nSkip", True)
        self.title.setStyleSheet("background: transparent; font-weight: 600;")
        self.snippet = QLabel(self)
        self.snippet.setProperty("i18nSkip", True)
        self.snippet.setStyleSheet(f"background: transparent; color: {TEXT_SUB}; font-size: 12px;")
        text.addWidget(self.title)
        text.addWidget(self.snippet)
        layout.addLayout(text, 1)
        side = QVBoxLayout()
        side.setSpacing(4)
        side.setAlignment(Qt.AlignTop | Qt.AlignRight)
        self.chip = QLabel(self)
        self.chip.setObjectName("chipText")
        self.chip.setAlignment(Qt.AlignRight)
        side.addWidget(self.chip)
        buttons = QHBoxLayout()
        buttons.setSpacing(2)
        self.btn_eye = IconButton("eye", "显示 / 隐藏这张便签", 22, 12)
        self.btn_eye.clicked.connect(self._toggle)
        self.btn_more = IconButton("more", "更多操作", 22, 12)
        self.btn_more.clicked.connect(self._menu)
        buttons.addWidget(self.btn_eye)
        buttons.addWidget(self.btn_more)
        side.addLayout(buttons)
        layout.addLayout(side)
        self.refresh()

    def refresh(self) -> None:
        note = self.note
        radius = int(CONFIG.appearance["corner_radius"]) + 2
        set_style(
            self,
            f"#noteCard{{background: {rgba('#FFFFFF', 0.5)}; border: 1px solid rgba(255,255,255,0.6);"
            f" border-radius: {radius}px;}}"
            f"#noteCard:hover{{background: {rgba('#FFFFFF', 0.78)};}}"
            f"#noteBar{{background: {rgba(note.color, 0.95)}; border-radius: 2px;}}"
            f"#chipText{{color: {TEXT_SUB}; font-size: 11px; background: transparent;}}"
        )
        set_text(self.title, note.title or t("未命名便签"))
        snippet = " ".join((note.text or "").split())
        set_text(self.snippet, (snippet[:70] + "…") if len(snippet) > 70 else (snippet or t("空白便签")))
        visible = note.id in self.panel.app.windows
        self.btn_eye.setIcon(icon("eye", ACCENT if visible else TEXT_SUB, 12))
        pair = self.panel.app.store.next_reminder(note)
        flags = []
        if note.pinned:
            flags.append(t("置顶"))
        if note.locked:
            flags.append(t("锁定"))
        if pair:
            flags.append(f"⏰ {humanize_delta(pair[0])}")
        set_text(self.chip, " · ".join(flags))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.panel.app.open_note(self.note)

    def _toggle(self) -> None:
        self.panel.app.toggle_note_visibility(self.note.id)

    def _menu(self) -> None:
        window = self.panel.app.windows.get(self.note.id)
        if window is None:
            # 便签当前是收起的，先打开再弹菜单，避免用户要点两次
            window = self.panel.app.open_note(self.note)
        window.open_menu(self.mapToGlobal(QPoint(self.width() - 26, self.height())))


class EventRow(QFrame):
    def __init__(self, panel: "MainPanel", event: Event) -> None:
        super().__init__(panel)
        self.panel = panel
        self.item = event
        self.setObjectName("eventRow")
        radius = int(CONFIG.appearance["corner_radius"])
        set_style(
            self,
            f"#eventRow{{background: {rgba('#FFFFFF', 0.42)};"
            f" border: 1px solid rgba(255,255,255,0.5); border-radius: {radius}px;}}"
            f"#eventRow:hover{{background: {rgba('#FFFFFF', 0.62)};}}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 7, 8, 7)
        layout.setSpacing(8)
        self.check = QPushButton(self)
        self.check.setCheckable(True)
        self.check.setFixedSize(19, 19)
        self.check.setCursor(Qt.PointingHandCursor)
        self.check.clicked.connect(self.toggle_done)
        layout.addWidget(self.check, 0, Qt.AlignTop)
        body = QVBoxLayout()
        body.setSpacing(2)
        self.title = QLabel(self)
        self.title.setObjectName("eventTitle")
        self.title.setProperty("i18nSkip", True)
        self.meta = QLabel(self)
        self.meta.setObjectName("eventMeta")
        self.meta.setProperty("i18nSkip", True)
        self.meta.setWordWrap(True)
        body.addWidget(self.title)
        body.addWidget(self.meta)
        layout.addLayout(body, 1)
        self.countdown = QLabel(self)
        self.countdown.setObjectName("countdownText")
        self.countdown.setAlignment(Qt.AlignRight | Qt.AlignTop)
        layout.addWidget(self.countdown, 0, Qt.AlignTop)
        self.delete_btn = IconButton("trash", "删除这条日程", 22, 12, tint=DANGER)
        self.delete_btn.clicked.connect(self.remove)
        layout.addWidget(self.delete_btn, 0, Qt.AlignTop)
        self.refresh()

    def refresh(self) -> None:
        event = self.item
        note = self.panel.app.store.notes.get(event.note_id) if event.note_id else None
        origin = t("便签「{title}」", title=note.title or t("未命名")) if note else t("主控面板")
        set_text(self.meta, t("{describe} · 来自{origin}", describe=describe(event), origin=origin))
        target = event.countdown_target()
        set_text(self.countdown, humanize_delta(target) if target else "")
        done = event.done
        if self.check.isChecked() != done:
            self.check.setChecked(done)
        set_text(self.check, "✓" if done else "")
        set_style(
            self.check,
            f"QPushButton{{background: {rgba(SUCCESS, 0.92) if done else rgba('#FFFFFF', 0.65)};"
            " border: 1px solid rgba(0,0,0,0.08); border-radius: 10px; color: #FFFFFF; font-weight: 700;}"
        )
        set_text(self.title, ("✓ " if done else "") + (event.title or t("提醒")))
        strike = f"color: {TEXT_SUB}; text-decoration: line-through;" if done else ""
        set_style(self.title, f"#eventTitle{{background: transparent; font-weight: 600; {strike}}}")
        self.countdown.setVisible(not done)

    def toggle_done(self) -> None:
        self.item.done = self.check.isChecked()
        self.item.enabled = not self.item.done
        self.item.fired_at = None
        self.panel.app.store.update_event(self.item.id)
        self.panel.refresh()

    def remove(self) -> None:
        self.panel.app.store.remove_event(self.item.id)
        self.panel.refresh()


class ReminderBanner(QFrame):
    """提醒触发后在面板顶部出现的操作条：稍后 / 完成 / 关闭。

    通知气泡（QSystemTrayIcon）不能带按钮，这里补上最常见的两个后续动作。
    面板隐藏时也保留事件，下次打开仍能看到。
    """

    def __init__(self, panel: "MainPanel") -> None:
        super().__init__(panel.content)
        self.panel = panel
        self.item: Event | None = None
        self.occurrence: datetime | None = None
        self.setObjectName("reminderBanner")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 8, 8)
        layout.setSpacing(8)

        self.icon_label = QLabel("⏰", self)
        self.icon_label.setStyleSheet("background: transparent; font-size: 15px;")
        layout.addWidget(self.icon_label, 0, Qt.AlignTop)

        body = QVBoxLayout()
        body.setSpacing(1)
        self.title = QLabel(self)
        self.title.setProperty("i18nSkip", True)
        self.title.setStyleSheet("background: transparent; font-weight: 600;")
        self.title.setCursor(Qt.PointingHandCursor)
        self.meta = QLabel(self)
        self.meta.setProperty("i18nSkip", True)
        self.meta.setStyleSheet(f"background: transparent; color: {TEXT_SUB}; font-size: 11px;")
        body.addWidget(self.title)
        body.addWidget(self.meta)
        layout.addLayout(body, 1)

        self.btn_snooze = QPushButton("稍后 10 分钟", self)
        self.btn_snooze.setObjectName("chip")
        self.btn_snooze.setCursor(Qt.PointingHandCursor)
        self.btn_snooze.setToolTip("10 分钟后再提醒我")
        self.btn_snooze.clicked.connect(self._snooze)
        layout.addWidget(self.btn_snooze, 0, Qt.AlignTop)

        self.btn_done = QPushButton("完成", self)
        self.btn_done.setObjectName("chip")
        self.btn_done.setCursor(Qt.PointingHandCursor)
        self.btn_done.clicked.connect(self._complete)
        layout.addWidget(self.btn_done, 0, Qt.AlignTop)

        self.btn_close = IconButton("close", "收起这条提醒", 24, 13)
        self.btn_close.clicked.connect(self.hide)
        layout.addWidget(self.btn_close, 0, Qt.AlignTop)

        self.title.installEventFilter(self)
        self.apply_style()
        self.hide()

    def eventFilter(self, watched, event) -> bool:
        if watched is self.title and event.type() == QEvent.MouseButtonRelease:
            self._open_event()
            return True
        return super().eventFilter(watched, event)

    def apply_style(self) -> None:
        radius = int(CONFIG.appearance["corner_radius"]) + 2
        set_style(
            self,
            f"#reminderBanner{{background: {rgba(ACCENT, 0.14)};"
            f" border: 1px solid {rgba(ACCENT, 0.42)}; border-radius: {radius}px;}}",
        )

    def show_event(self, event: Event, occurrence: datetime | None = None) -> None:
        self.item = event
        self.occurrence = occurrence
        self.apply_style()
        self.refresh()
        self.show()

    def _current(self) -> Event | None:
        event = self.item
        if event is None:
            return None
        current = self.panel.app.store.events.get(event.id)
        if current is None or current.done:
            return None
        return current

    def refresh(self) -> None:
        event = self._current()
        if event is None:
            self.hide()
            return
        set_text(self.title, event.title or t("提醒"))
        stamp = humanize_delta(event.snooze_until) if event.snooze_until else t("刚刚提醒")
        meta = f"{describe(event, occurrence=self.occurrence)} · {stamp}"
        set_text(self.meta, meta)
        self.btn_snooze.setEnabled(event.snooze_until is None or event.snooze_until <= datetime.now())

    def _snooze(self) -> None:
        event = self._current()
        if event is None:
            self.hide()
            return
        self.panel.app.postpone_reminder(event.id, 10)
        self.refresh()

    def _complete(self) -> None:
        event = self._current()
        if event is None:
            self.hide()
            return
        self.panel.app.complete_reminder(event.id)
        self.hide()

    def _open_event(self) -> None:
        event = self._current()
        if event is not None:
            self.panel.app.activation_requested(event.id)


class MainPanel(QWidget):
    def __init__(self, app) -> None:
        super().__init__(None)
        self.app = app
        self.setWindowTitle(t("琉璃便签 · 主控面板"))
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        # 英文底部状态与开关更长，700px 会把状态文字挤掉最后几个字
        self.setMinimumSize(760 if current_language() == "en" else 700, 480)
        self.resize(self._restored_size())
        self._drag = None
        self._build()
        self.refresh()

    def _restored_size(self) -> QSize:
        """按上次记住的尺寸打开，并夹在屏幕可用范围内。"""
        try:
            width = int(CONFIG.get("panel", "panel_width", 900))
            height = int(CONFIG.get("panel", "panel_height", 600))
        except (TypeError, ValueError):
            width, height = 900, 600
        width, height = max(700, width), max(480, height)
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            width = min(width, max(700, area.width() - 40))
            height = min(height, max(480, area.height() - 40))
        return QSize(width, height)

    def save_size(self) -> None:
        """记住面板尺寸与分隔条比例。"""
        if not self.isVisible():
            return
        CONFIG.set("panel", "panel_width", self.width(), save=False)
        CONFIG.set("panel", "panel_height", self.height(), save=False)
        CONFIG.save()

    def _build(self) -> None:
        self.sheet = QWidget(self)
        self.sheet.setObjectName("panelBackdrop")
        self._effects = GlassEffects(self.sheet, shadow_radius=34, shadow_offset=(0, 10), shadow_color=QColor(20, 22, 40, 120))
        self.content = QWidget(self)
        self.content.setObjectName("panelContent")
        self._layers = LayerStack(self, self.sheet, self.content)

        layout = QVBoxLayout(self.content)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        header = QWidget(self.sheet)
        header.setObjectName("panelHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(10)
        logo = QLabel("琉璃便签", header)
        logo.setObjectName("h1")
        subtitle = QLabel("GlassMemo · 半透明桌面便签", header)
        subtitle.setObjectName("sub")
        header_layout.addWidget(logo)
        header_layout.addWidget(subtitle)
        header_layout.addStretch(1)
        self.btn_new_note = QPushButton("新建便签")
        self.btn_new_note.setObjectName("primary")
        self.btn_new_note.setCursor(Qt.PointingHandCursor)
        self.btn_new_note.clicked.connect(self.app.create_note)
        self.btn_new_schedule = QPushButton("新建日程")
        self.btn_new_schedule.setCursor(Qt.PointingHandCursor)
        self.btn_new_schedule.clicked.connect(self.app.open_panel_schedule)
        self.btn_settings = IconButton("gear", "打开总设置面板", 30, 17)
        self.btn_settings.clicked.connect(lambda: self.app.open_settings("appearance"))
        header_layout.addWidget(self.btn_new_note)
        header_layout.addWidget(self.btn_new_schedule)
        header_layout.addWidget(self.btn_settings)
        layout.addWidget(header)

        # 提醒触发后的操作条（稍后 / 完成），平时隐藏
        self.alert = ReminderBanner(self)
        layout.addWidget(self.alert)

        # 左右两栏用分隔条隔开，用户可以随时拖动调整便签预览的占比
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setObjectName("panelSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(10)
        self.splitter.setOpaqueResize(False)

        left = QFrame(self.sheet)
        left.setObjectName("panelCard")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(12, 12, 12, 12)
        left_layout.setSpacing(8)
        left_head = QHBoxLayout()
        self.notes_title = QLabel("便签", left)
        self.notes_title.setObjectName("h2")
        left_head.addWidget(self.notes_title)
        left_head.addStretch(1)
        btn_show_all = QPushButton("全部显示")
        btn_show_all.setObjectName("chip")
        btn_show_all.setCursor(Qt.PointingHandCursor)
        btn_show_all.clicked.connect(self.app.show_all_notes)
        btn_hide_all = QPushButton("全部隐藏")
        btn_hide_all.setObjectName("chip")
        btn_hide_all.setCursor(Qt.PointingHandCursor)
        btn_hide_all.clicked.connect(self.app.hide_all_notes)
        left_head.addWidget(btn_show_all)
        left_head.addWidget(btn_hide_all)
        left_layout.addLayout(left_head)
        self.search_edit = QLineEdit(left)
        self.search_edit.setObjectName("searchEdit")
        self.search_edit.setPlaceholderText("搜索便签标题或内容…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setToolTip("按标题或正文过滤便签（Ctrl+F 聚焦）")
        self.search_edit.textChanged.connect(self._on_search_changed)
        left_layout.addWidget(self.search_edit)
        self.note_scroll = QScrollArea(left)
        self.note_scroll.setWidgetResizable(True)
        self.note_scroll.setFrameShape(QFrame.NoFrame)
        self.note_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.note_host = QWidget()
        self.note_host.setObjectName("scrollHost")
        self.note_layout = QVBoxLayout(self.note_host)
        self.note_layout.setContentsMargins(0, 0, 6, 0)
        self.note_layout.setSpacing(8)
        self.note_scroll.setWidget(self.note_host)
        left_layout.addWidget(self.note_scroll, 1)
        left.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.splitter.addWidget(left)

        right = QFrame(self.sheet)
        right.setObjectName("panelCard")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(8)
        right_head = QHBoxLayout()
        self.schedule_title = QLabel("日程", right)
        self.schedule_title.setObjectName("h2")
        right_head.addWidget(self.schedule_title)
        right_head.addStretch(1)
        self.dnd_label = QLabel("", right)
        self.dnd_label.setStyleSheet(f"color: {ACCENT}; background: transparent; font-size: 11px;")
        right_head.addWidget(self.dnd_label)
        right_layout.addLayout(right_head)
        self.event_scroll = QScrollArea(right)
        self.event_scroll.setWidgetResizable(True)
        self.event_scroll.setFrameShape(QFrame.NoFrame)
        self.event_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.event_host = QWidget()
        self.event_host.setObjectName("scrollHost")
        self.event_layout = QVBoxLayout(self.event_host)
        self.event_layout.setContentsMargins(0, 0, 6, 0)
        self.event_layout.setSpacing(8)
        self.event_scroll.setWidget(self.event_host)
        right_layout.addWidget(self.event_scroll, 1)
        right.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.splitter.addWidget(right)
        # QSplitter 的 collapsible 只能通过属性设置，且要在 addWidget 之后才生效
        self.splitter.widget(0).setProperty("collapsible", False)
        self.splitter.widget(1).setProperty("collapsible", False)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.splitterMoved.connect(self.save_split_ratio)
        layout.addWidget(self.splitter, 1)

        footer = QWidget(self.sheet)
        footer.setObjectName("panelHeader")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(12)
        self.status = QLabel("", footer)
        self.status.setObjectName("sub")
        footer_layout.addWidget(self.status)
        footer_layout.addStretch(1)
        self.switch_24h = Switch("24 小时制", bool(CONFIG.reminder.get("clock_24h", True)))
        self.switch_24h.toggled.connect(self.toggle_clock)
        footer_layout.addWidget(self.switch_24h)
        self.switch_autostart = Switch("开机自启动", bool(CONFIG.startup.get("autostart")))
        self.switch_autostart.toggled.connect(self.toggle_autostart)
        footer_layout.addWidget(self.switch_autostart)
        hide = QPushButton("最小化到托盘")
        hide.setObjectName("chip")
        hide.setCursor(Qt.PointingHandCursor)
        hide.clicked.connect(self.hide)
        footer_layout.addWidget(hide)
        layout.addWidget(footer)

        QTimer.singleShot(0, self.restore_split_ratio)
        self._search_shortcut = QShortcut(QKeySequence.Find, self)
        self._search_shortcut.activated.connect(self.focus_search)
        self.grip = GripHandle(self.content)
        self._layers.attach_grip(self.grip)
        self.header = header
        self._layers.sync()
        header.installEventFilter(self)
        retranslate_tree(self)

    def split_ratio(self) -> float:
        try:
            value = float(CONFIG.get("panel", "split_ratio", 0.6))
        except (TypeError, ValueError):
            return 0.6
        return min(0.85, max(0.15, value))

    def restore_split_ratio(self) -> None:
        total = self.splitter.width()
        if total <= 0:
            return
        ratio = self.split_ratio()
        handle = self.splitter.handleWidth()
        usable = max(100, total - handle)
        # 便签预览栏保持用户设定的宽度，窗口多出来的空间给日程栏，
        # 免得拉大窗口时预览又被撑回默认占比。
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([int(usable * ratio), int(usable * (1 - ratio))])

    def save_split_ratio(self, *_args) -> None:
        sizes = self.splitter.sizes()
        usable = sum(sizes)
        if usable <= 0:
            return
        ratio = min(0.85, max(0.15, sizes[0] / usable))
        CONFIG.set("panel", "split_ratio", round(ratio, 3), save=False)
        CONFIG.save()
        # 便签预览栏不参与伸缩，窗口多出来的空间给日程栏
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton:
            self.app.hide_all_notes()
            return True
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self._drag = (event.globalPosition().toPoint(), self.pos())
            return True
        if event.type() == QEvent.MouseMove and self._drag and event.buttons() & Qt.LeftButton:
            origin, start = self._drag
            self.move(start + (event.globalPosition().toPoint() - origin))
            return True
        if event.type() == QEvent.MouseButtonRelease:
            self._drag = None
            return True
        return super().eventFilter(watched, event)

    def apply_appearance(self) -> None:
        appearance = CONFIG.appearance
        opacity = float(appearance["opacity"])
        radius = int(appearance["corner_radius"])
        set_style(
            self.sheet,
            f"#panelBackdrop{{background: {rgba('#FFFFFF', opacity * 0.62)};"
            f"border: 1px solid {rgba('#FFFFFF', min(0.92, opacity + 0.2))};"
            f" border-radius: {radius + 6}px;}}"
        )
        set_style(
            self.content,
            f"#panelContent{{background: transparent;}}"
            f"#panelHeader{{background: transparent;}}"
            f"#panelCard{{background: {rgba('#FFFFFF', 0.34)};"
            f" border: 1px solid rgba(255,255,255,0.5); border-radius: {radius}px;}}"
            f"#scrollHost{{background: transparent;}}"
            f"QSplitter#panelSplitter::handle{{background: {rgba('#FFFFFF', 0.34)};}}"
            f"QSplitter#panelSplitter::handle:hover{{background: {rgba(ACCENT, 0.55)};}}"
            f"#eventTitle, #eventMeta, #countdownText{{background: transparent;}}"
            f"#eventMeta{{color: {TEXT_SUB}; font-size: 11px;}}"
            f"#countdownText{{color: {ACCENT}; font-size: 11px;}}"
        )
        if getattr(self, "alert", None) is not None:
            self.alert.apply_style()
        self._apply_glass_effects()

    def _apply_glass_effects(self) -> None:
        """KDE 下用合成器原生模糊/投影；其它桌面回退 Qt 效果。"""
        appearance = CONFIG.appearance
        blur_on = bool(appearance["blur_enabled"])
        shadow_on = bool(appearance["shadow_enabled"])
        if platform.kwin_blur_available():
            self._effects.detach()
            platform.apply_blur(self) if blur_on else platform.clear_blur(self)
            platform.apply_shadow(self) if shadow_on else platform.clear_shadow(self)
            return
        self._effects.apply(blur_on, shadow_on, int(appearance["blur_radius"]))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layers.sync()
        self._apply_glass_effects()


    def event(self, ev) -> bool:
        # Qt 映射窗口时会重建原生窗口，之前设的 KWin 磨砂属性会随之丢失
        if ev.type() == QEvent.WinIdChange:
            QTimer.singleShot(0, self._apply_glass_effects)
        return super().event(ev)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._layers.sync()
        self._apply_glass_effects()

    def hide_panel(self) -> None:
        self.save_size()
        self.hide()

    def show_panel(self) -> None:
        self.refresh()
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None and not screen.availableGeometry().intersects(self.geometry()):
            area = screen.availableGeometry()
            self.move(area.center().x() - self.width() // 2, area.center().y() - self.height() // 2)
        self.show()
        self.raise_()
        self.activateWindow()

    def refresh(self) -> None:
        self.apply_appearance()
        self._sync_note_cards(self.app.store.note_list())
        self._fill_schedule()
        if getattr(self, "alert", None) is not None:
            self.alert.refresh()
        self.switch_autostart.blockSignals(True)
        self.switch_autostart.setChecked(bool(CONFIG.startup.get("autostart")))
        self.switch_autostart.blockSignals(False)
        self.switch_24h.blockSignals(True)
        self.switch_24h.setChecked(bool(CONFIG.reminder.get("clock_24h", True)))
        self.switch_24h.blockSignals(False)

    def tick(self) -> None:
        for widget in self._note_cards.values():
            widget.refresh()
        if getattr(self, "alert", None) is not None:
            try:
                self.alert.refresh()
            except Exception:
                pass
        self._tick_count = getattr(self, "_tick_count", 0) + 1
        day_changed = self._last_day != datetime.now().date() if hasattr(self, "_last_day") else True
        if self._tick_count % 20 == 0 or day_changed:
            self._fill_schedule()
            return
        for widget in self._event_rows.values():
            widget.refresh()
        self.dnd_label.setText(t("免打扰中") if self.app.engine.is_dnd() else "")
        self._refresh_status()

    def show_alert(self, event: Event, occurrence: datetime | None = None) -> None:
        """提醒触发时在面板顶部显示操作条（面板隐藏时也保留）。"""
        if getattr(self, "alert", None) is not None:
            self.alert.show_event(event, occurrence)

    def _search_query(self) -> str:
        edit = getattr(self, "search_edit", None)
        return edit.text().strip().casefold() if edit is not None else ""

    def _filter_notes(self, notes: list[Note]) -> list[Note]:
        query = self._search_query()
        if not query:
            return notes
        return [
            note
            for note in notes
            if query in (note.title or "").casefold() or query in (note.text or "").casefold()
        ]

    def _on_search_changed(self, _text: str) -> None:
        # 只重排便签列表，不重建日程区，搜索时保持滚动和性能
        self._sync_note_cards(self.app.store.note_list())

    def focus_search(self) -> None:
        self.show_panel()
        self.search_edit.setFocus(Qt.ShortcutFocusReason)
        self.search_edit.selectAll()

    def _status_text(self) -> str:
        stats = self.app.store.stats()
        suffix = t(" · 免打扰中") if self.app.engine.is_dnd() else ""
        notes, events, today = stats["notes"], stats["events"], stats["today"]
        return t(
            "{notes} 张便签 · {events} 条日程 · 今天 {today} 项",
            notes=notes,
            events=events,
            today=today,
            notes_s=plural_s(notes),
            events_s=plural_s(events),
        ) + suffix

    def _refresh_status(self) -> None:
        set_text(self.status, self._status_text())

    def _sync_note_cards(self, notes: list[Note]) -> None:
        """按需增删便签卡片。

        外观滑块每秒都可能触发一次整体刷新，若每次都销毁重建，既卡顿又会把
        便签列表的滚动位置冲回顶部；这里只把控件从布局里摘出来重排，控件本身复用。
        """
        total = len(notes)
        query = self._search_query()
        notes = self._filter_notes(notes)
        self._note_cards = getattr(self, "_note_cards", {})
        self._detach(self.note_layout)
        for note in notes:
            card = self._note_cards.get(note.id)
            if card is None:
                card = NoteCard(self, note)
                self._note_cards[note.id] = card
            else:
                # 同一个 Note 对象也可能被就地修改（标题、正文、置顶），
                # 不能只在对象身份变化时才刷新卡片
                card.note = note
                card.refresh()
            self.note_layout.addWidget(card)
        if notes:
            self.note_layout.addStretch(1)
            empty = getattr(self, "_empty_hint", None)
            if empty is not None:
                empty.hide()
        else:
            empty = getattr(self, "_empty_hint", None)
            if empty is None:
                empty = QLabel(self.note_host)
                empty.setObjectName("hint")
                empty.setAlignment(Qt.AlignCenter)
                self._empty_hint = empty
            set_text(
                empty,
                t("没有匹配「{query}」的便签", query=self.search_edit.text().strip())
                if query
                else t("还没有便签，点右上角「新建便签」开始"),
            )
            empty.show()
            self.note_layout.addWidget(empty)
        wanted = {note.id for note in notes}
        for note_id, card in list(self._note_cards.items()):
            if note_id in wanted:
                continue
            card.setParent(None)
            card.deleteLater()
            self._note_cards.pop(note_id, None)
        set_text(
            self.notes_title,
            t("便签 · {shown} / {total}", shown=len(notes), total=total)
            if query
            else t("便签 · {total}", total=total),
        )
        retranslate_tree(self.note_host)

    def _fill_schedule(self) -> None:
        self._last_day = datetime.now().date()
        self._tick_count = getattr(self, "_tick_count", 0)
        self._event_rows = getattr(self, "_event_rows", {})
        now = datetime.now()
        today = now.date()
        horizon = today + timedelta(days=7)
        overdue: list[tuple[datetime, Event]] = []
        buckets: dict[str, list[tuple[datetime, Event]]] = {}
        buckets[t("今天") + " · " + short_date(now)] = []
        for offset in range(1, (horizon - today).days):
            moment = today + timedelta(days=offset)
            buckets[date_label(moment)] = []
        first_key = next(iter(buckets))
        for event in self.app.store.all_events():
            if event.done:
                continue
            target = event.countdown_target()
            if target is None:
                continue
            if target.date() < today:
                overdue.append((target, event))
                continue
            if target.date() >= horizon:
                continue
            key = first_key if target.date() == today else date_label(target)
            buckets.setdefault(key, []).append((target, event))
        self._detach(self.event_layout)
        kept: set[str] = set()
        heads: set[str] = set()
        # 标题标签同样要复用：_detach 只把控件摘出布局，不删控件，
        # 每次新建会在 event_host 下越堆越多。
        self._event_heads = getattr(self, "_event_heads", {})

        def add_head(text: str, obj: str) -> None:
            label = self._event_heads.get(text)
            if label is None:
                label = QLabel(text, self.event_host)
                label.setObjectName(obj)
                self._event_heads[text] = label
            heads.add(text)
            self.event_layout.addWidget(label)

        def add_rows(items: list[tuple[datetime, Event]]) -> None:
            for _, event in sorted(items, key=lambda pair: pair[0]):
                kept.add(event.id)
                row = self._event_rows.get(event.id)
                if row is None:
                    row = EventRow(self, event)
                    self._event_rows[event.id] = row
                else:
                    row.item = event
                    row.refresh()
                self.event_layout.addWidget(row)

        if overdue:
            add_head(t("已过期 · 待处理"), "h2")
            add_rows(overdue)
        for label, items in buckets.items():
            if not items:
                continue
            add_head(label, "h2")
            add_rows(items)
        if self.event_layout.count() == 0:
            empty = getattr(self, "_event_empty", None)
            if empty is None:
                empty = QLabel(t("未来 7 天没有安排，点右上角「新建日程」"), self.event_host)
                empty.setObjectName("hint")
                empty.setAlignment(Qt.AlignCenter)
                self._event_empty = empty
            empty.show()
            self.event_layout.addWidget(empty)
        else:
            empty = getattr(self, "_event_empty", None)
            if empty is not None:
                empty.hide()
        self.event_layout.addStretch(1)
        for event_id, row in list(self._event_rows.items()):
            if event_id in kept:
                continue
            row.setParent(None)
            row.deleteLater()
            self._event_rows.pop(event_id, None)
        for text, label in list(self._event_heads.items()):
            if text in heads:
                continue
            label.setParent(None)
            label.deleteLater()
            self._event_heads.pop(text, None)
        pending = [e for e in self.app.store.all_events() if not e.done]
        set_text(self.dnd_label, t("免打扰中") if self.app.engine.is_dnd() else "")
        set_text(self.schedule_title, t("日程 · {count}", count=len(pending)))
        self._refresh_status()
        retranslate_tree(self.event_host)

    @staticmethod
    def _detach(layout) -> None:
        """只把控件从布局里摘出来，控件本身留着复用。"""
        while layout.count():
            layout.takeAt(0)

    def flash_panel(self) -> None:
        for step in range(6):
            QTimer.singleShot(step * 200, lambda step=step: self._flash_step(step))

    def _flash_step(self, step: int) -> None:
        appearance = CONFIG.appearance
        radius = int(appearance["corner_radius"])
        highlight = step % 2 == 0
        base = float(appearance["opacity"]) * 0.62
        self.sheet.setStyleSheet(
            f"#panelBackdrop{{background: {rgba('#FFFFFF', min(1.0, base + (0.24 if highlight else 0)))};"
            f"border: {2 if highlight else 1}px solid {ACCENT if highlight else rgba('#FFFFFF', 0.92)};"
            f" border-radius: {radius + 6}px;}}"
        )

    def toggle_autostart(self, enabled: bool) -> None:
        if self.app.set_autostart(enabled):
            return
        self.switch_autostart.blockSignals(True)
        self.switch_autostart.setChecked(not enabled)
        self.switch_autostart.blockSignals(False)
        self.app.panel.flash_panel()

    def toggle_clock(self, enabled: bool) -> None:
        CONFIG.set("reminder", "clock_24h", enabled)
        self.refresh()

    def closeEvent(self, event) -> None:
        self.save_size()
        if CONFIG.startup.get("close_to_tray", True):
            self.hide()
            event.ignore()
        else:
            super().closeEvent(event)
