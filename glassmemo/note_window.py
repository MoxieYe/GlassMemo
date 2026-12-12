from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QFrame,
    QPushButton,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .config import CONFIG
from .constants import MAX_NOTE_SIZE, MIN_NOTE_SIZE, PALETTE
from . import platform
from .i18n import plural_s, retranslate_tree, t
from .reminder_time import short_delta
from .storage import Note
from .theme import ACCENT, DANGER, icon, rgba, readable_on
from .widgets import (
    DragArea,
    GlassEffects,
    DragHandle,
    EdgeDrag,
    GripHandle,
    IconButton,
    LayerStack,
    SliderRow,
    SwatchGrid,
    set_style,
)


class NoteWindow(QWidget):
    closed = Signal(str)
    focus_requested = Signal(str)
    reminder_requested = Signal(str, object)

    def __init__(self, note: Note, app, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.note = note
        self.app = app
        self.setWindowTitle(t("{title} · 琉璃便签", title=note.title or t("新便签")))
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_AlwaysStackOnTop, False)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setWindowFlag(Qt.Tool, True)
        self.setMinimumSize(QSize(*MIN_NOTE_SIZE))
        self.setMaximumSize(QSize(*MAX_NOTE_SIZE))
        self.setMouseTracking(True)

        # 折叠/展开时会改最小尺寸，Qt 由此触发的中间 resize 不能写回 note
        self._transitioning = False

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(350)
        self._save_timer.timeout.connect(self._flush_text)

        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(220)
        self._flash_state = 0
        self._flash_timer.timeout.connect(self._flash_step)

        self._build()
        self.apply_geometry(first_show=True)
        self.apply_appearance()
        self.apply_flags()
        self.refresh_countdown()

    def _build(self) -> None:
        self._bg = QWidget(self)
        self._bg.setObjectName("glassBg")
        self._bg.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._effects = GlassEffects(self._bg, shadow_radius=28, shadow_offset=(0, 6), shadow_color=QColor(20, 22, 40, 90))

        self._content = QWidget(self)
        self._content.setAttribute(Qt.WA_TranslucentBackground, True)
        self._content.setObjectName("noteContent")
        layout = QVBoxLayout(self._content)
        layout.setContentsMargins(13, 9, 13, 10)
        layout.setSpacing(6)

        header = QWidget(self._content)
        header.setObjectName("noteHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(5)
        self.drag_handle = DragHandle(header)
        self.drag_handle.setObjectName("noteDragHandle")
        header_layout.addWidget(self.drag_handle)
        self.title_edit = QLineEdit(self.note.title, header)
        self.title_edit.setPlaceholderText("标题…")
        self.title_edit.setFrame(False)
        self.title_edit.setMinimumWidth(40)
        title_font = self.title_edit.font()
        title_font.setPointSize(max(10, int(title_font.pointSize()) + 1))
        title_font.setBold(True)
        self.title_edit.setFont(title_font)
        self.countdown = QLabel("", header)
        self.countdown.setObjectName("countdown")
        self.countdown.setVisible(False)
        self.header_gap = QWidget(header)
        self.header_gap.setObjectName("noteHeaderGap")
        self.header_gap.setCursor(QCursor(Qt.OpenHandCursor))
        self.header_gap.setToolTip("按住拖动便签，双击折叠")

        self.btn_pin = IconButton("pin", "置顶显示", 24, 14)
        self.btn_remind = IconButton("bell", "提醒与日程", 24, 15)
        self.btn_color = IconButton("palette", "便签颜色", 24, 15)
        self.btn_alpha = IconButton("opacity", "透明度", 24, 15)
        self.btn_more = IconButton("more", "更多操作", 24, 15)
        for button in (self.btn_pin, self.btn_remind, self.btn_color, self.btn_alpha, self.btn_more):
            header_layout.addWidget(button)
        header_layout.insertWidget(4, self.countdown)
        header_layout.insertWidget(1, self.title_edit, 1)
        # 标题与按钮之间留一条弹性空白带，作为"随手就能拖"的主区域
        header_layout.insertWidget(2, self.header_gap, 2)
        layout.addWidget(header)

        self.body = QTextEdit(self._content)
        self.body.setPlaceholderText("写点什么…")
        self.body.setFrameShape(QFrame.NoFrame)
        self.body.setAcceptRichText(False)
        self.body.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # 先回填已保存的正文，再连接 textChanged，避免把内容当成新改动写回去
        self.body.setPlainText(self.note.text)
        layout.addWidget(self.body, 1)

        footer = QWidget(self._content)
        footer.setObjectName("noteFooter")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(8)
        self.badge = QLabel("", footer)
        self.badge.setObjectName("noteBadge")
        self.lock_hint = QLabel("🔒 已锁定", footer)
        self.lock_hint.setObjectName("noteBadge")
        self.lock_hint.setVisible(False)
        footer_layout.addWidget(self.badge)
        footer_layout.addStretch(1)
        footer_layout.addWidget(self.lock_hint)
        layout.addWidget(footer)

        self.grip = GripHandle(self._content)
        self._layers = LayerStack(self, self._bg, self._content)
        self._layers.attach_grip(self.grip)
        self.edge_drag = EdgeDrag(self)
        self.edge_drag.moved.connect(self._geometry_changed)

        self.header = header
        self.footer = footer
        # 拖动区：手柄、标题栏空白、底部状态行；锁定时正文整块也可拖
        self.drag = DragArea(self)
        self.drag.add(
            self.drag_handle, self.header_gap, header, footer,
            self.badge, self.lock_hint, self._content,
        )
        self.drag.moved.connect(self._geometry_changed)
        self.drag.double_clicked.connect(self.toggle_collapsed)

        self.title_edit.textChanged.connect(self._text_changed)
        self.body.textChanged.connect(self._text_changed)
        self.title_edit.installEventFilter(self)
        self.body.installEventFilter(self)
        self.title_edit.returnPressed.connect(lambda: self.body.setFocus())

        self.btn_pin.clicked.connect(self.toggle_pinned)
        self.btn_remind.clicked.connect(self.open_reminders)
        self.btn_color.clicked.connect(self.open_colors)
        self.btn_alpha.clicked.connect(self.open_opacity)
        self.btn_more.clicked.connect(self.open_menu)
        header.setContextMenuPolicy(Qt.CustomContextMenu)
        header.customContextMenuRequested.connect(lambda pos: self.open_menu(self.mapToGlobal(pos)))
        self._content.setContextMenuPolicy(Qt.CustomContextMenu)
        self._content.customContextMenuRequested.connect(lambda pos: self.open_menu(self.mapToGlobal(pos)))

        self._popup: QWidget | None = None
        retranslate_tree(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Return, Qt.Key_Enter) and event.modifiers() & Qt.ControlModifier:
                # 写完即存：保留快捷键，但不再顺手关闭窗口
                self._flush_text()
                self.refresh_countdown()
                return True
            if key == Qt.Key_Escape:
                self.close_window()
                return True
        elif event.type() == QEvent.FocusOut:
            # 焦点离开标题/正文就立即落盘，不用等 350ms 去抖或手动保存
            self._flush_text()
        return super().eventFilter(watched, event)

    def changeEvent(self, event) -> None:
        # 点击桌面或其它应用时也立即保存，避免“写完了但没关窗口”丢最后一段
        if event.type() == QEvent.ActivationChange and not self.isActiveWindow():
            self._flush_text()
        super().changeEvent(event)

    def apply_geometry(self, first_show: bool = False) -> None:
        note = self.note
        width = 240 if note.collapsed else note.width
        height = 62 if note.collapsed else note.height
        # 多显示器下按便签上次所在位置找屏幕，不要总是拉回主屏
        screen = QGuiApplication.screenAt(QPoint(note.x, note.y)) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen else None
        x, y = note.x, note.y
        fresh = note.x <= 0 and note.y <= 0
        if first_show and area is not None and fresh:
            offset = (len(self.app.store.notes) - 1) * 26
            x = area.right() - 320 + offset
            y = area.top() + 90 + offset
            x = max(area.left() + 10, min(x, area.right() - width - 10))
            y = max(area.top() + 10, min(y, area.bottom() - height - 10))
        x = max(area.left() + 8, min(x, area.right() - width - 8)) if area else x
        y = max(area.top() + 8, min(y, area.bottom() - height - 8)) if area else y
        self.setGeometry(x, y, width, height)
        if first_show and fresh:
            self.app.store.update_note(note.id, geometry=True)

    def geometry_changed(self) -> None:
        self._geometry_changed()

    def _geometry_changed(self) -> None:
        if self.isCollapsed or self._transitioning:
            return
        self.note.x = self.x()
        self.note.y = self.y()
        self.note.width = self.width()
        self.note.height = self.height()
        self.app.store.update_note(self.note.id, geometry=True)

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        self._geometry_changed()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layers.sync()
        self.edge_drag.sync()
        self._geometry_changed()
        self._apply_glass_effects()
        if hasattr(self, "badge"):
            self.refresh_countdown()

    def current_color(self) -> str:
        return self.note.color

    def current_opacity(self) -> float:
        if self.note.opacity is not None:
            value = float(self.note.opacity)
        else:
            value = float(CONFIG.appearance["opacity"])
        return max(0.35, min(1.0, value))

    def adopt_note(self, note: Note) -> None:
        """导入/替换数据后，让已打开的窗口绑定到存储里的新 Note 对象。"""
        if note is self.note:
            return
        self._save_timer.stop()
        self.note = note
        self.setWindowTitle(t("{title} · 琉璃便签", title=note.title or t("新便签")))
        for widget in (self.title_edit, self.body):
            widget.blockSignals(True)
        try:
            self.title_edit.setText(note.title)
            self.body.setPlainText(note.text)
        finally:
            for widget in (self.title_edit, self.body):
                widget.blockSignals(False)
        self.apply_flags()
        self.apply_geometry()
        self.apply_appearance()
        self.refresh_countdown()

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

    def apply_appearance(self) -> None:
        appearance = CONFIG.appearance
        opacity = self.current_opacity()
        color = self.current_color()
        radius = int(appearance["corner_radius"])
        border = rgba("#FFFFFF", min(0.9, opacity + 0.18))
        set_style(
            self._bg,
            f"#glassBg{{background: {rgba(color, opacity)}; border: 1px solid {border};"
            f" border-radius: {radius}px;}}"
        )
        self._layers.sync()
        set_style(
            self._content,
            "#noteContent{background: transparent;}"
            "#noteHeader{background: transparent;}"
            "#noteFooter{background: transparent;}"
        )
        # 直接设在控件上，避免全局 QSS 的同名 QTextEdit/QLineEdit 规则继续生效，
        # 在便签正文外画出一圈白色边框和内边距
        text_color = readable_on(color)
        set_style(
            self.body,
            f"QTextEdit{{background: transparent; border: none; border-radius: 0px;"
            f" color: {text_color};}}",
        )
        set_style(
            self.title_edit,
            f"QLineEdit{{background: transparent; border: none; border-radius: 0px;"
            f" padding: 0px; color: {text_color};}}",
        )
        hint_css = f"color: {rgba('#3A3A46', 0.6)}; background: transparent; font-size: 11px;"
        set_style(self.countdown, f"color: {rgba('#3A3A46', 0.55)}; background: transparent; font-size: 11px;")
        set_style(self.badge, hint_css)
        set_style(self.lock_hint, hint_css)
        self.drag_handle.set_tint(rgba("#3A3A46", 0.42))
        set_style(
            self,
            f"#noteHeader QPushButton{{background: transparent; border: none; border-radius: 11px;}}"
            f"#noteHeader QPushButton:hover{{background: {rgba('#FFFFFF', 0.45)};}}"
        )
        self._apply_glass_effects()
        font = self.body.font()
        base = self.note.font_size or int(appearance["font_size"])
        font.setPointSize(base)
        self.body.setFont(font)
        title_font = self.title_edit.font()
        title_font.setPointSize(base + 1)
        title_font.setBold(True)
        self.title_edit.setFont(title_font)
        self._apply_collapsed_state()

    def apply_flags(self) -> None:
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.note.pinned:
            flags |= Qt.WindowStaysOnTopHint
        if self.note.locked:
            flags |= Qt.WindowDoesNotAcceptFocus
        if self.windowFlags() != flags:
            visible = self.isVisible()
            geometry = self.geometry()
            super().setWindowFlags(flags)
            if visible:
                self.setGeometry(geometry)
                self.show()
        self._sync_lock()

    def _sync_lock(self) -> None:
        locked = self.note.locked
        self.body.setReadOnly(locked)
        self.title_edit.setReadOnly(locked)
        self.lock_hint.setVisible(locked and not self.isCollapsed)
        self.btn_pin.setEnabled(not locked)
        # 锁定后不能编辑，正文整块变成拖动区；解锁时还回文字编辑
        if locked:
            self.drag.add(self.body, force=True)
        else:
            self.drag.remove(self.body)

    def refresh_countdown(self) -> None:
        if self.isCollapsed:
            pair = self.app.store.next_reminder(self.note)
            text = f"⏰ {short_delta(pair[0])}" if pair else "·"
            self.badge.setText(text)
            self.countdown.setVisible(False)
            return
        pair = self.app.store.next_reminder(self.note)
        count = len([item for item in self.note.reminders if item.enabled])
        header_fits = self.width() >= 280
        if pair and header_fits:
            self.countdown.setText(f"⏰ {short_delta(pair[0])}")
            self.countdown.setVisible(True)
        else:
            self.countdown.setVisible(False)
        stamp = self.note.updated.strftime("%H:%M")
        if count:
            self.badge.setText(t("{count} 个提醒 · {stamp}", count=count, stamp=stamp, count_s=plural_s(count)))
        else:
            self.badge.setText(stamp)
        if pair and not header_fits:
            # 窄便签放不下标题栏倒计时，改到底部状态行；空间有限时不再挤更新时间
            delta = short_delta(pair[0])
            if count:
                self.badge.setText(
                    t(
                        "{count} 个提醒 · {delta}",
                        count=count,
                        count_s=plural_s(count),
                        delta=delta,
                    )
                )
            else:
                self.badge.setText(delta)

    def _text_changed(self) -> None:
        self._save_timer.start()

    def _flush_text(self) -> None:
        self._save_timer.stop()
        title = self.title_edit.text()
        text = self.body.toPlainText()
        # 从 store 取当前对象再写：导入同 id 便签后 store 里已是新对象，
        # 直接写 self.note 会把内容落在没人引用的旧对象上，用户输入就丢了
        note = self.app.store.notes.get(self.note.id, self.note)
        if title != note.title or text != note.text:
            note.title = title
            note.text = text
            self.note = note
            self.setWindowTitle(t("{title} · 琉璃便签", title=title or t("新便签")))
            self.app.store.update_note(self.note.id)
            # 正文改完直接落盘，不再等存储层那一圈去抖，避免误关程序时丢字
            self.app.store.flush()
        self.refresh_countdown()

    def toggle_pinned(self) -> None:
        self.note.pinned = not self.note.pinned
        self.app.store.update_note(self.note.id)
        self.apply_flags()
        self.badge.setToolTip(t("已置顶") if self.note.pinned else t("取消置顶"))

    def toggle_locked(self) -> None:
        self.note.locked = not self.note.locked
        self.app.store.update_note(self.note.id)
        self.apply_flags()

    def toggle_collapsed(self) -> None:
        if self.isCollapsed:
            self._geometry_changed()
        self.note.collapsed = not self.note.collapsed
        self._transitioning = True
        try:
            self.app.store.update_note(self.note.id, geometry=True)
            # 先放开最小尺寸再改几何，否则折叠高度会被展开态的最小高度顶住
            self._apply_collapsed_state()
            self.apply_geometry()
            self.apply_appearance()
            self.refresh_countdown()
        finally:
            self._transitioning = False
        if not self.note.collapsed:
            self.raise_()
            self.activateWindow()

    @property
    def isCollapsed(self) -> bool:
        return bool(self.note.collapsed)

    def _apply_collapsed_state(self) -> None:
        collapsed = self.isCollapsed
        self.body.setVisible(not collapsed)
        self.setMinimumSize(QSize(150, 48) if collapsed else QSize(*MIN_NOTE_SIZE))
        self.grip.setVisible(not collapsed)
        label_color = readable_on(self.current_color())
        self.title_edit.setMaximumHeight(24)
        self.badge.setStyleSheet(f"color: {rgba(label_color, 0.75)}; background: transparent; font-size: 12px;")

    def open_menu(self, position: QPoint | None = None) -> None:
        menu = QMenu(self)
        anchor = position or self.mapToGlobal(QPoint(self.width() - 26, 26))
        pin_action = QAction(icon("pin", ACCENT, 16), "取消置顶" if self.note.pinned else "置顶显示", menu)
        pin_action.triggered.connect(self.toggle_pinned)
        lock_action = QAction(icon("lock", ACCENT, 16), "解锁" if self.note.locked else "锁定便签", menu)
        lock_action.triggered.connect(self.toggle_locked)
        collapse_action = QAction(icon("note_small", ACCENT, 16), "展开便签" if self.isCollapsed else "折叠便签", menu)
        collapse_action.triggered.connect(self.toggle_collapsed)
        dup_action = QAction(icon("copy", ACCENT, 16), "复制一份", menu)
        dup_action.triggered.connect(lambda: self.app.duplicate_note(self.note.id))
        color_action = QAction(icon("palette", ACCENT, 16), "更换颜色…", menu)
        color_action.triggered.connect(self.open_colors)
        alpha_action = QAction(icon("opacity", ACCENT, 16), "调整透明度…", menu)
        alpha_action.triggered.connect(self.open_opacity)
        global_action = QAction(icon("windows", ACCENT, 16), "应用到所有便签", menu)
        global_action.triggered.connect(lambda: self.app.apply_color_all(self.note.color))
        delete_action = QAction(icon("trash", DANGER, 16), "删除便签", menu)
        delete_action.triggered.connect(lambda: self.app.delete_note(self.note.id))
        for action in (pin_action, lock_action, collapse_action, dup_action, color_action, alpha_action):
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction(global_action)
        menu.addAction(delete_action)
        retranslate_tree(menu)
        menu.exec(anchor)

    def open_colors(self) -> None:
        if self._popup:
            self._popup.close()
        popup = QWidget(self, Qt.Popup | Qt.FramelessWindowHint)
        popup.setAttribute(Qt.WA_TranslucentBackground, True)
        popup.setAttribute(Qt.WA_ShowWithoutActivating, True)
        layout = QVBoxLayout(popup)
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(8)
        title = QLabel("便签颜色")
        title.setStyleSheet("background: transparent; font-weight: 600;")
        layout.addWidget(title)
        grid = SwatchGrid(PALETTE)
        grid.select(self.note.color)
        grid.colorPicked.connect(self.pick_color)
        layout.addWidget(grid)
        row = QHBoxLayout()
        row.setSpacing(6)
        apply_all = QPushButton("应用到全部")
        apply_all.setObjectName("chip")
        apply_all.setCursor(QCursor(Qt.PointingHandCursor))
        apply_all.clicked.connect(lambda: (self.pick_color(self.note.color), self.app.apply_color_all(self.note.color)))
        custom = QPushButton("自定义…")
        custom.setObjectName("chip")
        custom.setCursor(QCursor(Qt.PointingHandCursor))
        custom.clicked.connect(self.pick_custom_color)
        reset_alpha = QPushButton("恢复默认透明")
        reset_alpha.setObjectName("chip")
        reset_alpha.setCursor(QCursor(Qt.PointingHandCursor))
        reset_alpha.clicked.connect(self.reset_opacity)
        for widget in (apply_all, custom, reset_alpha):
            row.addWidget(widget)
        row.addStretch(1)
        layout.addLayout(row)
        popup.setStyleSheet("QWidget{background: transparent;}")
        popup.adjustSize()
        self._attach_popup_backdrop(popup)
        retranslate_tree(popup)
        popup.show()
        self._popup = popup
        screen = QGuiApplication.screenAt(self.mapToGlobal(self.rect().center())) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = self.x() + self.width() - popup.width()
        y = self.y() + 34
        x = max(area.left() + 4, min(x, area.right() - popup.width() - 4))
        y = max(area.top() + 4, min(y, area.bottom() - popup.height() - 4))
        popup.move(x, y)

    def _attach_popup_backdrop(self, popup: QWidget) -> None:
        backdrop = QWidget(popup)
        backdrop.setObjectName("popupBg")
        radius = int(CONFIG.appearance["corner_radius"]) + 2
        backdrop.setStyleSheet(
            f"#popupBg{{background: {rgba('#FFFFFF', 0.96)};"
            f"border: 1px solid rgba(255,255,255,0.75); border-radius: {radius}px;}}"
        )
        backdrop.setGeometry(0, 0, popup.width(), popup.height())
        backdrop.lower()

    def pick_color(self, value: str) -> None:
        self.note.color = value
        self.app.store.update_note(self.note.id)
        self.apply_appearance()
        self.app.refresh_panel()
        if self._popup:
            self._popup.close()
            self._popup = None

    def pick_custom_color(self) -> None:
        picker = QColorDialog(QColor(self.note.color), self)
        picker.setWindowTitle(t("选择便签颜色"))
        picker.setOption(QColorDialog.ShowAlphaChannel, False)
        if picker.exec():
            self.pick_color(picker.currentColor().name().upper())

    def open_opacity(self) -> None:
        if self._popup:
            self._popup.close()
        popup = QWidget(self, Qt.Popup | Qt.FramelessWindowHint)
        popup.setAttribute(Qt.WA_TranslucentBackground, True)
        popup.setAttribute(Qt.WA_ShowWithoutActivating, True)
        layout = QVBoxLayout(popup)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(8)
        heading = QLabel("便签透明度")
        heading.setStyleSheet("background: transparent; font-weight: 600;")
        layout.addWidget(heading)
        slider = SliderRow("本便签", 35, 100, int(self.current_opacity() * 100), "%")
        slider.set_value(int(self.current_opacity() * 100))
        slider.valueChanged.connect(self.apply_opacity)
        layout.addWidget(slider)
        follow = QCheckBox("跟随全局设置")
        follow.setStyleSheet("background: transparent;")
        follow.setChecked(self.note.opacity is None)
        follow.toggled.connect(self.set_follow_global)
        layout.addWidget(follow)
        use_global = QPushButton("使用全局值")
        use_global.setObjectName("chip")
        use_global.setCursor(QCursor(Qt.PointingHandCursor))
        use_global.clicked.connect(self.reset_opacity)
        layout.addWidget(use_global, 0, Qt.AlignLeft)
        popup.setStyleSheet("QWidget{background: transparent;}")
        popup.adjustSize()
        self._attach_popup_backdrop(popup)
        retranslate_tree(popup)
        popup.show()
        self._popup = popup
        area = (QGuiApplication.screenAt(self.mapToGlobal(self.rect().center())) or QGuiApplication.primaryScreen()).availableGeometry()
        x = max(area.left() + 4, min(self.x() + self.width() - popup.width(), area.right() - popup.width() - 4))
        y = max(area.top() + 4, min(self.y() + 34, area.bottom() - popup.height() - 4))
        popup.move(x, y)

    def apply_opacity(self, value: float) -> None:
        self.note.opacity = max(0.35, min(1.0, value / 100))
        self.app.store.update_note(self.note.id)
        self.apply_appearance()

    def set_follow_global(self, checked: bool) -> None:
        if checked:
            self.note.opacity = None
        else:
            self.note.opacity = float(CONFIG.appearance["opacity"])
        self.app.store.update_note(self.note.id)
        self.apply_appearance()

    def reset_opacity(self) -> None:
        self.note.opacity = None
        self.app.store.update_note(self.note.id)
        self.apply_appearance()
        if self._popup:
            self._popup.close()
            self._popup = None

    def open_reminders(self) -> None:
        self.reminder_requested.emit(self.note.id, self)


    def event(self, ev) -> bool:
        # Qt 映射窗口时会重建原生窗口，之前设的 KWin 磨砂属性会随之丢失
        if ev.type() == QEvent.WinIdChange:
            QTimer.singleShot(0, self._apply_glass_effects)
        elif ev.type() == QEvent.WindowDeactivate:
            # 切到桌面/其它应用时立即保存，不依赖激活状态判断
            self._flush_text()
        return super().event(ev)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._layers.sync()
        self.edge_drag.sync()
        self._apply_glass_effects()

    def close_window(self) -> None:
        # closeEvent 里已经统一做保存与几何回写，这里不要再重复一遍
        self.close()

    def closeEvent(self, event) -> None:
        self._flush_text()
        self.app.store.update_note(self.note.id, geometry=True)
        self.closed.emit(self.note.id)
        super().closeEvent(event)

    def flash(self, rounds: int = 6) -> None:
        self._flash_state = rounds * 2
        if not self.isVisible():
            self.show()
        self.raise_()
        self._flash_timer.start()

    def _flash_step(self) -> None:
        self._flash_state -= 1
        if self._flash_state <= 0:
            self._flash_timer.stop()
            self.apply_appearance()
            return
        highlighted = self._flash_state % 2 == 1
        appearance = CONFIG.appearance
        opacity = self.current_opacity()
        color = self.current_color()
        if highlighted:
            self._bg.setStyleSheet(
                f"#glassBg{{background: {rgba(color, min(1.0, opacity + 0.18))};"
                f" border: 2px solid {ACCENT}; border-radius: {int(appearance['corner_radius'])}px;}}"
            )
            self.body.setStyleSheet(
                f"QTextEdit{{background: transparent; border: none; border-radius: 0px;"
                f" color: {readable_on(color)};}}"
            )
        else:
            self.apply_appearance()
