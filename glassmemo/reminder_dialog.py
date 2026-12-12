from __future__ import annotations

import time
from datetime import datetime, timedelta

from PySide6.QtCore import QDate, QEvent, QPoint, QRect, QSize, QTime, QTimer, Qt, Signal
from PySide6.QtGui import QCloseEvent, QColor, QCursor, QGuiApplication, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from .config import CONFIG
from .constants import LEAD_MINUTE_OPTIONS, REPEAT_OPTIONS, REPEAT_UNITS
from . import platform
from .i18n import (
    current_language,
    date_field_label,
    full_date_label,
    month_title,
    retranslate_tree,
    short_date,
    t,
)
from .reminder import describe, format_clock, repeat_label
from .reminder_time import humanize_delta, next_occurrence
from .storage import Event
from .theme import ACCENT, DANGER, TEXT_MAIN, TEXT_SUB, icon, rgba
from .widgets import DragArea, EdgeDrag, GlassEffects, IconButton, LayerStack


_WEEKDAYS_ZH = ("一", "二", "三", "四", "五", "六", "日")
_WEEKDAYS_EN = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")


def _default_moment() -> datetime:
    """新建日程的默认时间：30 分钟后，并对齐到下一个 5 分钟。"""
    moment = datetime.now() + timedelta(minutes=30)
    moment += timedelta(minutes=(-moment.minute) % 5)
    return moment.replace(second=0, microsecond=0)


class MiniCalendar(QWidget):
    """轻量月历。

    Qt 原生的 QCalendarWidget 带有一整套自己的工具栏/表头样式，套 QSS 也只能
    改皮毛；这里用 42 个按钮自己画，尺寸、配色和选中态都能跟玻璃面板统一。
    """

    datePicked = Signal(QDate)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("calPanel")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setMinimumWidth(270)
        self.setStyleSheet(_calendar_qss())
        self._selected = QDate.currentDate()
        self._shown = QDate(self._selected.year(), self._selected.month(), 1)
        self._days: list[QPushButton] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 12)
        root.setSpacing(5)

        head = QHBoxLayout()
        head.setSpacing(2)
        prev_year = self._nav_button("«", "上一年")
        prev_btn = self._nav_button("‹", "上个月")
        next_btn = self._nav_button("›", "下个月")
        next_year = self._nav_button("»", "下一年")
        prev_year.clicked.connect(lambda: self._shift_month(-12))
        prev_btn.clicked.connect(lambda: self._shift_month(-1))
        next_btn.clicked.connect(lambda: self._shift_month(1))
        next_year.clicked.connect(lambda: self._shift_month(12))
        self.title = QLabel()
        self.title.setObjectName("calTitle")
        self.title.setAlignment(Qt.AlignCenter)
        head.addWidget(prev_year)
        head.addWidget(prev_btn)
        head.addWidget(self.title, 1)
        head.addWidget(next_btn)
        head.addWidget(next_year)
        root.addLayout(head)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(2)
        grid.setVerticalSpacing(2)
        names = _WEEKDAYS_EN if current_language() == "en" else _WEEKDAYS_ZH
        for col, name in enumerate(names):
            label = QLabel(name)
            label.setObjectName("calWeek")
            label.setAlignment(Qt.AlignCenter)
            label.setFixedHeight(18)
            grid.addWidget(label, 0, col)
        for index in range(42):
            button = QPushButton()
            button.setObjectName("calDay")
            button.setCheckable(True)
            button.setCursor(QCursor(Qt.PointingHandCursor))
            button.setFixedHeight(28)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.clicked.connect(lambda _=False, b=button: self._pick(b))
            grid.addWidget(button, 1 + index // 7, index % 7)
            self._days.append(button)
        for col in range(7):
            grid.setColumnStretch(col, 1)
        root.addLayout(grid)
        self._refresh()

    def _nav_button(self, text: str, tip: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("calNav")
        button.setFixedSize(26, 26)
        button.setCursor(QCursor(Qt.PointingHandCursor))
        button.setToolTip(t(tip))
        return button

    def date(self) -> QDate:
        return QDate(self._selected)

    def set_date(self, value: QDate) -> None:
        self._selected = QDate(value)
        self._shown = QDate(value.year(), value.month(), 1)
        self._refresh()

    def _shift_month(self, delta: int) -> None:
        self._shown = self._shown.addMonths(delta)
        self._refresh()

    def _pick(self, button: QPushButton) -> None:
        day = button.property("day")
        if day is None:
            return
        self._pick_date(QDate(self._shown.year(), self._shown.month(), int(day)))

    def _pick_date(self, value: QDate) -> None:
        self.set_date(value)
        self.datePicked.emit(QDate(value))

    def _refresh(self) -> None:
        self.title.setText(month_title(self._shown.year(), self._shown.month()))
        first = QDate(self._shown.year(), self._shown.month(), 1)
        offset = first.dayOfWeek() - 1
        total = first.daysInMonth()
        today = QDate.currentDate()
        for index, button in enumerate(self._days):
            day = index - offset + 1
            if 1 <= day <= total:
                button.setText(str(day))
                button.setEnabled(True)
                button.setProperty("day", day)
                is_today = (today.year(), today.month(), today.day()) == (
                    self._shown.year(),
                    self._shown.month(),
                    day,
                )
                if bool(button.property("today")) != is_today:
                    button.setProperty("today", is_today)
                    button.style().unpolish(button)
                    button.style().polish(button)
                selected = self._selected
                button.setChecked(
                    selected.year() == self._shown.year()
                    and selected.month() == self._shown.month()
                    and selected.day() == day
                )
            else:
                button.setText("")
                button.setEnabled(False)
                button.setProperty("day", None)
                if button.property("today"):
                    button.setProperty("today", False)
                    button.style().unpolish(button)
                    button.style().polish(button)
                button.setChecked(False)


def _calendar_qss() -> str:
    return (
        "#calPanel{background: rgba(255,255,255,0.90); border: 1px solid rgba(255,255,255,0.96);"
        " border-radius: 16px;}"
        f"QLabel#calTitle{{background: transparent; color: {TEXT_MAIN}; font-size: 13px; font-weight: 600;}}"
        f"QLabel#calWeek{{background: transparent; color: {TEXT_SUB}; font-size: 11px;}}"
        f"QPushButton#calNav{{background: transparent; border: none; border-radius: 8px; padding: 0;"
        f" color: {TEXT_SUB}; font-size: 17px;}}"
        f"QPushButton#calNav:hover{{background: rgba(122,111,240,0.14); color: #4B3FD0;}}"
        f"QPushButton#calDay{{background: transparent; border: 1px solid transparent; border-radius: 9px;"
        f" padding: 0; font-size: 12px;}}"
        f"QPushButton#calDay:hover{{background: rgba(122,111,240,0.14);}}"
        f"QPushButton#calDay:disabled{{background: transparent; border-color: transparent; color: transparent;}}"
        f'QPushButton#calDay[today="true"]{{border-color: rgba(122,111,240,0.55); color: #4B3FD0;'
        f' font-weight: 600;}}'
        f"QPushButton#calDay:checked{{background: {ACCENT}; border-color: {ACCENT}; color: #FFFFFF;"
        f" font-weight: 600;}}"
        f"QPushButton#calDay:checked:hover{{background: {ACCENT};}}"
        f'QPushButton#calDay:checked[today="true"]{{color: #FFFFFF;}}'
    )


class CalendarPopup(QWidget):
    """点击日期框后浮出的月历窗口，选完自动收起。"""

    datePicked = Signal(QDate)
    closed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setObjectName("calendarPopup")
        self.calendar = MiniCalendar(self)
        self.calendar.datePicked.connect(self.datePicked.emit)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(0)
        layout.addWidget(self.calendar)
        self._filter_installed = False

    @staticmethod
    def geometry_for(anchor: QRect, size: QSize, available: QRect) -> QRect:
        """把浮层放在日期框下方；下方放不下就翻到上方，并夹在屏幕内。"""
        width = min(max(size.width(), 270), max(240, available.width() - 8))
        height = min(max(size.height(), 220), max(200, available.height() - 8))
        x = min(max(anchor.x(), available.left() + 4), available.right() + 1 - width)
        below = anchor.y() + anchor.height() + 6
        above = anchor.y() - height - 6
        if below + height <= available.bottom() + 1:
            y = below
        elif above >= available.top() + 4:
            y = above
        else:
            y = available.bottom() + 1 - height
        y = min(max(y, available.top() + 4), available.bottom() + 1 - height)
        return QRect(x, y, width, height)

    def open_at(self, anchor: QWidget) -> None:
        try:
            self.calendar.layout().activate()
            self.layout().activate()
        except Exception:
            pass
        self.adjustSize()
        anchor_rect = QRect(anchor.mapToGlobal(QPoint(0, 0)), anchor.size())
        screen = anchor.screen() or QGuiApplication.primaryScreen()
        available = screen.availableGeometry() if screen is not None else QRect(0, 0, 800, 600)
        self.setGeometry(self.geometry_for(anchor_rect, self.sizeHint(), available))
        self.show()
        self.raise_()

    def apply_blur(self) -> None:
        if platform.kwin_blur_available():
            try:
                platform.apply_blur(self)
            except Exception:
                pass

    def paintEvent(self, event) -> None:
        """自己画一圈柔和阴影，避免 QGraphicsDropShadowEffect 在部分平台被裁掉。"""
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setPen(Qt.NoPen)
            card = self.rect().adjusted(16, 14, -16, -14)
            for spread in range(14, 0, -1):
                alpha = 2 + (14 - spread) // 2
                painter.setBrush(QColor(28, 26, 58, alpha))
                radius = 16 + spread
                painter.drawRoundedRect(
                    card.adjusted(-spread, -spread + 4, spread, spread + 4),
                    radius,
                    radius,
                )
        finally:
            painter.end()

    def showEvent(self, event) -> None:
        try:
            super().showEvent(event)
            app = QApplication.instance()
            if app is not None and not self._filter_installed:
                app.installEventFilter(self)
                self._filter_installed = True
            self.apply_blur()
        except Exception:
            pass

    def resizeEvent(self, event) -> None:
        try:
            super().resizeEvent(event)
            self.apply_blur()
        except Exception:
            pass

    def hideEvent(self, event) -> None:
        try:
            app = QApplication.instance()
            if app is not None and self._filter_installed:
                app.removeEventFilter(self)
                self._filter_installed = False
            super().hideEvent(event)
            self.closed.emit()
        except Exception:
            pass

    def eventFilter(self, obj, event) -> bool:
        """点击浮层外部 / 切换到其它应用时收起。

        部分平台（无 FUSE 的 AppImage、offscreen 测试）下 Qt.Popup 的原生
        抓取不可靠，这里补一层应用级鼠标监听。
        """
        try:
            kind = event.type()
            if kind == QEvent.MouseButtonPress:
                try:
                    position = event.globalPosition().toPoint()
                except Exception:
                    position = event.globalPos()
                if not self.geometry().contains(position):
                    self.hide()
            elif kind == QEvent.ApplicationDeactivate:
                self.hide()
        except Exception:
            pass
        return False

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)


def _invalidate_layouts(layout) -> None:
    """清掉布局的尺寸缓存，让刚增删的提醒行能反映到 sizeHint。

    只调用顶层 ``invalidate()``：Qt 会把它及父链标记为 dirty，子布局在
    ``activate()`` 时自然重算。早先这里递归遍历子布局，在 PySide6 6.12 上
    会触发 C 扩展的引用计数错误（Fatal Python error: none_dealloc），
    因此不要再改回手工递归。
    """
    if layout is None:
        return
    try:
        layout.invalidate()
    except (RuntimeError, AttributeError):
        # 窗口/布局正在销毁时 Qt 会抛 RuntimeError，忽略即可
        pass


class ReminderDialog(QDialog):
    def __init__(self, app, note_id: str | None = None, event: Event | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.note_id = note_id
        self.editing = event
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setWindowTitle(t("提醒与日程"))
        self._fit_pending = False
        self._calendar_closed_at = 0.0
        self._build(event)
        # 窄屏（小尺寸笔记本 / 缩放 200%）上固定宽度会超出可用宽度；
        # 英文文案更长，给一个稍宽的基准值，再按屏幕可用宽度收紧。
        width = 420 if current_language() == "en" else 392
        screen = (parent.screen() if parent is not None else None) or QGuiApplication.primaryScreen()
        if screen is not None:
            width = min(width, max(320, screen.availableGeometry().width() - 24))
        self.setFixedWidth(width)
        self._apply_sheet_style()
        self._relayout_when_row()
        self._relayout_quick()
        self.refresh_list()
        self._fit_height()

    def _compose_at(self) -> datetime:
        date = self._selected_date
        time = self.time_edit.time()
        return datetime(date.year(), date.month(), date.day(), time.hour(), time.minute())

    def _set_date(self, value: QDate) -> None:
        self._selected_date = QDate(value)
        self.calendar.set_date(self._selected_date)
        self._update_date_field()
        self._sync_quick_chips()
        self._refresh_preview()

    def _update_date_field(self) -> None:
        moment = self._compose_at()
        self.date_field.setText(f"{date_field_label(moment)}  ▾")
        self.date_field.setToolTip(
            t(
                "当前选择：{date}\n点击展开日历，周一为一周第一天",
                date=full_date_label(moment),
            )
        )

    def _sync_quick_chips(self) -> None:
        today = QDate.currentDate()
        for chip, days in self.quick_chips:
            chip.blockSignals(True)
            chip.setChecked(self._selected_date == today.addDays(days))
            chip.blockSignals(False)

    def _quick_date(self, days: int) -> None:
        self._set_date(QDate.currentDate().addDays(days))
        if days == 0 and self._compose_at() <= datetime.now():
            # 「今天」但时间已经过去：顺延到 30 分钟后，避免误建成立即提醒
            moment = _default_moment()
            self._set_date(QDate(moment.year, moment.month, moment.day))
            self.time_edit.setTime(QTime(moment.hour, moment.minute))
            self._show_status(
                t("今天该时间已过，已改为 {clock}", clock=format_clock(moment))
            )
        self._close_calendar()
        self._calendar_closed_at = 0.0

    def _close_calendar(self) -> None:
        if getattr(self, "calendar_popup", None) is not None:
            self.calendar_popup.hide()

    def _toggle_calendar(self) -> None:
        if self.calendar_popup.isVisible():
            self._close_calendar()
            self._calendar_closed_at = 0.0
            return
        # Qt.Popup 在点击日期按钮时可能先关闭浮层，再把这次点击传给按钮；
        # 加一个很短的静默期，避免“关掉又立刻重开”。
        if time.monotonic() - self._calendar_closed_at < 0.2:
            return
        self.calendar_popup.calendar.set_date(self._selected_date)
        self.calendar_popup.open_at(self.date_field)

    def _on_calendar_closed(self) -> None:
        self._calendar_closed_at = time.monotonic()

    def _on_calendar_picked(self, value: QDate) -> None:
        self._set_date(value)
        self._close_calendar()
        self._calendar_closed_at = 0.0

    def _when_text(self, moment: datetime, now: datetime | None = None) -> str:
        now = now or datetime.now()
        clock = format_clock(moment)
        if moment.date() == now.date():
            return t("今天 {clock}", clock=clock)
        if moment.date() == (now + timedelta(days=1)).date():
            return t("明天 {clock}", clock=clock)
        return f"{short_date(moment)} {clock}"

    def _refresh_preview(self) -> None:
        if not hasattr(self, "preview"):
            return
        now = datetime.now()
        at = self._compose_at()
        repeat = self._current_repeat()
        lead = int(self.lead_edit.currentData() or 0)
        occurrence = next_occurrence(at, repeat, now)
        text = ""
        warning = False
        if occurrence is not None:
            trigger = occurrence - timedelta(minutes=lead)
            if trigger <= now:
                warning = True
                if occurrence > now:
                    text = t("提前提醒时间已过，将在保存后立即提醒")
                else:
                    text = t("所选时间已过，保存后会立即提醒")
            elif lead:
                text = t(
                    "将在 {when} 提醒（提前 {n} 分钟）",
                    when=self._when_text(trigger, now),
                    n=lead,
                )
            else:
                text = t("将在 {when} 提醒", when=self._when_text(trigger, now))
        self.preview.setText(text)
        self.preview.setStyleSheet(f"background: transparent; color: {DANGER};" if warning else "")

    def _current_repeat(self) -> str:
        repeat = self.repeat_edit.currentData()
        if repeat == "custom":
            unit = self.interval_unit.currentData() or "day"
            return f"{unit}:{max(1, self.interval_spin.value())}"
        return repeat

    def _date_matters(self) -> bool:
        base = self._current_repeat().partition(":")[0]
        if base in ("none", ""):
            return True
        return base not in ("daily", "weekdays", "month_end", "day")

    def _relayout_when_row(self) -> None:
        """窄窗口下把「日期 / 时间」从并排改成上下两行。"""
        if not hasattr(self, "when_grid"):
            return
        # 中文日期带年份时更宽，需要更早改成上下两行。
        threshold = 380 if current_language() == "zh" else 350
        narrow = self.width() < threshold
        show_date = not self.date_block.isHidden()
        key = (narrow, show_date)
        if getattr(self, "_when_key", None) == key:
            return
        self._when_key = key
        self.when_grid.removeWidget(self.date_block)
        self.when_grid.removeWidget(self.time_col)
        if not show_date:
            self.when_grid.addWidget(self.time_col, 0, 0, 1, 2)
        elif narrow:
            self.when_grid.addWidget(self.date_block, 0, 0, 1, 2)
            self.when_grid.addWidget(self.time_col, 1, 0, 1, 2)
        else:
            self.when_grid.addWidget(self.date_block, 0, 0)
            self.when_grid.addWidget(self.time_col, 0, 1)
        self.when_grid.setColumnStretch(0, 1)
        self.when_grid.setColumnStretch(1, 0)

    def _relayout_quick(self) -> None:
        """英文文案更长：宽窗口一行四个，窄窗口两行两列，避免文字被裁。"""
        if not hasattr(self, "quick_layout"):
            return
        if current_language() == "en":
            columns = 4 if self.width() >= 416 else 2
        else:
            columns = 4 if self.width() >= 360 else 2
        if getattr(self, "_quick_columns", None) == columns:
            return
        self._quick_columns = columns
        for chip, _days in self.quick_chips:
            self.quick_layout.removeWidget(chip)
        for index, (chip, _days) in enumerate(self.quick_chips):
            self.quick_layout.addWidget(chip, index // columns, index % columns)
        for col in range(4):
            self.quick_layout.setColumnStretch(col, 1 if col < columns else 0)

    def _show_status(self, text: str) -> None:
        self._status_token = getattr(self, "_status_token", 0) + 1
        token = self._status_token
        self.status.setText(text)
        self.status.show()
        self._fit_height()
        QTimer.singleShot(2800, lambda: self._clear_status(token))

    def _clear_status(self, token: int) -> None:
        if token != getattr(self, "_status_token", 0):
            return
        try:
            self.status.clear()
            self.status.hide()
            self._fit_height()
        except RuntimeError:
            # 对话框已经销毁
            pass

    def _sync_repeat_row(self) -> None:
        custom = self.repeat_edit.currentData() == "custom"
        self.interval_row.setVisible(custom)
        matters = self._date_matters()
        self.date_block.setVisible(matters)
        self.quick_bar.setVisible(matters)
        if not matters:
            self._close_calendar()
        self._relayout_when_row()
        base = self._current_repeat().partition(":")[0]
        self.date_label.setText(t({
            "weekly": "每周几",
            "monthly": "每月几号",
            "month": "每月几号",
            "yearly": "几月几日",
            "year": "几月几日",
        }.get(base, "日期")))
        note = {
            "daily": "每天重复，无需选日期",
            "weekdays": "工作日重复，无需选日期",
            "month_end": "每月最后一天，无需选日期",
        }.get(base, "")
        if base == "day":
            note = "按天数间隔，无需选日期"
        self.repeat_hint.setText(t(note) if note else repeat_label(self._current_repeat()))
        self._refresh_preview()
        self._fit_height()

    def _fit_height(self) -> None:
        if getattr(self, "_fit_pending", False):
            return
        self._fit_pending = True
        QTimer.singleShot(0, self._apply_height)

    def _apply_height(self) -> None:
        try:
            self._fit_pending = False
        except Exception:
            pass
        try:
            content = getattr(self, "content", None)
            if content is None:
                return
            layout = content.layout()
            try:
                if layout is not None:
                    layout.activate()
            except Exception:
                pass
            hint = 300
            try:
                layout.invalidate()
                layout.activate()
                # 英文文案在窄宽度下会换行，heightForWidth 才是真实高度；
                # totalSizeHint 不随换行增长，会把日期标签/按钮挤扁。
                if layout.hasHeightForWidth():
                    hint = layout.totalHeightForWidth(max(1, self.width()))
                else:
                    hint = max(content.sizeHint().height(), layout.totalSizeHint().height())
            except Exception:
                hint = 300
            try:
                # QScrollArea 的 sizeHint 不包含被滚动内容；日历展开后必须把
                # 内容区高出来的部分加到窗口高度，否则日历只露出一半。
                scroll = getattr(self, "scroll", None)
                body = getattr(self, "scroll_body", None)
                viewport = scroll.viewport() if scroll is not None else None
                if body is not None and viewport is not None and viewport.height() > 0:
                    body_layout = body.layout()
                    if body_layout is not None:
                        body_layout.activate()
                        available = max(1, viewport.width())
                        if body_layout.hasHeightForWidth():
                            body_hint = body_layout.totalHeightForWidth(available)
                        else:
                            body_hint = body.sizeHint().height()
                        # 固定区域（标题栏、底部按钮、边距）保持原高，只替换
                        # 滚动区高度，得到真正能完整显示表单的窗口高度。
                        chrome = max(0, content.height() - scroll.height())
                        desired = chrome + body_hint
                        if desired > hint:
                            hint = desired
            except Exception:
                pass
            limit = 900
            try:
                screen = self.screen() or QGuiApplication.primaryScreen()
                if screen is not None:
                    limit = int(screen.availableGeometry().height() * 0.85)
            except Exception:
                limit = 900
            height = max(300, min(hint, limit))
            try:
                if height != self.height():
                    self.setFixedHeight(height)
            except Exception:
                pass
        except Exception:
            pass

    def _apply_sheet_style(self) -> None:
        appearance = CONFIG.appearance
        opacity = float(appearance["opacity"])
        radius = int(appearance["corner_radius"]) + 4
        self.sheet.setStyleSheet(
            f"#dialogBackdrop{{background: {rgba('#FFFFFF', opacity * 0.97)};"
            f" border: 1px solid {rgba('#FFFFFF', min(0.92, opacity + 0.2))};"
            f" border-radius: {radius}px;}}"
        )
        self.content.setStyleSheet(
            f"#dialogContent{{background: transparent;}}"
            f"#dialogHeader{{background: transparent;}}"
            f"#chip{{background: rgba(255,255,255,0.7); border: 1px solid rgba(0,0,0,0.07);"
            f" border-radius: 13px; padding: 0 12px; color: {TEXT_SUB}; font-size: 12px;}}"
            f"#chip:hover{{background: rgba(122, 111, 240, 0.14); color: {TEXT_SUB}; border-color: rgba(122,111,240,0.4);}}"
            f"#chip:checked{{background: rgba(122, 111, 240, 0.24); border-color: rgba(122,111,240,0.5);"
            f" color: #4B3FD0; font-weight: 600;}}"
            f"#chip:checked:hover{{background: rgba(122, 111, 240, 0.32); color: #4B3FD0;}}"
            f"QLabel#sub{{color: {TEXT_SUB};}}"
            f"#reminderRow{{background: {rgba('#FFFFFF', 0.55)}; border: 1px solid rgba(0,0,0,0.05);"
            f" border-radius: 10px;}}"
            f"#whenCard{{background: rgba(255,255,255,0.40); border: 1px solid rgba(0,0,0,0.05);"
            f" border-radius: 12px;}}"
            f"QPushButton#dateField{{background: rgba(255,255,255,0.78); border: 1px solid rgba(0,0,0,0.08);"
            f" border-radius: 9px; padding: 7px 10px; text-align: left; font-weight: 600;}}"
            f"QPushButton#dateField:hover{{border-color: rgba(122,111,240,0.45); background: rgba(255,255,255,0.94);}}"
            f"QTimeEdit#timeField{{background: rgba(255,255,255,0.78); border: 1px solid rgba(0,0,0,0.08);"
            f" border-radius: 9px; padding: 7px 4px; font-weight: 600;}}"
            f"QTimeEdit#timeField:focus{{border-color: rgba(122,111,240,0.55); background: rgba(255,255,255,0.94);}}"
        )
        self._apply_glass_effects()

    def _apply_glass_effects(self) -> None:
        appearance = CONFIG.appearance
        blur_on = bool(appearance["blur_enabled"])
        shadow_on = bool(appearance["shadow_enabled"])
        if platform.kwin_blur_available():
            try:
                self._effects.detach()
            except Exception:
                pass
            try:
                platform.apply_blur(self) if blur_on else platform.clear_blur(self)
                platform.apply_shadow(self) if shadow_on else platform.clear_shadow(self)
            except Exception:
                pass
            return
        try:
            self._effects.apply(blur_on, shadow_on, int(appearance["blur_radius"]))
        except Exception:
            pass

    def event(self, ev) -> bool:
        try:
            kind = ev.type()
            if kind == QEvent.WinIdChange:
                QTimer.singleShot(0, self._apply_glass_effects)
            elif kind == QEvent.LayoutRequest:
                self._fit_height()
        except Exception:
            pass
        return super().event(ev)

    def resizeEvent(self, event) -> None:
        try:
            super().resizeEvent(event)
            self._relayout_when_row()
            self._relayout_quick()
            self._layers.sync()
            self.edge_drag.sync()
        except Exception:
            pass

    def moveEvent(self, event) -> None:
        try:
            self._close_calendar()
        except Exception:
            pass
        super().moveEvent(event)

    def hideEvent(self, event) -> None:
        try:
            self._close_calendar()
        except Exception:
            pass
        super().hideEvent(event)

    def showEvent(self, event) -> None:
        try:
            super().showEvent(event)
            self._layers.sync()
            self.edge_drag.sync()
            self._apply_glass_effects()
        except Exception:
            pass

    def _build(self, event: Event | None) -> None:
        self.sheet = QWidget(self)
        self.sheet.setObjectName("dialogBackdrop")
        self._effects = GlassEffects(self.sheet, shadow_radius=30, shadow_offset=(0, 8), shadow_color=QColor(20, 22, 40, 120))
        self.content = QWidget(self)
        self.content.setObjectName("dialogContent")
        self._layers = LayerStack(self, self.sheet, self.content)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.content)

        outer = QVBoxLayout(self.content)
        outer.setContentsMargins(16, 12, 16, 14)

        header = QWidget(self.content)
        header.setObjectName("dialogHeader")
        header.setCursor(QCursor(Qt.OpenHandCursor))
        self.drag = DragArea(self)
        self.drag.add(header)
        head = QHBoxLayout(header)
        head.setContentsMargins(0, 4, 0, 4)
        head.setSpacing(8)
        title = QLabel("提醒与日程" if self.note_id else "新建日程")
        title.setObjectName("h2")
        head.addWidget(title)
        head.addStretch(1)
        close_btn = IconButton("close", "关闭", 26, 14)
        close_btn.clicked.connect(self.reject)
        head.addWidget(close_btn)
        outer.addWidget(header)
        self.header = header

        scope = QLabel(self._scope_text())
        scope.setObjectName("sub")
        scope.setWordWrap(True)

        form = QVBoxLayout()
        form.setSpacing(8)
        self.title_edit = QLineEdit(event.title if event else "")
        self.title_edit.setPlaceholderText("提醒内容，例如「项目评审会议」")
        form.addWidget(self.title_edit)

        moment = event.at if event else _default_moment()
        self._selected_date = QDate(moment.year, moment.month, moment.day)

        when_card = QFrame()
        when_card.setObjectName("whenCard")
        when_card.setAttribute(Qt.WA_StyledBackground, True)
        when_layout = QVBoxLayout(when_card)
        when_layout.setContentsMargins(12, 10, 12, 10)
        when_layout.setSpacing(8)

        # 日期和时间并排；宽度太窄时由 _relayout_when_row 改为上下两行，
        # 保证英文日期在 320px 窗口里也不会被截断。
        self.when_grid = QGridLayout()
        self.when_grid.setContentsMargins(0, 0, 0, 0)
        self.when_grid.setHorizontalSpacing(8)
        self.when_grid.setVerticalSpacing(6)

        self.date_block = QWidget()
        date_layout = QVBoxLayout(self.date_block)
        date_layout.setContentsMargins(0, 0, 0, 0)
        date_layout.setSpacing(3)
        self.date_label = QLabel("日期")
        self.date_label.setObjectName("hint")
        self.date_field = QPushButton()
        self.date_field.setObjectName("dateField")
        self.date_field.setCursor(QCursor(Qt.PointingHandCursor))
        self.date_field.setIcon(icon("calendar", ACCENT, 16))
        self.date_field.setIconSize(QSize(16, 16))
        self.date_field.clicked.connect(self._toggle_calendar)
        date_layout.addWidget(self.date_label)
        date_layout.addWidget(self.date_field)

        self.time_col = QWidget()
        time_layout = QVBoxLayout(self.time_col)
        time_layout.setContentsMargins(0, 0, 0, 0)
        time_layout.setSpacing(3)
        time_label = QLabel("时间")
        time_label.setObjectName("hint")
        self.time_edit = QTimeEdit(QTime(moment.hour, moment.minute))
        self.time_edit.setObjectName("timeField")
        self.time_edit.setDisplayFormat("HH:mm")
        self.time_edit.setAlignment(Qt.AlignCenter)
        self.time_edit.setToolTip(t("24 小时制"))
        self.time_edit.setFixedWidth(104)
        time_layout.addWidget(time_label)
        time_layout.addWidget(self.time_edit)

        self.when_grid.addWidget(self.date_block, 0, 0)
        self.when_grid.addWidget(self.time_col, 0, 1)
        self.when_grid.setColumnStretch(0, 1)
        self.when_grid.setColumnStretch(1, 0)
        when_layout.addLayout(self.when_grid)

        self.quick_bar = QWidget()
        self.quick_layout = QGridLayout(self.quick_bar)
        self.quick_layout.setContentsMargins(0, 0, 0, 0)
        self.quick_layout.setHorizontalSpacing(6)
        self.quick_layout.setVerticalSpacing(6)
        self.quick_chips: list[tuple[QPushButton, int]] = []
        for label, days in (("今天", 0), ("明天", 1), ("后天", 2), ("下周", 7)):
            chip = QPushButton(t(label))
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setCursor(QCursor(Qt.PointingHandCursor))
            chip.setFixedHeight(27)
            chip.clicked.connect(lambda _=False, d=days: self._quick_date(d))
            self.quick_chips.append((chip, days))
        when_layout.addWidget(self.quick_bar)

        self.calendar_popup = CalendarPopup(self)
        self.calendar = self.calendar_popup.calendar
        self.calendar_popup.datePicked.connect(self._on_calendar_picked)
        self.calendar_popup.closed.connect(self._on_calendar_closed)
        form.addWidget(when_card)

        self.preview = QLabel()
        self.preview.setObjectName("hint")
        self.preview.setWordWrap(True)
        form.addWidget(self.preview)

        repeat_row = QHBoxLayout()
        repeat_row.setSpacing(8)
        self.repeat_edit = QComboBox()
        for value, label in REPEAT_OPTIONS:
            self.repeat_edit.addItem(label, value)
        current = event.repeat if event else "none"
        base_repeat = str(current).partition(":")[0] if current else "none"
        if current and base_repeat not in [v for v, _ in REPEAT_OPTIONS]:
            base_repeat = "custom"
        self.repeat_edit.setCurrentIndex(max(0, self.repeat_edit.findData(base_repeat)))
        self.repeat_hint = QLabel()
        self.repeat_hint.setObjectName("sub")
        self.repeat_hint.setWordWrap(True)
        repeat_row.addWidget(QLabel("重复"))
        repeat_row.addWidget(self.repeat_edit, 1)
        form.addLayout(repeat_row)
        form.addWidget(self.repeat_hint)

        self.interval_row = QWidget()
        interval_layout = QHBoxLayout(self.interval_row)
        interval_layout.setContentsMargins(0, 0, 0, 0)
        interval_layout.setSpacing(8)
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 99)
        self.interval_spin.setValue(3)
        self.interval_spin.setSuffix(" ")
        self.interval_spin.setFixedWidth(78)
        self.interval_unit = QComboBox()
        for value, label in REPEAT_UNITS:
            self.interval_unit.addItem(label, value)
        parts = str(current or "").partition(":")
        if parts[1].isdigit():
            self.interval_spin.setValue(max(1, min(99, int(parts[1]))))
        if parts[0] in [v for v, _ in REPEAT_UNITS]:
            self.interval_unit.setCurrentIndex(self.interval_unit.findData(parts[0]))
        interval_layout.addWidget(QLabel("每"))
        interval_layout.addWidget(self.interval_spin)
        interval_layout.addWidget(self.interval_unit)
        interval_layout.addWidget(QLabel("重复一次"))
        interval_layout.addStretch(1)
        form.addWidget(self.interval_row)

        lead_row = QHBoxLayout()
        lead_row.setSpacing(8)
        self.lead_edit = QComboBox()
        for minutes in LEAD_MINUTE_OPTIONS:
            self.lead_edit.addItem(t("准时") if minutes == 0 else t("提前 {n} 分钟", n=minutes), minutes)
        lead_index = self.lead_edit.findData(event.lead_minutes if event else CONFIG.reminder["default_lead_minutes"])
        self.lead_edit.setCurrentIndex(max(0, lead_index))
        lead_row.addWidget(QLabel("提前提醒"))
        lead_row.addWidget(self.lead_edit, 2)
        lead_row.addStretch(1)
        form.addLayout(lead_row)

        self.repeat_edit.currentIndexChanged.connect(self._sync_repeat_row)
        self.interval_spin.valueChanged.connect(self._sync_repeat_row)
        self.interval_unit.currentIndexChanged.connect(self._sync_repeat_row)
        self.time_edit.timeChanged.connect(self._refresh_preview)
        self.lead_edit.currentIndexChanged.connect(self._refresh_preview)
        self.title_edit.returnPressed.connect(self.save)
        self._sync_repeat_row()

        # 表单一整块放进滚动区：英文换行 + 多条日程时内容会变高，
        # 小屏幕上由滚动条承接，而不是把底部按钮挤出窗口。
        self.scroll = QScrollArea(self.content)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setStyleSheet(
            "QScrollArea{background: transparent; border: none;}"
            "QScrollArea > QWidget > QWidget{background: transparent;}"
        )
        self.scroll_body = QWidget()
        self.scroll_body.setObjectName("dialogScrollBody")
        body_layout = QVBoxLayout(self.scroll_body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(6)
        body_layout.addWidget(scope)
        body_layout.addLayout(form)
        self.list_title = QLabel()
        self.list_title.setObjectName("hint")
        self.list_title.hide()
        body_layout.addWidget(self.list_title)
        self.list_host = QVBoxLayout()
        self.list_host.setSpacing(5)
        body_layout.addLayout(self.list_host)
        body_layout.addStretch(1)
        self.scroll.setWidget(self.scroll_body)
        outer.addWidget(self.scroll, 1)

        self.status = QLabel("")
        self.status.setObjectName("hint")
        self.status.setWordWrap(True)
        self.status.hide()
        outer.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        cancel = QPushButton("关闭")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        save = QPushButton("保存提醒" if self.note_id else "添加日程")
        save.setObjectName("primary")
        save.setDefault(True)
        save.setCursor(Qt.PointingHandCursor)
        save.clicked.connect(self.save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        outer.addLayout(buttons)

        self.drag.add(self.content)
        self.edge_drag = EdgeDrag(self)
        self._layers.sync()
        self.edge_drag.sync()
        retranslate_tree(self)
        self._update_date_field()
        self._sync_quick_chips()
        self._refresh_preview()

    def _scope_text(self) -> str:
        if not self.note_id:
            return t("这条日程只出现在主控面板，不会绑定到某张便签。")
        note = self.store.notes.get(self.note_id)
        name = (note.title if note else "") or t("未命名便签")
        return t("提醒将绑定便签「{name}」，到点会通知并高亮该便签。", name=name)

    def events_for_scope(self) -> list[Event]:
        if self.note_id:
            note = self.store.notes.get(self.note_id)
            return list(note.reminders) if note else []
        return [item for item in self.store.all_events() if not item.note_id and not item.done]

    def refresh_list(self) -> None:
        while self.list_host.count():
            item = self.list_host.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        events = sorted(self.events_for_scope(), key=lambda item: item.at)
        if events:
            self.list_title.setText(t("已有提醒 · {n}", n=len(events)))
            self.list_title.show()
        else:
            self.list_title.hide()
        if not events:
            empty = QLabel(t("还没有提醒"))
            empty.setObjectName("sub")
            self.list_host.addWidget(empty)
            self._fit_height()
            return
        for event in events:
            row = QWidget()
            row.setObjectName("reminderRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(9, 5, 6, 5)
            layout.setSpacing(7)
            text = QLabel(describe(event))
            text.setWordWrap(True)
            text.setStyleSheet("background: transparent;")
            layout.addWidget(text, 1)
            target = event.countdown_target()
            countdown = QLabel(humanize_delta(target) if target else t("已过期"))
            countdown.setStyleSheet(f"background: transparent; color: {TEXT_SUB}; font-size: 11px;")
            countdown.setToolTip(t("距离提醒开始的时间"))
            layout.addWidget(countdown)
            remove = IconButton("trash", t("删除这条提醒"), 24, 13, tint=DANGER)
            remove.clicked.connect(lambda _=False, eid=event.id: self.delete_event(eid))
            layout.addWidget(remove)
            self.list_host.addWidget(row)
        self._fit_height()

    def delete_event(self, event_id: str) -> None:
        self.store.remove_event(event_id)
        self.refresh_list()
        self.app.refresh_panel()
        self._fit_height()

    def save(self) -> None:
        at = self._compose_at()
        title = self.title_edit.text().strip()
        repeat = self._current_repeat()
        lead = int(self.lead_edit.currentData())
        if self.editing is None and repeat not in ("none", "") and at <= datetime.now():
            # 新建的重复日程若起点已过，直接推进到下一次，避免引擎把 12 小时
            # 内的旧时刻当成“补发”立刻弹提醒（预览里显示的也是下一次）。
            upcoming = next_occurrence(at, repeat, datetime.now())
            if upcoming is not None:
                at = upcoming
        if self.editing is not None:
            self.editing.title = title or self.editing.title or t("提醒")
            self.editing.at = at
            self.editing.repeat = repeat
            self.editing.lead_minutes = lead
            self.editing.fired_at = None
            self.editing.enabled = True
            self.editing.done = False
            self.store.update_event(self.editing.id)
        else:
            event = Event(
                title=title or t("提醒"),
                at=at,
                repeat=repeat,
                lead_minutes=lead,
                note_id=self.note_id,
            )
            self.store.add_event(event)
        self.app.refresh_panel()
        self.refresh_list()
        self._show_status(t("已保存：{title}", title=title or t("提醒")))
        if self.editing is None:
            self.title_edit.clear()
            moment = _default_moment()
            self._set_date(QDate(moment.year, moment.month, moment.day))
            self.time_edit.setTime(QTime(moment.hour, moment.minute))

    def closeEvent(self, event: QCloseEvent) -> None:
        self._close_calendar()
        super().closeEvent(event)
