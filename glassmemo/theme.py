from __future__ import annotations

import re

from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import QByteArray, QRectF, Qt

ACCENT = "#7A6FF0"
ACCENT_SOFT = "#9A8CF7"
TEXT_MAIN = "#2B2B33"
TEXT_SUB = "#6A6A78"
DANGER = "#E4574C"
SUCCESS = "#37B26B"


_CSS_RGBA = re.compile(
    r"^rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})"
    r"(?:\s*,\s*([0-9]*\.?[0-9]+)\s*)?\)$",
    re.IGNORECASE,
)


def color(value: str | QColor, fallback: str = "#FFFFFF") -> QColor:
    if isinstance(value, QColor):
        return value
    text = str(value or "")
    result = QColor(text)
    if not result.isValid():
        # QColor 不认识 CSS 的 rgba(...)，但本项目不少地方用 rgba() 生成颜色
        match = _CSS_RGBA.match(text.strip())
        if match:
            red, green, blue = (min(255, int(match.group(i))) for i in (1, 2, 3))
            alpha = float(match.group(4)) if match.group(4) else 1.0
            result = QColor(red, green, blue, round(max(0.0, min(1.0, alpha)) * 255))
    return result if result.isValid() else QColor(fallback)


def rgba(value: str | QColor, alpha: float, fallback: str = "#FFFFFF") -> str:
    c = color(value, fallback)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {max(0.0, min(1.0, alpha)):.3f})"


def mix(value: str | QColor, other: str, ratio: float) -> QColor:
    a = color(value)
    b = color(other)
    ratio = max(0.0, min(1.0, ratio))
    return QColor(
        round(a.red() * (1 - ratio) + b.red() * ratio),
        round(a.green() * (1 - ratio) + b.green() * ratio),
        round(a.blue() * (1 - ratio) + b.blue() * ratio),
    )


def readable_on(background: str | QColor, dark: str = TEXT_MAIN, light: str = "#FFFFFF") -> str:
    c = color(background)
    luminance = (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) / 255
    return dark if luminance > 0.62 else light


def app_qss(config) -> str:
    appearance = config.appearance
    radius = int(appearance["corner_radius"])
    family = appearance["font_family"] or "Noto Sans CJK SC"
    size = int(appearance["font_size"])
    radius_small = max(6, radius - 4)
    return f"""
    * {{
        font-family: "{family}";
        font-size: {size}px;
        color: {TEXT_MAIN};
        outline: none;
    }}
    QToolTip {{
        background: rgba(30, 30, 40, 0.92);
        color: #F2F2F6;
        border: none;
        border-radius: {radius_small}px;
        padding: 6px 9px;
    }}
    QLabel#h1 {{ font-size: {size + 5}px; font-weight: 700; }}
    QLabel#h2 {{ font-size: {size + 2}px; font-weight: 600; }}
    QLabel#sub {{ color: {TEXT_SUB}; font-size: {size - 1}px; }}
    QLabel#hint {{ color: {TEXT_SUB}; font-size: {size - 2}px; }}
    QLabel#mono {{ font-family: "Noto Sans Mono CJK SC"; }}
    QFrame[card="true"] {{
        background: rgba(255, 255, 255, 0.42);
        border: 1px solid rgba(255, 255, 255, 0.55);
        border-radius: {radius}px;
    }}
    QFrame[rail="true"] {{
        background: rgba(255, 255, 255, 0.28);
        border: none;
        border-radius: {radius}px;
    }}
    QPushButton {{
        background: rgba(255, 255, 255, 0.55);
        border: 1px solid rgba(255, 255, 255, 0.7);
        border-radius: {radius_small}px;
        padding: 7px 14px;
        color: {TEXT_MAIN};
    }}
    QPushButton:hover {{ background: rgba(255, 255, 255, 0.78); }}
    QPushButton:pressed {{ background: rgba(255, 255, 255, 0.4); }}
    QPushButton:disabled {{ color: rgba(0, 0, 0, 0.3); background: rgba(255, 255, 255, 0.25); }}
    QPushButton#primary {{
        background: {ACCENT};
        border: 1px solid rgba(255, 255, 255, 0.35);
        color: #FFFFFF;
        font-weight: 600;
    }}
    QPushButton#primary:hover {{ background: {ACCENT_SOFT}; }}
    QPushButton#primary:disabled {{ background: rgba(122, 111, 240, 0.4); color: rgba(255, 255, 255, 0.7); }}
    QPushButton#ghost {{
        background: rgba(255, 255, 255, 0.22);
        border: 1px solid rgba(255, 255, 255, 0.35);
        padding: 5px 10px;
    }}
    QPushButton#ghost:hover {{ background: rgba(255, 255, 255, 0.5); }}
    QPushButton#danger {{ background: rgba(228, 87, 76, 0.16); color: {DANGER}; border: 1px solid rgba(228, 87, 76, 0.3); }}
    QPushButton#danger:hover {{ background: rgba(228, 87, 76, 0.28); }}
    QPushButton#nav {{
        background: transparent;
        border: none;
        border-radius: {radius_small}px;
        padding: 9px 14px;
        text-align: left;
        color: {TEXT_MAIN};
    }}
    QPushButton#nav:hover {{ background: rgba(255, 255, 255, 0.45); }}
    QPushButton#nav:checked {{
        background: rgba(122, 111, 240, 0.20);
        color: #4B3FD0;
        font-weight: 600;
    }}
    QPushButton#chip {{
        background: rgba(255, 255, 255, 0.45);
        border: 1px solid rgba(255, 255, 255, 0.6);
        border-radius: {radius_small + 4}px;
        padding: 4px 10px;
        font-size: {size - 1}px;
    }}
    QPushButton#chip:hover {{ background: rgba(255, 255, 255, 0.75); }}
    QPushButton#chip:checked {{
        background: rgba(122, 111, 240, 0.22);
        border-color: rgba(122, 111, 240, 0.45);
        color: #4B3FD0;
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QComboBox {{
        background: rgba(255, 255, 255, 0.55);
        border: 1px solid rgba(255, 255, 255, 0.7);
        border-radius: {radius_small}px;
        padding: 6px 9px;
        selection-background-color: {ACCENT};
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus,
    QDoubleSpinBox:focus, QDateEdit:focus, QTimeEdit:focus, QComboBox:focus {{
        border: 1px solid rgba(122, 111, 240, 0.65);
        background: rgba(255, 255, 255, 0.75);
    }}
    QComboBox::drop-down {{ border: none; width: 20px; }}
    QComboBox QAbstractItemView {{
        background: rgba(252, 252, 255, 0.96);
        border: 1px solid rgba(0, 0, 0, 0.08);
        border-radius: {radius_small}px;
        padding: 4px;
        selection-background-color: rgba(122, 111, 240, 0.18);
        selection-color: {TEXT_MAIN};
        outline: none;
    }}
    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
    QDateEdit::up-button, QDateEdit::down-button,
    QTimeEdit::up-button, QTimeEdit::down-button {{ width: 14px; border: none; background: transparent; }}
    QCheckBox, QRadioButton {{ spacing: 7px; background: transparent; }}
    QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; }}
    QCheckBox::indicator {{
        border-radius: 5px;
        border: 1px solid rgba(0, 0, 0, 0.22);
        background: rgba(255, 255, 255, 0.7);
    }}
    QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
    QRadioButton::indicator {{
        border-radius: 9px;
        border: 1px solid rgba(0, 0, 0, 0.22);
        background: rgba(255, 255, 255, 0.7);
    }}
    QRadioButton::indicator:checked {{ background: {ACCENT}; border: 4px solid rgba(255, 255, 255, 0.9); }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: rgba(0, 0, 0, 0.12);
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
    QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: 1px solid rgba(0, 0, 0, 0.16);
        width: 13px;
        height: 13px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    QSlider::handle:horizontal:hover {{ border-color: {ACCENT}; }}
    QListWidget, QTreeWidget, QTableWidget {{
        background: transparent;
        border: none;
        outline: none;
    }}
    QListWidget::item {{ border-radius: {radius_small}px; padding: 0px; margin: 0px; }}
    QListWidget::item:selected {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: rgba(0, 0, 0, 0.22); border-radius: 4px; min-height: 28px; }}
    QScrollBar::handle:vertical:hover {{ background: rgba(0, 0, 0, 0.35); }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; width: 0px; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: rgba(0, 0, 0, 0.22); border-radius: 4px; min-width: 28px; }}
    QMenu {{
        background: rgba(250, 250, 253, 0.97);
        border: 1px solid rgba(0, 0, 0, 0.08);
        border-radius: {radius_small + 2}px;
        padding: 6px;
    }}
    QMenu::item {{ padding: 7px 22px 7px 14px; border-radius: {radius_small}px; }}
    QMenu::item:selected {{ background: rgba(122, 111, 240, 0.18); }}
    QMenu::separator {{ height: 1px; background: rgba(0, 0, 0, 0.08); margin: 5px 8px; }}
    QProgressBar {{
        background: rgba(0, 0, 0, 0.08);
        border: none;
        border-radius: 3px;
        height: 6px;
        text-align: center;
    }}
    QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
    QSplitter::handle {{ background: transparent; }}
    """


_ICON_PATHS = {
    "plus": '<path d="M12 5v14M5 12h14" stroke="{c}" stroke-width="1.9" stroke-linecap="round"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18" stroke="{c}" stroke-width="1.9" stroke-linecap="round"/>',
    "pin": '<path d="M9 3h6l-1 6 4 3v2H6v-2l4-3-1-6z" fill="{c}"/><path d="M12 14v7" stroke="{c}" stroke-width="1.9" stroke-linecap="round"/>',
    "bell": '<path d="M6 10a6 6 0 1112 0c0 4 1.5 5.5 2 6H4c.5-.5 2-2 2-6z" fill="{c}"/><path d="M10 19a2 2 0 004 0" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/>',
    "palette": '<path d="M12 3a9 9 0 000 18c1 0 1.6-.7 1.6-1.5 0-.5-.2-.8-.5-1.1-.3-.3-.5-.7-.5-1.2 0-.8.7-1.4 1.5-1.4H16A5 5 0 0021 11c0-4.4-4-8-9-8z" fill="{c}"/><circle cx="7.5" cy="12" r="1.2" fill="#FFFFFF"/><circle cx="10" cy="8" r="1.2" fill="#FFFFFF"/><circle cx="15" cy="7.5" r="1.2" fill="#FFFFFF"/>',
    "opacity": '<path d="M12 3.5l4.5 5.2a6 6 0 11-9 0L12 3.5z" fill="none" stroke="{c}" stroke-width="1.7"/><path d="M8.6 13.4A4 4 0 0013 17" stroke="{c}" stroke-width="1.7" stroke-linecap="round"/>',
    "more": '<circle cx="6" cy="12" r="1.7" fill="{c}"/><circle cx="12" cy="12" r="1.7" fill="{c}"/><circle cx="18" cy="12" r="1.7" fill="{c}"/>',
    "gear": '<circle cx="12" cy="12" r="3.1" fill="none" stroke="{c}" stroke-width="1.7"/><path d="M12 3.5v2.2M12 18.3v2.2M4.9 7.8l1.9 1.1M17.2 15.1l1.9 1.1M4.9 16.2l1.9-1.1M17.2 8.9l1.9-1.1" stroke="{c}" stroke-width="1.7" stroke-linecap="round"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="9.5" rx="2.4" fill="{c}"/><path d="M8.2 10.5V8a3.8 3.8 0 017.6 0v2.5" fill="none" stroke="{c}" stroke-width="1.8"/>',
    "trash": '<path d="M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13" fill="none" stroke="{c}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    "copy": '<rect x="8" y="4" width="11" height="13" rx="2.4" fill="none" stroke="{c}" stroke-width="1.7"/><path d="M15 20H7a2 2 0 01-2-2V9" fill="none" stroke="{c}" stroke-width="1.7" stroke-linecap="round"/>',
    "clock": '<circle cx="12" cy="12" r="8.4" fill="none" stroke="{c}" stroke-width="1.7"/><path d="M12 7.2V12l3.2 2" fill="none" stroke="{c}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    "calendar": '<rect x="4" y="5.5" width="16" height="14" rx="3" fill="none" stroke="{c}" stroke-width="1.7"/><path d="M4 10h16M9 3.6v3.4M15 3.6v3.4" stroke="{c}" stroke-width="1.7" stroke-linecap="round"/>',
    "note": '<path d="M5 5.5h14v13H5z" fill="none" stroke="{c}" stroke-width="1.7" stroke-linejoin="round"/><path d="M8.5 9.5h7M8.5 13h5" stroke="{c}" stroke-width="1.7" stroke-linecap="round"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7" fill="none" stroke="{c}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>',
    "eye": '<path d="M2.5 12S6 6 12 6s9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6z" fill="none" stroke="{c}" stroke-width="1.7"/><circle cx="12" cy="12" r="2.8" fill="none" stroke="{c}" stroke-width="1.7"/>',
    "power": '<path d="M12 4v8" stroke="{c}" stroke-width="1.9" stroke-linecap="round"/><path d="M7.5 6.6a7 7 0 109 0" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round"/>',
    "chevron": '<path d="M9 6l6 6-6 6" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>',
    "note_small": '<path d="M4 6.5h16v11H4z" fill="{c}"/>',
    "windows": '<rect x="3.5" y="5" width="8" height="7" rx="1.4" fill="{c}"/><rect x="13" y="5" width="7.5" height="7" rx="1.4" fill="{c}" opacity="0.62"/><rect x="3.5" y="13.4" width="8" height="6" rx="1.4" fill="{c}" opacity="0.62"/><rect x="13" y="13.4" width="7.5" height="6" rx="1.4" fill="{c}"/>',
    "grip": '<g fill="{c}"><circle cx="9" cy="6" r="1.55"/><circle cx="15" cy="6" r="1.55"/><circle cx="9" cy="12" r="1.55"/><circle cx="15" cy="12" r="1.55"/><circle cx="9" cy="18" r="1.55"/><circle cx="15" cy="18" r="1.55"/></g>',
}

_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}


def icon(name: str, color_value: str = "#4A4A55", size: int = 20) -> QIcon:
    key = (name, color_value, size)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    # SVG 1.1 不认 CSS 的 rgba()，遇到 rgba 字符串会渲染成黑色。
    # 这里统一转成 #RRGGBB，透明度改由 painter 的 opacity 承担。
    tint = color(color_value)
    body = _ICON_PATHS.get(name, _ICON_PATHS["note"]).format(c=tint.name())
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'width="{size}" height="{size}">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    ratio = 2
    pixmap = QPixmap(size * ratio, size * ratio)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setOpacity(tint.alphaF())
    renderer.render(painter, QRectF(0, 0, size * ratio, size * ratio))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    result = QIcon(pixmap)
    _ICON_CACHE[key] = result
    return result


def app_icon(size: int = 128) -> QIcon:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="{size}" height="{size}">
    <defs>
      <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#9A8CF7"/>
        <stop offset="55%" stop-color="#7A6FF0"/>
        <stop offset="100%" stop-color="#5FB6E8"/>
      </linearGradient>
    </defs>
    <rect x="6" y="6" width="116" height="116" rx="30" fill="url(#g)"/>
    <rect x="26" y="26" width="76" height="62" rx="12" fill="#FFF6B8" opacity="0.95"/>
    <rect x="26" y="78" width="76" height="24" rx="12" fill="#FFFFFF" opacity="0.75"/>
    <rect x="38" y="40" width="52" height="7" rx="3.5" fill="#B9A94A"/>
    <rect x="38" y="55" width="40" height="7" rx="3.5" fill="#D2C37A"/>
    <circle cx="99" cy="99" r="20" fill="#FFFFFF" opacity="0.9"/>
    <circle cx="99" cy="99" r="20" fill="none" stroke="#7A6FF0" stroke-width="4"/>
    <path d="M99 89v10l7 5" fill="none" stroke="#7A6FF0" stroke-width="4.5" stroke-linecap="round"/>
    </svg>"""
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size * 2, size * 2))
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)
