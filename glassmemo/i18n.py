"""轻量国际化：中文为源语言，英文为内置翻译。

设计取舍：
- 中文原文直接作为翻译键，避免为几百条短文案另起一套 key；
- 静态界面文案在窗口/对话框构建完成后由 :func:`retranslate_tree` 统一替换，
  动态文案（带数字、日期、文件名）用 :func:`t` 在调用处翻译；
- 语言只在启动时读取，切换语言后需要重启程序，因此不需要反向翻译。

带英文复数/语序差异的句子请使用 ``{name}`` 占位符，不要预先拼好中文再翻译。
"""

from __future__ import annotations

import os
from datetime import datetime

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QFontComboBox,
    QGroupBox,
    QLabel,
    QMenu,
    QTabWidget,
    QWidget,
)

LANGUAGES = (("auto", "跟随系统"), ("zh", "中文"), ("en", "English"))

_CURRENT = "zh"

# 中文原文 -> 英文。拆行时保持“一条文案一行”，方便对照与补充。
_EN = {
    # ---------- 通用 ----------
    "琉璃便签": "GlassMemo",
    "琉璃便签 GlassMemo": "GlassMemo",
    "琉璃便签 · 主控面板": "GlassMemo · Control Panel",
    "琉璃便签 · 总设置": "GlassMemo · Settings",
    "琉璃便签提醒": "GlassMemo reminder",
    "琉璃便签 · 半透明桌面便签": "GlassMemo · Translucent notes",
    "GlassMemo · 半透明桌面便签": "GlassMemo · Translucent desktop notes",
    "半透明桌面便签 · 时间提醒 · 日程管理": "Translucent desktop notes · reminders · schedule",
    "总设置面板": "Settings",
    "总设置面板…": "Settings…",
    "跟随系统": "System default",
    "中文": "Chinese",
    "界面语言": "Language",
    "界面语言将在重启后生效": "Restart GlassMemo to apply the new language",
    "关闭": "Close",
    "关闭设置": "Close settings",
    "完成": "Done",
    "退出": "Quit",
    "今天": "Today",
    "明天": "Tomorrow",
    "后天": "+2 days",
    "下周": "Next week",
    "提醒": "Reminder",
    "已提醒": "Reminded",
    "已过期": "Overdue",
    "已过": "Overdue",
    "上午": "AM",
    "下午": "PM",
    "主控面板": "Control panel",
    "主控面板日程": "Control panel event",
    "未命名便签": "Untitled",
    "未命名": "Untitled",
    "新便签": "New note",
    "并打开便签": "and open the note",
    # ---------- 主控面板 ----------
    "新建便签": "New note",
    "新建日程": "New event",
    "便签": "Notes",
    "日程": "Schedule",
    "全部显示": "Show all",
    "全部隐藏": "Hide all",
    "搜索便签标题或内容…": "Search notes…",
    "按标题或正文过滤便签（Ctrl+F 聚焦）": "Filter notes by title or text (Ctrl+F)",
    "24 小时制": "24-hour clock",
    "开机自启动": "Autostart",
    "最小化到托盘": "Minimize to tray",
    "免打扰中": "Do not disturb",
    "打开总设置面板": "Open settings",
    "显示 / 隐藏这张便签": "Show / hide this note",
    "更多操作": "More actions",
    "空白便签": "Empty note",
    "置顶": "Pinned",
    "锁定": "Locked",
    "刚刚提醒": "Just now",
    "删除这条日程": "Delete this event",
    "稍后 10 分钟": "Snooze 10 min",
    "10 分钟后再提醒我": "Remind me again in 10 minutes",
    "收起这条提醒": "Dismiss this reminder",
    "已过期 · 待处理": "Overdue · pending",
    "未来 7 天没有安排，点右上角「新建日程」": "Nothing in the next 7 days · click “New event”",
    "还没有便签，点右上角「新建便签」开始": "No notes yet · click “New note” to start",
    "没有匹配「{query}」的便签": "No notes match “{query}”",
    "便签 · {shown} / {total}": "Notes · {shown} / {total}",
    "便签 · {total}": "Notes · {total}",
    "日程 · {count}": "Schedule · {count}",
    "{notes} 张便签 · {events} 条日程 · 今天 {today} 项": "{notes} note{notes_s} · {events} event{events_s} · {today} today",
    " · 免打扰中": " · DND",
    "便签「{title}」": "Note “{title}”",
    "{describe} · 来自{origin}": "{describe} · from {origin}",
    # ---------- 托盘 ----------
    "显示全部便签": "Show all notes",
    "隐藏全部便签": "Hide all notes",
    "测试通知": "Test notification",
    "系统通知已关闭或被静音，可在设置中开启": "Notifications are off or muted; enable them in settings",
    "退出琉璃便签": "Quit GlassMemo",
    # ---------- 便签窗口 ----------
    "{title} · 琉璃便签": "{title} · GlassMemo",
    "标题…": "Title…",
    "按住拖动便签，双击折叠": "Drag to move · double-click to collapse",
    "置顶显示": "Pin on top",
    "取消置顶": "Unpin",
    "已置顶": "Pinned",
    "便签颜色": "Note color",
    "透明度": "Opacity",
    "写点什么…": "Write something…",
    "🔒 已锁定": "🔒 Locked",
    "{count} 个提醒 · {stamp}": "{count} reminder{count_s} · {stamp}",
    "{count} 个提醒 · {delta}": "{count} reminder{count_s} · {delta}",
    "解锁": "Unlock",
    "锁定便签": "Lock note",
    "展开便签": "Expand note",
    "折叠便签": "Collapse note",
    "复制一份": "Duplicate",
    "更换颜色…": "Change color…",
    "调整透明度…": "Adjust opacity…",
    "应用到所有便签": "Apply to all notes",
    "删除便签": "Delete note",
    "应用到全部": "Apply to all",
    "自定义…": "Custom…",
    "恢复默认透明": "Reset opacity",
    "选择便签颜色": "Choose note color",
    "便签透明度": "Note opacity",
    "本便签": "This note",
    "跟随全局设置": "Use global setting",
    "使用全局值": "Use global value",
    "拖动调整大小": "Drag to resize",
    "移动便签": "Move note",
    # ---------- 重复规则与提醒文案 ----------
    "一次性": "Once",
    "仅一次": "Once",
    "每天": "Daily",
    "工作日": "Weekdays",
    "每周": "Weekly",
    "每月": "Monthly",
    "每年": "Yearly",
    "每月最后一天": "Month end",
    "自定义间隔": "Custom interval",
    "每 {count} {unit}": "Every {count} {unit}",
    "天": "days",
    "周": "weeks",
    "个月": "months",
    "年": "years",
    "{head}（{tail}）": "{head} ({tail})",
    "{head}（{clock} 提前提醒）": "{head} (early reminder at {clock})",
    "{head}（{day} {clock}）": "{head} ({day} {clock})",
    "{head}（{clock}）": "{head} ({clock})",
    "{n}秒后": "in {n}s",
    "{n}分钟后": "in {n} min",
    "{h}小时{m}分后": "in {h}h {m}m",
    "{h}小时后": "in {h}h",
    "{n}天后": "in {n}d",
    "{n}秒": "{n}s",
    "{n}分": "{n}m",
    "{h}时": "{h}h",
    "{n}天": "{n}d",
    "来自便签：{title}": "From note: {title}",
    "有一条提醒到时间了": "A reminder is due",
    # ---------- 提醒 / 日程对话框 ----------
    "每周几": "Weekday",
    "每月几号": "Day of month",
    "几月几日": "Month / day",
    "日期": "Date",
    "每天重复，无需选日期": "Repeats daily · no date needed",
    "工作日重复，无需选日期": "Repeats on weekdays · no date needed",
    "每月最后一天，无需选日期": "Repeats on the last day · no date needed",
    "按天数间隔，无需选日期": "Repeats every N days · no date needed",
    "提醒内容，例如「项目评审会议」": "Reminder title, e.g. “Project review”",
    "点击选择日期，日历按周一开头": "Click to pick a date · weeks start Monday",
    "快捷": "Quick",
    "提醒时间": "Time",
    "重复": "Repeat",
    "每": "Every",
    "重复一次": "repeat",
    "准时": "On time",
    "提前 {n} 分钟": "{n} min early",
    "提前提醒": "Remind early",
    "保存提醒": "Save reminder",
    "添加日程": "Add event",
    "这条日程只出现在主控面板，不会绑定到某张便签。": "This event appears only in the control panel; it is not attached to a note.",
    "提醒将绑定便签「{name}」，到点会通知并高亮该便签。": "This reminder is attached to “{name}”; the note is highlighted when it fires.",
    "还没有提醒": "No reminders yet",
    "距离提醒开始的时间": "Time until the reminder",
    "删除这条提醒": "Delete this reminder",
    # ---------- 设置：外观 ----------
    "外观与颜色": "Appearance",
    "提醒与日程": "Reminders",
    "启动与托盘": "Startup",
    "数据管理": "Data",
    "恢复本页默认": "Reset page",
    "会议记录": "Meeting notes",
    "琉璃半透明便签\n今天 15:30 项目评审\n记得带上上周的报表": "GlassMemo notes\nProject review today at 15:30\nBring last week's report",
    "玻璃质感": "Glass",
    "整体透明度": "Opacity",
    "圆角大小": "Corner radius",
    "模糊强度": "Blur strength",
    "启用毛玻璃模糊": "Enable frosted blur",
    "模糊后端：{backend}。{detail}": "Blur backend: {backend}. {detail}",
    "模糊强度由 Plasma「桌面效果 → 模糊」统一控制。": "Strength is controlled by Plasma Desktop Effects → Blur.",
    "模糊强度在此桌面由应用自身模拟。": "Blur strength is simulated by the app on this desktop.",
    "KWin 原生模糊": "KWin native blur",
    "Qt 半透明（无模糊）": "Qt translucency (no blur)",
    "窗口投影": "Window shadow",
    "文字": "Text",
    "全局字体": "Font",
    "影响主控面板与设置面板，便签正文使用同样字体": "Applies to the panel and settings; notes use the same font",
    "字号": "Font size",
    "自定义颜色…": "Custom color…",
    "实时预览": "Live preview",
    "预览使用当前全局设置。便签可单独设置颜色与透明度，右键便签 → 更换颜色 / 调整透明度。": "Preview uses the global settings. Each note can override color and opacity from its context menu.",
    # ---------- 设置：提醒 ----------
    "提醒方式": "Delivery",
    "启用提醒": "Enable reminders",
    "系统通知": "System notifications",
    "便签高亮闪烁": "Flash note",
    "提示音": "Sound",
    "发送测试提醒": "Send test reminder",
    "测试系统通知": "Test notification",
    "新提醒默认值": "New reminder defaults",
    "准时提醒": "On time",
    "默认提前量": "Default lead",
    "启用夜间免打扰": "Quiet hours",
    "从": "From",
    "到": "To",
    "使用 24 小时制": "Use 24-hour clock",
    "最近日程": "Upcoming events",
    "打开主控面板": "Open panel",
    # ---------- 设置：启动 ----------
    "登录系统后自动运行": "Start at login",
    "安装自启动项": "Install",
    "移除自启动项": "Remove",
    "启动与窗口行为": "Startup behavior",
    "启动时最小化到托盘": "Start minimized to tray",
    "恢复上次打开的便签": "Restore notes from last session",
    "关闭主控面板时缩到托盘": "Close panel to tray",
    "运行信息": "Runtime info",
    # ---------- 设置：数据 ----------
    "数据概览": "Overview",
    "打开数据目录": "Open data folder",
    "导出 JSON…": "Export JSON…",
    "导入 JSON…": "Import JSON…",
    "危险操作": "Danger zone",
    "清空所有便签": "Clear all notes",
    "重置所有设置": "Reset all settings",
    "自启动文件：{path}\n当前状态：{state}": "Autostart file: {path}\nStatus: {state}",
    "已启用": "Enabled",
    "未启用": "Disabled",
    "程序位置：{base}\n数据目录：{data}\nPython：{python}": "App: {base}\nData: {data}\nPython: {python}",
    "{notes} 张便签 · {events} 条日程 · 今天 {today} 项 · 共 {chars} 字": "{notes} note{notes_s} · {events} event{events_s} · {today} today · {chars} char{chars_s}",
    "数据文件：{path}": "Data file: {path}",
    "未来 14 天没有提醒": "No reminders in the next 14 days",
    "时间": "Time",
    "今天 {clock}": "today {clock}",
    "明天 {clock}": "tomorrow {clock}",
    "上个月": "Previous month",
    "下个月": "Next month",
    "上一年": "Previous year",
    "下一年": "Next year",
    "当前选择：{date}\n点击展开日历，周一为一周第一天": "Selected: {date}\nClick to open the calendar · weeks start Monday",
    "将在 {when} 提醒": "Reminds {when}",
    "将在 {when} 提醒（提前 {n} 分钟）": "Reminds {when} ({n} min early)",
    "提前提醒时间已过，将在保存后立即提醒": "The early reminder time has passed; it will remind right after saving",
    "所选时间已过，保存后会立即提醒": "That time has passed; saving will remind you right away",
    "今天该时间已过，已改为 {clock}": "That time has already passed today; moved to {clock}",
    "已保存：{title}": "Saved: {title}",
    "已有提醒 · {n}": "Existing reminders · {n}",
    "开机自启动已开启": "Autostart enabled",
    "开机自启动已关闭": "Autostart disabled",
    "写入自启动文件失败，请检查权限": "Could not write the autostart file; check permissions",
    "已把 {color} 应用到全部便签": "Applied {color} to all notes",
    "选择默认便签颜色": "Choose default note color",
    "当前默认色 {color}": "Default color {color}",
    "测试提醒": "Test reminder",
    "已触发一次测试提醒": "Test reminder sent",
    "恢复默认": "Restore defaults",
    "确定要把「{page}」这一页的设置恢复为默认值？": "Restore the default settings for “{page}”?",
    "已恢复默认设置": "Defaults restored",
    "导出数据": "Export data",
    "JSON 文件 (*.json)": "JSON files (*.json)",
    "已导出到 {path}": "Exported to {path}",
    "导出失败": "Export failed",
    "导入数据": "Import data",
    "导入失败": "Import failed",
    "文件内容不是琉璃便签的导出格式。": "The file is not a GlassMemo export.",
    "已导入 {count} 张便签": "Imported {count} note{count_s}",
    "清空便签": "Clear notes",
    "确定删除全部便签与提醒？此操作不可撤销。": "Delete all notes and reminders? This cannot be undone.",
    "已清空所有便签": "All notes cleared",
    "重置设置": "Reset settings",
    "确定把所有设置恢复为默认值？便签数据不会被删除。": "Reset all settings? Notes are kept.",
    "设置已恢复默认": "Settings reset",
    # ---------- 颜色名称 ----------
    "柠檬": "Lemon",
    "蜜桃": "Peach",
    "樱粉": "Sakura",
    "薰衣草": "Lavender",
    "晴空": "Sky",
    "薄荷": "Mint",
    "嫩芽": "Sprout",
    "焦糖": "Caramel",
    "石墨": "Graphite",
    "纯白": "White",
}

_MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_WEEKDAYS_EN = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def current_language() -> str:
    return _CURRENT


def detect_language(value: str | None = None) -> str:
    """把 auto / zh / en 或系统环境解析成实际语言。"""
    # 环境变量用于强制验证英文界面（优先级高于配置，但只接受明确语言）
    forced = (os.environ.get("GLASSMEMO_LANG") or "").strip().lower()
    if forced[:2] in ("zh", "en"):
        return forced[:2]
    choice = (value or "auto").strip().lower()
    if choice in ("zh", "en"):
        return choice
    for name in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        raw = (os.environ.get(name) or "").strip().lower()
        if not raw:
            continue
        if raw[:2] in ("zh", "en"):
            return raw[:2]
    # C/POSIX 或其它语言：保持中文界面（项目默认语言）
    return "zh"


def set_language(value: str | None) -> str:
    global _CURRENT
    _CURRENT = detect_language(value)
    return _CURRENT


def t(text: str, **kwargs) -> str:
    template = _EN.get(text, text) if _CURRENT == "en" else text
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return template
    return template


def plural_s(count) -> str:
    """英文复数词尾：1 用单数，其余加 s；中文模板忽略该占位符。"""
    if _CURRENT != "en":
        return ""
    try:
        return "" if abs(int(count)) == 1 else "s"
    except (TypeError, ValueError):
        return "s"


def tr_text(text: str) -> str:
    """翻译已经拼好的界面文本，保留首尾空白（按钮图标缩进依赖它）。"""
    if _CURRENT != "en" or not text:
        return text
    stripped = text.strip()
    translated = _EN.get(stripped)
    if translated is None:
        return text
    return text.replace(stripped, translated, 1)


def short_date(moment: datetime) -> str:
    """12月12日 / Dec 12（不含星期）。"""
    if _CURRENT == "en":
        return f"{_MONTHS_EN[moment.month - 1]} {moment.day}"
    return f"{moment.month}月{moment.day}日"


def date_label(moment: datetime) -> str:
    """12月12日 · 五 / Dec 12 · Fri。"""
    if _CURRENT == "en":
        return f"{_MONTHS_EN[moment.month - 1]} {moment.day} · {_WEEKDAYS_EN[moment.weekday()]}"
    return f"{moment.month}月{moment.day}日 · {'一二三四五六日'[moment.weekday()]}"


def date_field_label(moment: datetime) -> str:
    """日期按钮上的短格式；同年省略年份，给窄窗口留空间。"""
    if _CURRENT == "en":
        base = f"{_WEEKDAYS_EN[moment.weekday()]}, {_MONTHS_EN[moment.month - 1]} {moment.day}"
        if moment.year != datetime.now().year:
            base += f", {moment.year}"
        return base
    base = f"{moment.month}月{moment.day}日 · 周{'一二三四五六日'[moment.weekday()]}"
    if moment.year != datetime.now().year:
        base = f"{moment.year}年{base}"
    return base


def full_date_label(moment: datetime) -> str:
    """完整日期，用于提示文字。"""
    if _CURRENT == "en":
        return f"{_WEEKDAYS_EN[moment.weekday()]}, {_MONTHS_EN[moment.month - 1]} {moment.day}, {moment.year}"
    return f"{moment.year}年{moment.month}月{moment.day}日 · 周{'一二三四五六日'[moment.weekday()]}"


_MONTHS_FULL_EN = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def month_title(year: int, month: int) -> str:
    """日历标题：2026 年 12 月 / December 2026。"""
    if _CURRENT == "en":
        return f"{_MONTHS_FULL_EN[month - 1]} {year}"
    return f"{year} 年 {month} 月"


def date_edit_format() -> str:
    return "MMM d, yyyy" if _CURRENT == "en" else "yyyy年M月d日"


def retranslate_tree(root: QWidget | QMenu) -> None:
    """把一棵控件树上的静态文案替换成当前语言。

    只处理标签、按钮、分组标题、下拉项、标签页标题、占位符与工具提示；
    绝不碰 QLineEdit / QTextEdit 的正文，避免把用户数据当界面文案翻译。
    数据驱动的标签请设置 ``i18nSkip`` 属性。
    """
    if _CURRENT != "en" or root is None:
        return
    widgets: list[QWidget] = [root] if isinstance(root, QWidget) else []
    if isinstance(root, QWidget):
        widgets.extend(root.findChildren(QWidget))

    for widget in widgets:
        if widget.property("i18nSkip"):
            continue
        tip = widget.toolTip()
        if tip:
            new_tip = tr_text(tip)
            if new_tip != tip:
                widget.setToolTip(new_tip)
        if hasattr(widget, "placeholderText") and hasattr(widget, "setPlaceholderText"):
            placeholder = widget.placeholderText()
            if placeholder:
                new_text = tr_text(placeholder)
                if new_text != placeholder:
                    widget.setPlaceholderText(new_text)
        if isinstance(widget, QComboBox):
            # 字体族名是数据不是界面文案，改写 item 文本会破坏 QFontComboBox 的选择
            if isinstance(widget, QFontComboBox):
                continue
            for index in range(widget.count()):
                old = widget.itemText(index)
                new = tr_text(old)
                if new != old:
                    widget.setItemText(index, new)
        elif isinstance(widget, QTabWidget):
            for index in range(widget.count()):
                old = widget.tabText(index)
                new = tr_text(old)
                if new != old:
                    widget.setTabText(index, new)
        elif isinstance(widget, QGroupBox):
            old = widget.title()
            new = tr_text(old)
            if new != old:
                widget.setTitle(new)
        elif isinstance(widget, (QLabel, QAbstractButton)):
            old = widget.text()
            if old:
                new = tr_text(old)
                if new != old:
                    widget.setText(new)

    actions = root.findChildren(QAction) if isinstance(root, (QWidget, QMenu)) else []
    if isinstance(root, QMenu):
        actions = list(actions) + root.actions()
    for action in actions:
        old = action.text()
        if old:
            new = tr_text(old)
            if new != old:
                action.setText(new)
