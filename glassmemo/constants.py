from __future__ import annotations

import os
import sys
from pathlib import Path

APP_ID = "glassmemo"
APP_NAME = "琉璃便签"
APP_TITLE = "琉璃便签 GlassMemo"
APP_VERSION = "1.0.0"
APP_SUMMARY = "半透明桌面便签 · 时间提醒 · 日程管理"

BASE_DIR = Path(__file__).resolve().parent.parent
PACKAGE_DIR = BASE_DIR / "glassmemo"
# PyInstaller/AppImage 下程序目录通常是只读挂载点，数据必须放到用户目录
FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    DATA_DIR = Path(os.environ.get("GLASSMEMO_DATA_DIR") or (Path.home() / ".local" / "share" / APP_ID))
else:
    DATA_DIR = Path(os.environ.get("GLASSMEMO_DATA_DIR") or (BASE_DIR / "data"))

CONFIG_FILE = DATA_DIR / "config.json"
NOTES_FILE = DATA_DIR / "notes.json"
LEGACY_CONFIG_FILE = Path.home() / ".config" / APP_ID / "config.json"
LEGACY_NOTES_FILE = Path.home() / ".local" / "share" / APP_ID / "notes.json"

AUTOSTART_FILE = Path.home() / ".config" / "autostart" / f"{APP_ID}.desktop"
LAUNCH_SCRIPT = BASE_DIR / "run.sh"

SCHEMA_VERSION = 1

PALETTE = [
    ("#FFF6B8", "柠檬"),
    ("#FFD9C0", "蜜桃"),
    ("#FFC7DA", "樱粉"),
    ("#E7D4FF", "薰衣草"),
    ("#C9E4FF", "晴空"),
    ("#BFF0E4", "薄荷"),
    ("#D8F5B8", "嫩芽"),
    ("#FFE0B8", "焦糖"),
    ("#E6E6EE", "石墨"),
    ("#FFFFFF", "纯白"),
]

DEFAULT_NOTE_COLOR = "#FFF6B8"
DEFAULT_NOTE_SIZE = (300, 360)
MIN_NOTE_SIZE = (180, 140)
MAX_NOTE_SIZE = (900, 1400)

DEFAULT_CONFIG = {
    "version": SCHEMA_VERSION,
    "general": {
        # auto：跟随系统语言；zh / en：固定界面语言（切换后重启生效）
        "language": "auto",
    },
    "appearance": {
        "opacity": 0.92,
        "blur_enabled": True,
        "blur_radius": 24,
        "corner_radius": 14,
        "shadow_enabled": True,
        "font_family": "Noto Sans CJK SC",
        "font_size": 15,
        "note_color": DEFAULT_NOTE_COLOR,
        "compact_toolbar": False,
    },
    "reminder": {
        "enabled": True,
        "notify": True,
        "flash": True,
        "beep": False,
        "default_lead_minutes": 5,
        "do_not_disturb_enabled": False,
        "do_not_disturb_from": "22:30",
        "do_not_disturb_to": "08:00",
        "clock_24h": True,
        "sound_file": "",
    },
    "startup": {
        "autostart": None,
        "start_minimized": True,
        "close_to_tray": True,
        "restore_notes": True,
    },
    "panel": {
        # 主控面板左（便签预览）/右（日程）两栏的比例，用户拖动分隔条后记住
        "split_ratio": 0.6,
        # 总设置「外观与颜色」页：左侧设置项 / 右侧实时预览的比例
        "appearance_split_ratio": 0.74,
        "panel_width": 900,
        "panel_height": 600,
        # 总设置面板尺寸（记住用户调整后的窗口大小）
        "settings_width": 1120,
        "settings_height": 780,
    },
    "data": {
        "notes_file": str(NOTES_FILE),
    },
}

REPEAT_OPTIONS = [
    ("none", "仅一次"),
    ("daily", "每天"),
    ("weekdays", "工作日"),
    ("weekly", "每周"),
    ("monthly", "每月"),
    ("yearly", "每年"),
    ("month_end", "每月最后一天"),
    ("custom", "自定义间隔"),
]

# 自定义间隔的单位：内部编码为 "单位:数量"，例如 "day:3" 表示每 3 天
REPEAT_UNITS = [
    ("day", "天"),
    ("week", "周"),
    ("month", "个月"),
    ("year", "年"),
]

LEAD_MINUTE_OPTIONS = [0, 1, 2, 3, 5, 10, 15, 30, 60, 120]
