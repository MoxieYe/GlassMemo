from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta

from PySide6.QtCore import QEvent, QSize, Qt, QTime, QTimer, QUrl
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFontComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from .config import CONFIG
from . import platform
from .constants import APP_VERSION, BASE_DIR, DATA_DIR, LEAD_MINUTE_OPTIONS, NOTES_FILE, PALETTE
from .i18n import LANGUAGES, plural_s, retranslate_tree, t
from .reminder import describe
from .storage import Event, Note
from .theme import ACCENT, TEXT_SUB, icon, rgba, readable_on
from .widgets import Card, FormRow, GlassEffects, GripHandle, IconButton, LayerStack, SliderRow, Switch, SwatchGrid

TAB_KEYS = ["appearance", "reminder", "startup", "data"]


class PreviewNote(QFrame):
    def __init__(self, settings_dialog) -> None:
        super().__init__(settings_dialog)
        self.dialog = settings_dialog
        # 跟随预览栏宽度伸缩，拖动分隔条时能真实反映便签大小
        self.setMinimumSize(184, 132)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(13, 10, 13, 10)
        layout.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(6)
        self.title = QLabel("会议记录", self)
        self.title.setStyleSheet("font-weight: 700; background: transparent;")
        self.bell = QLabel("⏰", self)
        self.bell.setStyleSheet("background: transparent;")
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.bell)
        layout.addLayout(head)
        self.body_text = QLabel("琉璃半透明便签\n今天 15:30 项目评审\n记得带上上周的报表", self)
        self.body_text.setWordWrap(True)
        self.body_text.setStyleSheet("background: transparent; font-size: 12px;")
        layout.addWidget(self.body_text, 1)

    def refresh(self) -> None:
        appearance = CONFIG.appearance
        color = appearance["note_color"]
        radius = int(appearance["corner_radius"])
        self.setStyleSheet(
            f"QFrame{{background: {rgba(color, float(appearance['opacity']))};"
            f"border: 1px solid rgba(255,255,255,0.8); border-radius: {radius}px;}}"
        )
        self.title.setStyleSheet(f"font-weight: 700; background: transparent; color: {readable_on(color)};")
        self.body_text.setStyleSheet(f"background: transparent; color: {rgba(readable_on(color), 0.85)}; font-size: 12px;")
        self.bell.setStyleSheet(f"background: transparent; color: {rgba(readable_on(color), 0.6)};")


class SettingsDialog(QDialog):
    def __init__(self, app) -> None:
        super().__init__(None)
        self.app = app
        self.setWindowTitle(t("琉璃便签 · 总设置"))
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(False)
        self.setMinimumSize(760, 520)
        self.resize(self._restored_size(880, 580))
        self._build()
        self.load_values()
        self.select_tab("appearance")
        screen = self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(
                max(area.left() + 20, min(area.center().x() - self.width() // 2, area.right() - self.width() - 20)),
                max(area.top() + 20, min(area.center().y() - self.height() // 2, area.bottom() - self.height() - 20)),
            )

    def _restored_size(self, fallback_w: int, fallback_h: int) -> QSize:
        """按上次记住的尺寸打开，并夹在屏幕可用范围内。"""
        try:
            width = int(CONFIG.get("panel", "settings_width", fallback_w))
            height = int(CONFIG.get("panel", "settings_height", fallback_h))
        except (TypeError, ValueError):
            width, height = fallback_w, fallback_h
        width, height = max(760, width), max(520, height)
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            width = min(width, max(760, area.width() - 40))
            height = min(height, max(520, area.height() - 40))
        return QSize(width, height)

    def _build(self) -> None:
        self.sheet = QWidget(self)
        self.sheet.setObjectName("settingsBackdrop")
        self._effects = GlassEffects(self.sheet, shadow_radius=40, shadow_offset=(0, 12), shadow_color=QColor(20, 22, 40, 130))
        self.content = QWidget(self)
        self.content.setObjectName("settingsContent")
        self._layers = LayerStack(self, self.sheet, self.content)
        root = QHBoxLayout(self.content)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        rail = QFrame(self.sheet)
        rail.setObjectName("settingsRail")
        rail.setFixedWidth(176)
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(14, 18, 14, 16)
        rail_layout.setSpacing(4)
        logo = QLabel("琉璃便签", rail)
        logo.setObjectName("h1")
        rail_layout.addWidget(logo)
        sub = QLabel("总设置面板", rail)
        sub.setObjectName("sub")
        rail_layout.addWidget(sub)
        rail_layout.addSpacing(14)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for index, (key, label, icon_name) in enumerate(
            [("appearance", "外观与颜色", "palette"), ("reminder", "提醒与日程", "bell"), ("startup", "启动与托盘", "power"), ("data", "数据管理", "note")]
        ):
            button = QPushButton("  " + label, rail)
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setCursor(QCursor(Qt.PointingHandCursor))
            button.setIcon(icon(icon_name, ACCENT, 16))
            button.setIconSize(QSize(16, 16))
            self.nav_group.addButton(button, index)
            rail_layout.addWidget(button)
            setattr(self, f"nav_{key}", button)
        rail_layout.addStretch(1)
        version = QLabel(f"v{APP_VERSION}", rail)
        version.setObjectName("hint")
        rail_layout.addWidget(version)
        root.addWidget(rail)

        right = QFrame(self.sheet)
        right.setObjectName("settingsBody")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(20, 18, 20, 16)
        right_layout.setSpacing(12)
        head = QHBoxLayout()
        self.page_title = QLabel("外观与颜色", right)
        self.page_title.setObjectName("h1")
        head.addWidget(self.page_title)
        head.addStretch(1)
        self.hint_label = QLabel("", right)
        self.hint_label.setObjectName("sub")
        head.addWidget(self.hint_label)
        close = IconButton("close", "关闭设置", 30, 16)
        close.clicked.connect(self.close)
        head.addWidget(close)
        right_layout.addLayout(head)

        self.stack = QStackedWidget(right)
        self.stack.addWidget(self._page_appearance())
        self.stack.addWidget(self._page_reminder())
        self.stack.addWidget(self._page_startup())
        self.stack.addWidget(self._page_data())
        right_layout.addWidget(self.stack, 1)
        root.addWidget(right, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.status = QLabel("", right)
        self.status.setObjectName("sub")
        footer.addWidget(self.status)
        footer.addStretch(1)
        self.reset_button = QPushButton("恢复本页默认")
        self.reset_button.setCursor(QCursor(Qt.PointingHandCursor))
        self.reset_button.clicked.connect(self._reset_current)
        footer.addWidget(self.reset_button)
        done = QPushButton("完成")
        done.setObjectName("primary")
        done.setCursor(Qt.PointingHandCursor)
        done.clicked.connect(self.close)
        footer.addWidget(done)
        right_layout.addLayout(footer)
        self.grip = self._grip(self.content)
        self._layers.attach_grip(self.grip)
        self._layers.sync()

        self.nav_group.idClicked.connect(lambda index: self.select_tab(TAB_KEYS[index]))
        retranslate_tree(self)

    def _grip(self, parent: QWidget) -> QWidget:
        return GripHandle(parent)

    def _apply_sheet_style(self) -> None:
        opacity = float(CONFIG.appearance["opacity"])
        radius = int(CONFIG.appearance["corner_radius"]) + 6
        self.sheet.setStyleSheet(
            f"#settingsBackdrop{{background: {rgba('#FFFFFF', opacity * 0.66)};"
            f" border: 1px solid {rgba('#FFFFFF', min(0.92, opacity + 0.2))}; border-radius: {radius}px;}}"
        )
        self.content.setStyleSheet(
            f"#settingsContent{{background: transparent;}}"
            f"#settingsRail{{background: {rgba('#FFFFFF', 0.34)}; border-top-left-radius: {radius}px;"
            f" border-bottom-left-radius: {radius}px;}}"
            f"#settingsBody{{background: transparent;}}"
            f"QScrollArea{{background: transparent; border: none;}}"
            f"#scrollInner{{background: transparent;}}"
        )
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

    def appearance_split_ratio(self) -> float:
        try:
            value = float(CONFIG.get("panel", "appearance_split_ratio", 0.74))
        except (TypeError, ValueError):
            return 0.74
        return min(0.92, max(0.08, value))

    def restore_appearance_split(self) -> None:
        split = getattr(self, "appearance_split", None)
        if split is None:
            return
        usable = split.width() - split.handleWidth()
        if usable <= 0:
            return
        ratio = self.appearance_split_ratio()
        # 预览栏不参与伸缩：窗口变大时把多出来的空间全部让给设置区，
        # 这样「预览调到最小」之后拉大窗口，预览不会被重新撑大。
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)
        split.setSizes([int(usable * ratio), int(usable * (1 - ratio))])

    def _save_appearance_split(self, *_args) -> None:
        split = getattr(self, "appearance_split", None)
        if split is None:
            return
        sizes = split.sizes()
        usable = sum(sizes)
        if usable <= 0:
            return
        ratio = min(0.92, max(0.08, sizes[0] / usable))
        CONFIG.set("panel", "appearance_split_ratio", round(ratio, 3), save=False)
        CONFIG.save()
        # 预览栏保持用户设定的宽度，窗口多出来的空间一律给设置区
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._layers.sync()
        self._apply_glass_effects()
        if self.current_key() == "appearance":
            QTimer.singleShot(0, self.restore_appearance_split)

    def select_tab(self, key: str) -> None:
        if key not in TAB_KEYS:
            key = "appearance"
        index = TAB_KEYS.index(key)
        self.stack.setCurrentIndex(index)
        self.nav_group.button(index).setChecked(True)
        self.page_title.setText(self.nav_group.button(index).text().strip())
        if key == "appearance":
            self.preview.refresh()
        elif key == "reminder":
            self.refresh_events()
        elif key == "data":
            self.refresh_data_page()
        # 数据页没有“默认值”可恢复，隐藏按钮避免误点
        self.reset_button.setVisible(key != "data")
        self._apply_sheet_style()

    def current_key(self) -> str:
        return TAB_KEYS[self.stack.currentIndex()]

    def _scroll_page(self, layout_owner: QWidget) -> tuple[QWidget, QVBoxLayout]:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        inner.setObjectName("scrollInner")
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(2, 2, 8, 2)
        layout.setSpacing(12)
        area.setWidget(inner)
        return area, layout

    def _page_appearance(self) -> QWidget:
        host = QWidget()
        outer = QHBoxLayout(host)
        outer.setContentsMargins(0, 0, 0, 0)
        # 设置项与实时预览之间用分隔条隔开，占比可拖动并记住
        split = QSplitter(Qt.Horizontal)
        split.setObjectName("settingsSplitter")
        split.setChildrenCollapsible(False)
        split.setHandleWidth(10)
        split.setOpaqueResize(False)
        split.splitterMoved.connect(self._save_appearance_split)
        outer.addWidget(split)
        area, body = self._scroll_page(split)
        # 保证设置项始终可操作，预览栏也不会被拖成一条缝
        area.setMinimumWidth(340)
        split.addWidget(area)

        general = Card()
        general.body.addWidget(QLabel("玻璃质感"))
        self.slider_opacity = SliderRow("整体透明度", 35, 100, int(float(CONFIG.appearance["opacity"]) * 100), "%")
        self.slider_opacity.valueChanged.connect(lambda value: self._set_appearance("opacity", value / 100))
        general.body.addWidget(self.slider_opacity)
        self.slider_radius = SliderRow("圆角大小", 0, 26, int(CONFIG.appearance["corner_radius"]), " px")
        self.slider_radius.valueChanged.connect(lambda value: self._set_appearance("corner_radius", int(value)))
        general.body.addWidget(self.slider_radius)
        self.slider_blur = SliderRow("模糊强度", 0, 60, int(CONFIG.appearance["blur_radius"]))
        self.slider_blur.valueChanged.connect(lambda value: self._set_appearance("blur_radius", int(value)))
        self.slider_blur.setEnabled(not platform.kwin_blur_available())
        general.body.addWidget(self.slider_blur)
        self.switch_blur = Switch("启用毛玻璃模糊", bool(CONFIG.appearance["blur_enabled"]))
        self.switch_blur.toggled.connect(lambda value: self._set_appearance("blur_enabled", value))
        general.body.addWidget(self.switch_blur)
        hint = QLabel(
            t(
                "模糊后端：{backend}。{detail}",
                backend=t(platform.backend_name()),
                detail=t(
                    "模糊强度由 Plasma「桌面效果 → 模糊」统一控制。"
                    if platform.kwin_blur_available()
                    else "模糊强度在此桌面由应用自身模拟。"
                ),
            )
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {TEXT_SUB}; font-size: 11px;")
        general.body.addWidget(hint)
        self.switch_shadow = Switch("窗口投影", bool(CONFIG.appearance["shadow_enabled"]))
        self.switch_shadow.toggled.connect(lambda value: self._set_appearance("shadow_enabled", value))
        general.body.addWidget(self.switch_shadow)
        general.body.addSpacing(6)

        typography = Card()
        typography.body.addWidget(QLabel("文字"))
        self.font_edit = QFontComboBox()
        # 允许横向压缩，窄栏时设置区才不会被撑出横向滚动条
        self.font_edit.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.font_edit.setMinimumWidth(90)
        self.font_edit.setCurrentFont(QFont(CONFIG.appearance["font_family"]))
        self.font_edit.currentFontChanged.connect(lambda font: self._set_appearance("font_family", font.family()))
        row = FormRow("全局字体", self.font_edit, hint="影响主控面板与设置面板，便签正文使用同样字体")
        typography.body.addWidget(row)
        self.slider_font = SliderRow("字号", 11, 26, int(CONFIG.appearance["font_size"]), " px")
        self.slider_font.valueChanged.connect(lambda value: self._set_appearance("font_size", int(value)))
        typography.body.addWidget(self.slider_font)
        body.addWidget(general)
        body.addWidget(typography)

        colors = Card()
        colors.body.addWidget(QLabel("便签颜色"))
        self.swatch_grid = SwatchGrid(PALETTE)
        self.swatch_grid.colorPicked.connect(self._set_note_color)
        colors.body.addWidget(self.swatch_grid)
        color_row = QHBoxLayout()
        color_row.setSpacing(6)
        custom = QPushButton("自定义颜色…")
        custom.setObjectName("chip")
        custom.setCursor(QCursor(Qt.PointingHandCursor))
        custom.clicked.connect(self._pick_custom_color)
        color_row.addWidget(custom)
        apply_all = QPushButton("应用到所有便签")
        apply_all.setObjectName("chip")
        apply_all.setCursor(QCursor(Qt.PointingHandCursor))
        apply_all.clicked.connect(self._apply_color_all)
        color_row.addWidget(apply_all)
        color_row.addStretch(1)
        colors.body.addLayout(color_row)
        self.color_preview = QLabel("", colors)
        self.color_preview.setFixedHeight(24)
        self.color_preview.setObjectName("colorBar")
        colors.body.addWidget(self.color_preview)
        body.addWidget(colors)
        body.addStretch(1)

        preview_host = Card()
        preview_host.body.addWidget(QLabel("实时预览"))
        self.preview = PreviewNote(self)
        preview_host.body.addWidget(self.preview, 1)
        tip = QLabel("预览使用当前全局设置。便签可单独设置颜色与透明度，右键便签 → 更换颜色 / 调整透明度。")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        preview_host.body.addWidget(tip)
        preview_host.setMinimumWidth(210)
        split.addWidget(preview_host)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        # collapsible 只能通过属性设置，且要在 addWidget 之后才生效
        split.widget(0).setProperty("collapsible", False)
        split.widget(1).setProperty("collapsible", False)
        self.appearance_split = split
        QTimer.singleShot(0, self.restore_appearance_split)
        return host

    def _page_reminder(self) -> QWidget:
        host = QWidget()
        area, body = self._scroll_page(host)
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(area)

        trigger = Card()
        trigger.body.addWidget(QLabel("提醒方式"))
        self.switch_reminder = Switch("启用提醒", bool(CONFIG.reminder["enabled"]))
        self.switch_reminder.toggled.connect(lambda value: self._set_reminder("enabled", value))
        trigger.body.addWidget(self.switch_reminder)
        self.switch_notify = Switch("系统通知", bool(CONFIG.reminder["notify"]))
        self.switch_notify.toggled.connect(lambda value: self._set_reminder("notify", value))
        trigger.body.addWidget(self.switch_notify)
        self.switch_flash = Switch("便签高亮闪烁", bool(CONFIG.reminder["flash"]))
        self.switch_flash.toggled.connect(lambda value: self._set_reminder("flash", value))
        trigger.body.addWidget(self.switch_flash)
        self.switch_beep = Switch("提示音", bool(CONFIG.reminder["beep"]))
        self.switch_beep.toggled.connect(lambda value: self._set_reminder("beep", value))
        trigger.body.addWidget(self.switch_beep)
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        test = QPushButton("发送测试提醒")
        test.setObjectName("chip")
        test.setCursor(Qt.PointingHandCursor)
        test.clicked.connect(self._test_reminder)
        test_sys = QPushButton("测试系统通知")
        test_sys.setObjectName("chip")
        test_sys.setCursor(Qt.PointingHandCursor)
        test_sys.clicked.connect(lambda: self.app.tray._test_notification())
        buttons.addWidget(test)
        buttons.addWidget(test_sys)
        buttons.addStretch(1)
        trigger.body.addLayout(buttons)
        body.addWidget(trigger)

        defaults = Card()
        defaults.body.addWidget(QLabel("新提醒默认值"))
        self.lead_edit = QComboBox()
        for minutes in LEAD_MINUTE_OPTIONS:
            self.lead_edit.addItem(t("准时提醒") if minutes == 0 else t("提前 {n} 分钟", n=minutes), minutes)
        index = self.lead_edit.findData(int(CONFIG.reminder["default_lead_minutes"]))
        self.lead_edit.setCurrentIndex(max(0, index))
        self.lead_edit.currentIndexChanged.connect(
            lambda: self._set_reminder("default_lead_minutes", int(self.lead_edit.currentData()))
        )
        defaults.body.addWidget(FormRow("默认提前量", self.lead_edit))
        self.switch_dnd = Switch("启用夜间免打扰", bool(CONFIG.reminder["do_not_disturb_enabled"]))
        self.switch_dnd.toggled.connect(lambda value: self._set_reminder("do_not_disturb_enabled", value))
        defaults.body.addWidget(self.switch_dnd)
        dnd_row = QHBoxLayout()
        dnd_row.setSpacing(8)
        self.dnd_from = QTimeEdit()
        self.dnd_from.setDisplayFormat("HH:mm")
        self.dnd_from.setTime(QTime.fromString(CONFIG.reminder["do_not_disturb_from"], "HH:mm"))
        self.dnd_to = QTimeEdit()
        self.dnd_to.setDisplayFormat("HH:mm")
        self.dnd_to.setTime(QTime.fromString(CONFIG.reminder["do_not_disturb_to"], "HH:mm"))
        self.dnd_from.timeChanged.connect(
            lambda value: self._set_reminder("do_not_disturb_from", value.toString("HH:mm"))
        )
        self.dnd_to.timeChanged.connect(lambda value: self._set_reminder("do_not_disturb_to", value.toString("HH:mm")))
        dnd_row.addWidget(QLabel("从"))
        dnd_row.addWidget(self.dnd_from)
        dnd_row.addWidget(QLabel("到"))
        dnd_row.addWidget(self.dnd_to)
        dnd_row.addStretch(1)
        defaults.body.addLayout(dnd_row)
        self.switch_clock = Switch("使用 24 小时制", bool(CONFIG.reminder.get("clock_24h", True)))
        self.switch_clock.toggled.connect(lambda value: self._set_reminder("clock_24h", value))
        defaults.body.addWidget(self.switch_clock)
        body.addWidget(defaults)

        events = Card()
        events.body.addWidget(QLabel("最近日程"))
        self.events_list = QListWidget()
        self.events_list.setMaximumHeight(180)
        events.body.addWidget(self.events_list)
        row = QHBoxLayout()
        row.setSpacing(6)
        add = QPushButton("新建日程")
        add.setObjectName("primary")
        add.setCursor(Qt.PointingHandCursor)
        add.clicked.connect(lambda: self.app.open_panel_schedule())
        row.addWidget(add)
        open_panel = QPushButton("打开主控面板")
        open_panel.setObjectName("chip")
        open_panel.setCursor(Qt.PointingHandCursor)
        open_panel.clicked.connect(self.app.show_panel)
        row.addWidget(open_panel)
        row.addStretch(1)
        events.body.addLayout(row)
        body.addWidget(events)
        body.addStretch(1)
        return host

    def _page_startup(self) -> QWidget:
        host = QWidget()
        area, body = self._scroll_page(host)
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(area)

        autostart = Card()
        autostart.body.addWidget(QLabel("开机自启动"))
        self.switch_autostart = Switch("登录系统后自动运行", bool(CONFIG.startup.get("autostart")))
        self.switch_autostart.toggled.connect(self._toggle_autostart)
        autostart.body.addWidget(self.switch_autostart)
        self.autostart_path = QLabel("", autostart)
        self.autostart_path.setObjectName("hint")
        self.autostart_path.setWordWrap(True)
        autostart.body.addWidget(self.autostart_path)
        row = QHBoxLayout()
        row.setSpacing(6)
        install = QPushButton("安装自启动项")
        install.setObjectName("chip")
        install.setCursor(Qt.PointingHandCursor)
        install.clicked.connect(lambda: self._toggle_autostart(True))
        remove = QPushButton("移除自启动项")
        remove.setObjectName("chip")
        remove.setCursor(Qt.PointingHandCursor)
        remove.clicked.connect(lambda: self._toggle_autostart(False))
        row.addWidget(install)
        row.addWidget(remove)
        row.addStretch(1)
        autostart.body.addLayout(row)
        body.addWidget(autostart)

        behavior = Card()
        behavior.body.addWidget(QLabel("启动与窗口行为"))
        self.switch_start_minimized = Switch("启动时最小化到托盘", bool(CONFIG.startup.get("start_minimized")))
        self.switch_start_minimized.toggled.connect(lambda value: self._set_startup("start_minimized", value))
        behavior.body.addWidget(self.switch_start_minimized)
        self.switch_restore = Switch("恢复上次打开的便签", bool(CONFIG.startup.get("restore_notes")))
        self.switch_restore.toggled.connect(lambda value: self._set_startup("restore_notes", value))
        behavior.body.addWidget(self.switch_restore)
        self.switch_close_tray = Switch("关闭主控面板时缩到托盘", bool(CONFIG.startup.get("close_to_tray", True)))
        self.switch_close_tray.toggled.connect(lambda value: self._set_startup("close_to_tray", value))
        behavior.body.addWidget(self.switch_close_tray)
        self.language_edit = QComboBox()
        for value, label in LANGUAGES:
            self.language_edit.addItem(label, value)
        saved = str(CONFIG.get("general", "language", "auto"))
        index = self.language_edit.findData(saved)
        self.language_edit.setCurrentIndex(max(0, index if index >= 0 else 0))
        self.language_edit.currentIndexChanged.connect(self._set_language)
        behavior.body.addWidget(
            FormRow("界面语言", self.language_edit, hint=t("界面语言将在重启后生效"))
        )
        body.addWidget(behavior)

        info = Card()
        info.body.addWidget(QLabel("运行信息"))
        self.info_label = QLabel("", info)
        self.info_label.setObjectName("sub")
        self.info_label.setWordWrap(True)
        info.body.addWidget(self.info_label)
        body.addWidget(info)
        body.addStretch(1)
        return host

    def _page_data(self) -> QWidget:
        host = QWidget()
        area, body = self._scroll_page(host)
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(area)

        stats = Card()
        stats.body.addWidget(QLabel("数据概览"))
        self.stats_label = QLabel("", stats)
        self.stats_label.setObjectName("h2")
        stats.body.addWidget(self.stats_label)
        self.data_path = QLabel("", stats)
        self.data_path.setObjectName("hint")
        self.data_path.setWordWrap(True)
        stats.body.addWidget(self.data_path)
        row = QHBoxLayout()
        row.setSpacing(6)
        open_dir = QPushButton("打开数据目录")
        open_dir.setObjectName("chip")
        open_dir.setCursor(Qt.PointingHandCursor)
        open_dir.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_DIR))))
        export_btn = QPushButton("导出 JSON…")
        export_btn.setObjectName("chip")
        export_btn.setCursor(Qt.PointingHandCursor)
        export_btn.clicked.connect(self._export)
        import_btn = QPushButton("导入 JSON…")
        import_btn.setObjectName("chip")
        import_btn.setCursor(Qt.PointingHandCursor)
        import_btn.clicked.connect(self._import)
        for widget in (open_dir, export_btn, import_btn):
            row.addWidget(widget)
        row.addStretch(1)
        stats.body.addLayout(row)
        body.addWidget(stats)

        danger = Card()
        danger.body.addWidget(QLabel("危险操作"))
        danger_row = QHBoxLayout()
        danger_row.setSpacing(6)
        clear_color = QPushButton("清空所有便签")
        clear_color.setObjectName("danger")
        clear_color.setCursor(Qt.PointingHandCursor)
        clear_color.clicked.connect(self._clear_notes)
        reset_config = QPushButton("重置所有设置")
        reset_config.setObjectName("danger")
        reset_config.setCursor(Qt.PointingHandCursor)
        reset_config.clicked.connect(self._reset_config)
        danger_row.addWidget(clear_color)
        danger_row.addWidget(reset_config)
        danger_row.addStretch(1)
        danger.body.addLayout(danger_row)
        body.addWidget(danger)
        body.addStretch(1)
        return host

    def load_values(self) -> None:
        appearance = CONFIG.appearance
        self._apply_sheet_style()
        self.preview.refresh()
        self.swatch_grid.select(appearance["note_color"])
        self._refresh_color_bar()
        self.autostart_path.setText(
            t(
                "自启动文件：{path}\n当前状态：{state}",
                path=CONFIG.autostart_entry_path(),
                state=t("已启用") if CONFIG.is_autostart_installed() else t("未启用"),
            )
        )
        self._set_checked(self.switch_autostart, CONFIG.is_autostart_installed())
        self.info_label.setText(
            t("程序位置：{base}\n数据目录：{data}\nPython：{python}", base=BASE_DIR, data=DATA_DIR, python=sys.executable)
        )
        self.refresh_data_page()
        self.refresh_events()

    def refresh_data_page(self) -> None:
        if not hasattr(self, "stats_label"):
            return
        stats = self.app.store.stats()
        total_text = 0
        for note in self.app.store.notes.values():
            total_text += len(note.text)
        self.stats_label.setText(
            t(
                "{notes} 张便签 · {events} 条日程 · 今天 {today} 项 · 共 {chars} 字",
                notes=stats["notes"],
                events=stats["events"],
                today=stats["today"],
                chars=total_text,
                notes_s=plural_s(stats["notes"]),
                events_s=plural_s(stats["events"]),
                chars_s=plural_s(total_text),
            )
        )
        self.data_path.setText(t("数据文件：{path}", path=NOTES_FILE))

    def refresh_events(self) -> None:
        if not hasattr(self, "events_list"):
            return
        self.events_list.clear()
        upcoming = self.app.store.upcoming(days=14)
        for event in upcoming[:12]:
            self.events_list.addItem(describe(event))
        if not upcoming:
            self.events_list.addItem(t("未来 14 天没有提醒"))

    def _set_appearance(self, key: str, value) -> None:
        CONFIG.set("appearance", key, value)
        self._apply_sheet_style()
        self.preview.refresh()
        if key == "note_color":
            self.swatch_grid.select(value)
            self._refresh_color_bar()

    def _set_language(self) -> None:
        CONFIG.set("general", "language", self.language_edit.currentData())
        # 界面文案是在窗口构建时翻译的，重开设置窗口并不够，统一提示重启
        self.set_status(t("界面语言将在重启后生效"))

    def _set_reminder(self, key: str, value) -> None:
        CONFIG.set("reminder", key, value)
        self.refresh_events()
        self.app.refresh_panel()

    def _set_startup(self, key: str, value) -> None:
        CONFIG.set("startup", key, value)

    def _toggle_autostart(self, enabled: bool) -> None:
        # 统一走 controller，面板/托盘的开关状态才会一起更新
        ok = self.app.set_autostart(enabled)
        state = CONFIG.is_autostart_installed()
        self.switch_autostart.blockSignals(True)
        self.switch_autostart.setChecked(state)
        self.switch_autostart.blockSignals(False)
        self.autostart_path.setText(
            t(
                "自启动文件：{path}\n当前状态：{state}",
                path=CONFIG.autostart_entry_path(),
                state=t("已启用") if state else t("未启用"),
            )
        )
        if ok:
            self.set_status(t("开机自启动已开启" if enabled else "开机自启动已关闭"))
        else:
            self.set_status(t("写入自启动文件失败，请检查权限"))
        self.app.refresh_panel()

    def _set_note_color(self, color: str) -> None:
        CONFIG.set("appearance", "note_color", color)
        self.swatch_grid.select(color)
        self._refresh_color_bar()
        self.preview.refresh()

    def _apply_color_all(self) -> None:
        self.app.apply_color_all(CONFIG.appearance["note_color"])
        self.set_status(t("已把 {color} 应用到全部便签", color=CONFIG.appearance["note_color"]))

    def _pick_custom_color(self) -> None:
        picker = QColorDialog(QColor(CONFIG.appearance["note_color"]), self)
        picker.setWindowTitle(t("选择默认便签颜色"))
        if picker.exec():
            self._set_note_color(picker.currentColor().name().upper())

    def _refresh_color_bar(self) -> None:
        color = CONFIG.appearance["note_color"]
        self.color_preview.setStyleSheet(
            f"#colorBar{{background: {color}; border: 1px solid rgba(255,255,255,0.7); border-radius: 8px;}}"
        )
        self.color_preview.setText("  " + t("当前默认色 {color}", color=color))

    def _test_reminder(self) -> None:
        sample = Event(
            title=t("测试提醒"),
            at=datetime.now() + timedelta(minutes=5),
            repeat="none",
            lead_minutes=5,
        )
        self.app.notify_now(sample)
        self.set_status(t("已触发一次测试提醒"))

    def _reset_current(self) -> None:
        key = self.current_key()
        if key == "data":
            return
        confirm = QMessageBox(self)
        confirm.setWindowTitle(t("恢复默认"))
        confirm.setText(t("确定要把「{page}」这一页的设置恢复为默认值？", page=self.page_title.text()))
        confirm.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        confirm.button(QMessageBox.Ok).setObjectName("primary")
        if confirm.exec() != QMessageBox.Ok:
            return
        CONFIG.reset_group(key)
        if key == "startup":
            # 语言下拉在这一页，恢复本页默认时一并回到「跟随系统」
            CONFIG.reset_group("general")
        self.load_values()
        self._sync_controls()
        self.app.refresh_panel()
        self.set_status(t("已恢复默认设置"))

    @staticmethod
    def _set_checked(switch: Switch, checked: bool) -> None:
        if switch.isChecked() == checked:
            return
        switch.blockSignals(True)
        switch.setChecked(checked)
        switch.blockSignals(False)

    def _sync_controls(self) -> None:
        """把配置里的当前值同步回所有控件。

        恢复默认只改了配置文件，开关、下拉框、时间框不会自己回滚，
        结果界面显示的和真实配置对不上。
        """
        appearance = CONFIG.appearance
        reminder = CONFIG.reminder
        for slider, key, factor in (
            (self.slider_opacity, "opacity", 100),
            (self.slider_radius, "corner_radius", 1),
            (self.slider_blur, "blur_radius", 1),
            (self.slider_font, "font_size", 1),
        ):
            slider.set_value(float(appearance[key]) * factor)
        for switch, group, key in (
            (self.switch_blur, "appearance", "blur_enabled"),
            (self.switch_shadow, "appearance", "shadow_enabled"),
            (self.switch_reminder, "reminder", "enabled"),
            (self.switch_notify, "reminder", "notify"),
            (self.switch_flash, "reminder", "flash"),
            (self.switch_beep, "reminder", "beep"),
            (self.switch_dnd, "reminder", "do_not_disturb_enabled"),
            (self.switch_clock, "reminder", "clock_24h"),
            (self.switch_start_minimized, "startup", "start_minimized"),
            (self.switch_restore, "startup", "restore_notes"),
            (self.switch_close_tray, "startup", "close_to_tray"),
        ):
            self._set_checked(switch, bool(CONFIG.get(group, key, False)))
        self.font_edit.blockSignals(True)
        self.font_edit.setCurrentFont(QFont(appearance["font_family"]))
        self.font_edit.blockSignals(False)
        self.lead_edit.blockSignals(True)
        self.lead_edit.setCurrentIndex(max(0, self.lead_edit.findData(int(reminder["default_lead_minutes"]))))
        self.lead_edit.blockSignals(False)
        for edit, key in ((self.dnd_from, "do_not_disturb_from"), (self.dnd_to, "do_not_disturb_to")):
            edit.blockSignals(True)
            edit.setTime(QTime.fromString(str(reminder[key]), "HH:mm"))
            edit.blockSignals(False)
        self.switch_autostart.blockSignals(True)
        self.switch_autostart.setChecked(CONFIG.is_autostart_installed())
        self.switch_autostart.blockSignals(False)
        self.language_edit.blockSignals(True)
        self.language_edit.setCurrentIndex(
            max(0, self.language_edit.findData(str(CONFIG.get("general", "language", "auto"))))
        )
        self.language_edit.blockSignals(False)

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, t("导出数据"), f"glassmemo-{datetime.now():%Y%m%d-%H%M}.json", t("JSON 文件 (*.json)"))
        if not path:
            return
        # 还没到自动保存时间的编辑内容也要先写回，否则导出会少最后一两秒的输入
        for window in list(self.app.windows.values()):
            try:
                window._flush_text()
            except Exception:
                pass
        bound = {reminder.id for note in self.app.store.notes.values() for reminder in note.reminders}
        payload = {
            "notes": [note.to_dict() for note in self.app.store.notes.values()],
            # 便签内嵌的提醒已经随 note 一起导出，这里只补写不归属便签的日程
            "events": [
                event.to_dict()
                for event in self.app.store.all_events()
                if not event.note_id or event.id not in bound
            ],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            self.set_status(t("已导出到 {path}", path=path))
        except (OSError, TypeError, ValueError) as error:
            QMessageBox.warning(self, t("导出失败"), str(error))

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, t("导入数据"), str(DATA_DIR), t("JSON 文件 (*.json)"))
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError, TypeError) as error:
            QMessageBox.warning(self, t("导入失败"), str(error))
            return
        if not isinstance(payload, dict):
            QMessageBox.warning(self, t("导入失败"), t("文件内容不是琉璃便签的导出格式。"))
            return
        raw_notes = payload.get("notes") or []
        raw_events = payload.get("events") or []
        if not isinstance(raw_notes, list) or not isinstance(raw_events, list):
            QMessageBox.warning(self, t("导入失败"), t("文件内容不是琉璃便签的导出格式。"))
            return
        # 先把当前打开的便签内容写回旧对象，避免随后替换 Note 时覆盖掉用户刚输入的内容
        for window in list(self.app.windows.values()):
            try:
                window._flush_text()
            except Exception:
                pass
        count = 0
        for item in raw_notes:
            if not isinstance(item, dict):
                continue
            try:
                note = Note.from_dict(item)
            except Exception:
                continue
            self.app.store.notes[note.id] = note
            for reminder in note.reminders:
                self.app.store.events[reminder.id] = reminder
            count += 1
        for item in raw_events:
            if not isinstance(item, dict):
                continue
            try:
                self.app.store.add_event(Event.from_dict(item))
            except Exception:
                continue
        self.app.sync_note_windows()
        self.app.store.touch()
        self.app.store.flush()
        self.app.store.changed.emit()
        self.app.refresh_panel()
        self.refresh_data_page()
        self.refresh_events()
        self.set_status(t("已导入 {count} 张便签", count=count, count_s=plural_s(count)))

    def _clear_notes(self) -> None:
        confirm = QMessageBox(self)
        confirm.setWindowTitle(t("清空便签"))
        confirm.setText(t("确定删除全部便签与提醒？此操作不可撤销。"))
        confirm.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        if confirm.exec() != QMessageBox.Ok:
            return
        self.app.hide_all_notes()
        self.app.store.notes.clear()
        self.app.store.events.clear()
        self.app.store.touch()
        self.app.store.flush()
        self.app.store.changed.emit()
        self.app.refresh_panel()
        self.refresh_data_page()
        self.refresh_events()
        self.set_status(t("已清空所有便签"))

    def _reset_config(self) -> None:
        confirm = QMessageBox(self)
        confirm.setWindowTitle(t("重置设置"))
        confirm.setText(t("确定把所有设置恢复为默认值？便签数据不会被删除。"))
        confirm.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        if confirm.exec() != QMessageBox.Ok:
            return
        for group in ("appearance", "reminder", "startup", "general"):
            CONFIG.reset_group(group)
        self.app._apply_theme()
        self.load_values()
        self._sync_controls()
        self.select_tab(self.current_key())
        self.app.refresh_panel()
        self.set_status(t("设置已恢复默认"))

    def set_status(self, text: str) -> None:
        self.status.setText(text)
        QTimer.singleShot(4000, lambda: self.status.clear())

    def closeEvent(self, event) -> None:
        self.save_size()
        super().closeEvent(event)

    def save_size(self) -> None:
        """记住窗口尺寸，下次打开还是这个大小。"""
        if not self.isVisible():
            return
        CONFIG.set("panel", "settings_width", self.width(), save=False)
        CONFIG.set("panel", "settings_height", self.height(), save=False)
        CONFIG.save()
