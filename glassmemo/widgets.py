from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractScrollArea,
    QAbstractSpinBox,
    QCheckBox,
    QFrame,
    QGraphicsBlurEffect,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .theme import ACCENT, TEXT_SUB, icon, readable_on, rgba


def set_text(widget: QWidget, text: str) -> None:
    """内容没变就别重设文本：setText 会触发重排与重绘。"""
    if widget.text() != text:
        widget.setText(text)


def set_style(widget: QWidget, css: str) -> None:
    """样式没变就别重设：每次 setStyleSheet 都会让 Qt 重新解析整段 CSS 并重刷控件。"""
    if widget.styleSheet() != css:
        widget.setStyleSheet(css)


class GlassEffects:
    """管理单个控件上的模糊/投影效果。

    QWidget.setGraphicsEffect 会销毁之前挂上去的效果对象，所以不能把效果实例
    长期缓存成属性再复用：一旦在模糊、投影、无效果之间来回切换，旧实例对应的
    C++ 对象已经被 Qt 释放，再调用它的方法就会抛
    "Internal C++ object ... already deleted"。这里只在需要时新建，并记住当前
    挂着的效果，状态没变就不重复设置。
    """

    def __init__(
        self,
        target: QWidget,
        shadow_radius: int = 34,
        shadow_offset: tuple[int, int] = (0, 10),
        shadow_color: QColor | None = None,
    ) -> None:
        self.target = target
        self.shadow_radius = shadow_radius
        self.shadow_offset = shadow_offset
        self.shadow_color = shadow_color or QColor(20, 22, 40, 120)
        self._kind: str | None = None
        self._radius = -1

    def detach(self) -> None:
        if self._kind is not None:
            self.target.setGraphicsEffect(None)
            self._kind = None
            self._radius = -1

    def apply(self, blur_on: bool, shadow_on: bool, blur_radius: int) -> None:
        radius = int(blur_radius)
        if not blur_on and not shadow_on:
            self.detach()
            return
        kind = "blur" if blur_on else "shadow"
        if kind == self._kind and (kind != "blur" or radius == self._radius):
            return
        if kind == "blur":
            effect = QGraphicsBlurEffect(self.target)
            effect.setBlurRadius(radius)
        else:
            effect = QGraphicsDropShadowEffect(self.target)
            effect.setBlurRadius(self.shadow_radius)
            effect.setOffset(*self.shadow_offset)
            effect.setColor(self.shadow_color)
        self.target.setGraphicsEffect(effect)
        self._kind = kind
        self._radius = radius


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, margin: tuple[int, int, int, int] = (14, 14, 14, 14)) -> None:
        super().__init__(parent)
        self.setProperty("card", True)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margin)
        self.body.setSpacing(10)


class IconButton(QPushButton):
    def __init__(self, icon_name: str, tooltip: str = "", size: int = 28, icon_size: int = 17, tint: str = "#4A4A55") -> None:
        super().__init__()
        self._icon_name = icon_name
        self.setObjectName("ghost")
        self.setIcon(icon(icon_name, tint, icon_size))
        self.setIconSize(QSize(icon_size, icon_size))
        self.setFixedSize(size, size)
        self.setFlat(True)
        self.setToolTip(tooltip)
        self.setCursor(QCursor(Qt.PointingHandCursor))


class TitleLabel(QLabel):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setObjectName("h2")


class HintLabel(QLabel):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setObjectName("hint")
        self.setWordWrap(True)


class FormRow(QWidget):
    def __init__(self, label: str, widget: QWidget, hint: str = "", label_width: int = 118) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.label = QLabel(label)
        self.label.setFixedWidth(label_width)
        self.label.setStyleSheet(f"color: {TEXT_SUB}; background: transparent;")
        layout.addWidget(self.label)
        layout.addWidget(widget, 1)
        self.setToolTip(hint)


class SliderRow(QWidget):
    valueChanged = Signal(float)

    def __init__(self, label: str, minimum: float, maximum: float, value: float, suffix: str = "", steps: int = 0) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.label = QLabel(label)
        self.label.setFixedWidth(112)
        self.label.setStyleSheet(f"color: {TEXT_SUB}; background: transparent;")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(minimum), int(maximum))
        self.slider.setValue(int(value))
        if steps:
            self.slider.setSingleStep(steps)
            self.slider.setPageStep(steps)
        self.slider.setFixedHeight(22)
        self.value_label = QLabel(f"{int(value)}{suffix}")
        self.value_label.setFixedWidth(52)
        self.value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.value_label.setStyleSheet(f"color: {TEXT_SUB}; background: transparent;")
        self.suffix = suffix
        layout.addWidget(self.label)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.value_label)
        self.slider.valueChanged.connect(self._emit)

    def _emit(self, value: int) -> None:
        self.value_label.setText(self._value_text(value))
        self.valueChanged.emit(float(value))

    def _value_text(self, value: int) -> str:
        return f"{value}{self.suffix}"

    def value(self) -> float:
        return float(self.slider.value())

    def set_value(self, value: float) -> None:
        raw = int(round(value))
        self.slider.blockSignals(True)
        self.slider.setValue(raw)
        self.slider.blockSignals(False)
        # 信号被屏蔽了 _emit，这里补一次，否则数值标签会停在旧值上
        self.value_label.setText(self._value_text(self.slider.value()))


class ColorSwatch(QPushButton):
    def __init__(self, color: str, name: str, size: int = 26) -> None:
        super().__init__()
        self._color = color
        self.setFixedSize(size, size)
        self.setCheckable(True)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setToolTip(name)
        # 选中态是通过样式表画的，只 update() 重绘不会重新应用边框样式
        self.toggled.connect(lambda _: self.update_style())
        self.update_style()

    def update_style(self) -> None:
        border = ACCENT if self.isChecked() else "rgba(255,255,255,0.75)"
        width = 2 if self.isChecked() else 1
        self.setStyleSheet(
            f"QPushButton{{background: {self._color}; border: {width}px solid {border};"
            "border-radius: 8px;} QPushButton:hover{border-color: #ffffff;}"
        )


class SwatchGrid(QWidget):
    colorPicked = Signal(str)

    def __init__(self, palette: list[tuple[str, str]], columns: int = 5) -> None:
        super().__init__()
        self.colors = palette
        self.buttons: list[ColorSwatch] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        rows = (len(self.colors) + columns - 1) // columns
        for row in range(rows):
            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            for index in range(columns):
                position = row * columns + index
                if position >= len(self.colors):
                    line.addStretch(1)
                    continue
                value, name = self.colors[position]
                button = ColorSwatch(value, name)
                button.clicked.connect(lambda _=False, v=value: self.colorPicked.emit(v))
                line.addWidget(button)
                self.buttons.append(button)
            line.addStretch(1)
            layout.addLayout(line)

    def select(self, color_value: str) -> None:
        for button in self.buttons:
            button.setChecked(button._color.lower() == color_value.lower())


class Switch(QCheckBox):
    def __init__(self, text: str = "", checked: bool = False) -> None:
        super().__init__(text)
        self.setChecked(checked)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setStyleSheet(
            f"QCheckBox::indicator{{width:38px;height:21px;border-radius:11px;"
            "background: rgba(0,0,0,0.16); border: 1px solid rgba(255,255,255,0.4);}"
            f"QCheckBox::indicator:checked{{background: {ACCENT}; border-color: {ACCENT};}}"
            f"QCheckBox::indicator:hover{{border-color: {ACCENT};}}"
        )


class ChipGroup(QWidget):
    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], current: str = "") -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.buttons: dict[str, QPushButton] = {}
        for value, label in options:
            button = QPushButton(label)
            button.setObjectName("chip")
            button.setCheckable(True)
            button.setCursor(QCursor(Qt.PointingHandCursor))
            button.setChecked(value == current)
            button.clicked.connect(lambda _=False, v=value: self.set_value(v))
            layout.addWidget(button)
            self.buttons[value] = button
        layout.addStretch(1)

    def set_value(self, value: str) -> None:
        for key, button in self.buttons.items():
            button.setChecked(key == value)
        self.changed.emit(value)

    def value(self) -> str:
        for key, button in self.buttons.items():
            if button.isChecked():
                return key
        return ""


class LayerStack:
    """让无边框窗口的「模糊背景层」与「内容层」始终铺满窗口并保持上下顺序。"""

    def __init__(self, window: QWidget, backdrop: QWidget, content: QWidget) -> None:
        self.window = window
        self.backdrop = backdrop
        self.content = content
        self.grip = None
        backdrop.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.sync()

    def attach_grip(self, grip) -> None:
        self.grip = grip
        self.sync()

    def sync(self) -> None:
        rect = self.window.rect()
        self.backdrop.setGeometry(rect)
        self.content.setGeometry(rect)
        self.backdrop.lower()
        self.content.raise_()
        if self.grip is not None:
            self.grip.place()


class GripHandle(QWidget):
    def __init__(self, owner: QWidget, corner: str = "bottom-right") -> None:
        super().__init__(owner)
        self.owner = owner
        self.corner = corner
        self.setFixedSize(18, 18)
        self.setCursor(QCursor(Qt.SizeFDiagCursor))
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setToolTip("拖动调整大小")

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor(0, 0, 0, 70))
        pen.setWidth(1)
        painter.setPen(pen)
        for offset in (4, 8, 12):
            painter.drawLine(18 - offset, 17, 17, 17 - offset)
        painter.end()

    def place(self) -> None:
        """贴到所属窗口的右下角。"""
        parent = self.parentWidget()
        if parent is None:
            return
        margin = 4
        self.move(parent.width() - self.width() - margin, parent.height() - self.height() - margin)

    def _target(self) -> QWidget:
        return self.owner.window()

    def mousePressEvent(self, event) -> None:
        target = self._target()
        self._start = event.globalPosition().toPoint()
        self._origin = target.geometry()
        self._minimum = target.minimumSizeHint()
        target.raise_()

    def mouseMoveEvent(self, event) -> None:
        if not hasattr(self, "_start"):
            return
        target = self._target()
        delta = event.globalPosition().toPoint() - self._start
        rect = self._origin
        min_w = max(180, self._minimum.width(), target.minimumWidth())
        min_h = max(140, self._minimum.height(), target.minimumHeight())
        # 使用窗口自己声明的上限：便签有 MAX_NOTE_SIZE，面板/设置面板则不应被
        # 便签的 900×1400 上限锁死（设置面板默认就有 1120 宽）。
        max_w = target.maximumWidth()
        max_h = target.maximumHeight()
        if max_w >= 16777215:
            max_w = 10000
        if max_h >= 16777215:
            max_h = 10000
        width = max(min_w, min(max_w, rect.width() + delta.x()))
        height = max(min_h, min(max_h, rect.height() + delta.y()))
        target.setGeometry(rect.x(), rect.y(), width, height)

    def mouseReleaseEvent(self, event) -> None:
        if hasattr(self, "_start"):
            del self._start


class DragHandle(QLabel):
    """标题栏左侧的显式拖动手柄：六点抓手，明确告诉用户"这里可以拖"。"""

    def __init__(self, parent: QWidget | None = None, size: int = 20) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignCenter)
        self.setCursor(QCursor(Qt.OpenHandCursor))
        self.setToolTip("按住拖动便签，双击折叠")
        self._pressed = False

    def set_tint(self, value: str) -> None:
        self._tint = value
        self.setPixmap(icon("grip", value, self.width() - 3).pixmap(self.width() - 3, self.width() - 3))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self.setCursor(QCursor(Qt.ClosedHandCursor))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._pressed = False
            self.setCursor(QCursor(Qt.OpenHandCursor))

    def enterEvent(self, event) -> None:
        self.setCursor(QCursor(Qt.ClosedHandCursor if self._pressed else Qt.OpenHandCursor))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.setCursor(QCursor(Qt.OpenHandCursor))
        super().leaveEvent(event)


class EdgeDrag(QObject):
    """窗口四周一圈的隐形拖动带：贴着边按下即可移动便签。

    无边框窗口没有系统标题栏，用户习惯直接抓边缘。这里做成四条细带
    （默认 6px），只在鼠标位于带内时才拦截事件，不影响正文编辑。
    """

    moved = Signal()

    def __init__(self, parent: QWidget, width: int = 6) -> None:
        super().__init__(parent)
        self._parent = parent
        self._width = width
        self._bands: dict[str, QWidget] = {}
        self._start = None
        self._origin = None
        self._build()

    def _build(self) -> None:
        spec = {
            "top": (Qt.CursorShape.SizeVerCursor, "移动便签"),
            "bottom": (Qt.CursorShape.SizeVerCursor, "移动便签"),
            "left": (Qt.CursorShape.SizeHorCursor, "移动便签"),
            "right": (Qt.CursorShape.SizeHorCursor, "移动便签"),
        }
        for name, (shape, tip) in spec.items():
            band = QWidget(self._parent)
            band.setAttribute(Qt.WA_TranslucentBackground, True)
            band.setCursor(QCursor(shape))
            band.setToolTip(tip)
            band.installEventFilter(self)
            self._bands[name] = band

    def _layout_band(self, name: str, rect: QRect) -> None:
        self._bands[name].setGeometry(rect)

    def sync(self) -> None:
        w = self._parent.width()
        h = self._parent.height()
        t = self._width
        self._layout_band("top", QRect(0, 0, w, t))
        self._layout_band("bottom", QRect(0, h - t, w, t))
        self._layout_band("left", QRect(0, t, t, max(0, h - 2 * t)))
        self._layout_band("right", QRect(w - t, t, t, max(0, h - 2 * t)))
        # 右下角留给缩放把手，避免两个热区打架
        self._bands["bottom"].setGeometry(0, h - t, max(0, w - t), t)
        self._bands["right"].setGeometry(w - t, t, t, max(0, h - t - t))
        # 窗口内容层铺满整个窗口，如果把拖动带 lower() 就会被内容层盖住，
        # 永远收不到鼠标事件；必须抬到内容层之上（只占边缘几像素）。
        for band in self._bands.values():
            band.raise_()
        if getattr(self._parent, "grip", None) is not None:
            self._parent.grip.raise_()

    def setEnabled(self, enabled: bool) -> None:
        for band in self._bands.values():
            band.setVisible(enabled)

    def eventFilter(self, watched, event) -> bool:
        kind = event.type()
        if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self._start = event.globalPosition().toPoint()
            self._origin = self._parent.window().geometry().topLeft()
            self._parent.window().raise_()
            return True
        if kind == QEvent.MouseMove and self._start is not None and event.buttons() & Qt.LeftButton:
            self._parent.window().move(self._origin + (event.globalPosition().toPoint() - self._start))
            self.moved.emit()
            return True
        if kind == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            self._start = None
            self._origin = None
            return True
        return False


class StatusDot(QWidget):
    def __init__(self, color: str = ACCENT, size: int = 8) -> None:
        super().__init__()
        self._color = color
        self.setFixedSize(size, size)

    def set_color(self, color: str) -> None:
        self._color = color
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setBrush(QColor(self._color))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(0, 0, self.width(), self.height())
        painter.end()


class DragArea(QObject):
    """无边框窗口的拖动区域：左键移动，双击折叠。

    可以挂在多个控件上（add）。除专门的拖动手柄外，还可以按"命中祖先"
    向上冒泡的方式把标题栏、底部等大片空白区域也变成可拖区，这样用户不必
    去瞄准窄缝。任何带焦点或可编辑的控件（QLineEdit / QTextEdit / 按钮）
    都不会被吞掉事件。
    """

    moved = Signal()
    double_clicked = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._parent = parent
        self._targets: list[QWidget] = []
        self._force: list[QWidget] = []
        self._start = None
        self._origin = None
        self._grabbed: QWidget | None = None

    def _window(self) -> QWidget:
        return self._parent.window()

    def add(self, *targets: QWidget, force: bool = False) -> "DragArea":
        """把控件（或其子树）加入拖动区。

        force=True 时连可编辑控件本身也可拖（例如便签锁定后的正文区）。
        """
        for target in targets:
            if target is None:
                continue
            if force and target not in self._force:
                self._force.append(target)
            if target in self._targets:
                continue
            self._targets.append(target)
            target.installEventFilter(self)
            viewport = target.viewport() if isinstance(target, QAbstractScrollArea) else None
            if viewport is not None:
                viewport.installEventFilter(self)
                if viewport not in self._targets:
                    self._targets.append(viewport)
        return self

    def remove(self, *targets: QWidget) -> None:
        for target in targets:
            if target in self._force:
                self._force.remove(target)
            if target in self._targets:
                target.removeEventFilter(self)
                self._targets.remove(target)
            viewport = target.viewport() if isinstance(target, QAbstractScrollArea) else None
            if viewport is not None and viewport in self._targets:
                viewport.removeEventFilter(self)
                self._targets.remove(viewport)

    def clear(self) -> None:
        self.remove(*self._targets)

    def _matched(self, widget: QWidget) -> QWidget | None:
        """向上找出 watched 所属的拖动区控件。"""
        current = widget
        while current is not None:
            if current in self._targets or current in self._force:
                return current
            current = current.parentWidget()
        return None

    def _owner(self, widget: QWidget) -> bool:
        return self._matched(widget) is not None

    @staticmethod
    def _interactive(widget: QWidget) -> bool:
        if isinstance(widget, (QLineEdit, QTextEdit, QAbstractButton, QAbstractSpinBox)):
            return True
        flags = widget.focusPolicy()
        return flags & (Qt.ClickFocus | Qt.StrongFocus) == flags and flags != Qt.NoFocus

    def _begin(self, pos) -> bool:
        self._start = pos
        self._origin = self._window().geometry().topLeft()
        return True

    def eventFilter(self, watched, event) -> bool:
        if not self._owner(watched):
            return False
        kind = event.type()
        matched = self._matched(watched)
        grabbable = matched in self._force or not self._interactive(watched)
        if kind == QEvent.ChildAdded and isinstance(event.child(), QWidget):
            self.add(event.child())
        if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton and grabbable:
            self._grabbed = watched
            return self._begin(event.globalPosition().toPoint())
        if kind == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton:
            if not grabbable:
                return False
            self._start = None
            self._grabbed = None
            self.double_clicked.emit()
            return True
        if kind == QEvent.MouseMove and self._start is not None and event.buttons() & Qt.LeftButton:
            self._window().move(self._origin + (event.globalPosition().toPoint() - self._start))
            self.moved.emit()
            return True
        if kind == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            # 只有真的在拖动时才吃掉松开事件；否则按钮收不到 release，clicked() 不会触发
            dragging = self._start is not None
            self._start = None
            self._origin = None
            self._grabbed = None
            return dragging
        if kind == QEvent.Leave and self._start is None:
            self._grabbed = None
        return False


def translucent_style(background: str, opacity: float, radius: int, border: bool = True) -> str:
    border_line = f"border: 1px solid {rgba('#FFFFFF', min(0.85, opacity + 0.15))};" if border else "border: none;"
    return f"background: {rgba(background, opacity)}; {border_line} border-radius: {radius}px;"


def contrast_text(background: str) -> str:
    return readable_on(background)
