from __future__ import annotations

import json
import os
import sys
import shutil
import tempfile
from pathlib import Path
from typing import Any

from .constants import (
    AUTOSTART_FILE,
    CONFIG_FILE,
    DATA_DIR,
    DEFAULT_CONFIG,
    FROZEN,
    LEGACY_CONFIG_FILE,
    LAUNCH_SCRIPT,
    SCHEMA_VERSION,
)
from .logging_setup import get_logger


def ensure_data_dir() -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass


def _merge_defaults(target: dict, defaults: dict) -> dict:
    for key, value in defaults.items():
        if isinstance(value, dict):
            # 配置文件被手工改坏时，分组可能是字符串/列表；这里重建为 dict，
            # 而不是让 AttributeError 把整份配置回退成默认值。
            current = target.get(key)
            if not isinstance(current, dict):
                current = {}
            target[key] = _merge_defaults(current, value)
        elif key not in target:
            target[key] = value
    return target


def _fsync_dir(directory: Path) -> None:
    """把目录项也刷到磁盘，掉电后 rename 才算真正落盘。"""
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _rotate_backup(path: Path, keep: int) -> None:
    """写入前把上一份完整文件轮转成 .bak.1，依次后移。

    这是对「文件能解析但内容被逻辑 bug 写坏」的兜底：解析失败的备份
    由 read_json 负责，这里保证每次保存都留下最近几份可用数据。
    """
    if keep <= 0 or not path.exists():
        return
    try:
        for index in range(keep - 1, 0, -1):
            source = path.with_name(f"{path.name}.bak.{index}")
            if source.exists():
                os.replace(source, path.with_name(f"{path.name}.bak.{index + 1}"))
        os.replace(path, path.with_name(f"{path.name}.bak.1"))
    except OSError:
        pass


def atomic_write_json(path: Path, payload: dict, backups: int = 0) -> bool:
    """临时文件 + 原子替换写入 JSON。

    ``backups`` 大于 0 时保留最近 N 份旧文件（``xxx.bak.1`` 最新），
    用于数据文件被逻辑错误覆盖后的恢复。写入失败只记日志并返回 False。
    """
    ensure_data_dir()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # 先完整序列化，避免写到一半才发现不可序列化
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        # 内容没变就不写：既省 IO，也避免拖动窗口时把有用的备份冲成中间状态
        try:
            if path.exists() and path.read_text(encoding="utf-8") == text:
                return True
        except OSError:
            pass
        fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            _rotate_backup(path, backups)
            os.replace(tmp_name, path)
            _fsync_dir(path.parent)
            return True
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
    except (OSError, TypeError, ValueError) as exc:
        get_logger("storage").error("写入 %s 失败：%s", path.name, exc)
        return False


def _read_dict_direct(path: Path) -> dict | None:
    """只读不备份，供损坏恢复时探测备份文件，避免递归产生 .corrupt。"""
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _backup_corrupt(path: Path) -> Path | None:
    try:
        from datetime import datetime

        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = path.with_name(f"{path.name}.bak.{ts}.corrupt")
        shutil.copy2(path, backup)
        return backup
    except Exception:
        return None


def read_json(path: Path) -> dict | None:
    """读取 JSON；损坏时备份原文件，并尝试从最近的成功备份恢复。

    恢复顺序为 ``xxx.bak.1`` → ``.bak.2`` → ``.bak.3``（由 atomic_write_json
    写入时轮转产生）。全都不行才返回 None，绝不抛异常。
    """
    data = _read_dict_direct(path)
    if data is not None:
        return data
    if not path.exists():
        # 首次运行属于正常情况，不要制造“读取失败”的噪音日志
        return None

    backup = _backup_corrupt(path)
    for index in (1, 2, 3):
        candidate = path.with_name(f"{path.name}.bak.{index}")
        restored = _read_dict_direct(candidate)
        if restored is not None:
            # 立刻修复主文件：否则下次退出保存时会把损坏内容轮转成 .bak.1，
            # 把真正可用的备份挤到 .bak.2，反复损坏几次后就无备份可用了。
            atomic_write_json(path, restored, backups=0)
            get_logger("storage").warning(
                "%s 损坏（已备份为 %s），已从 %s 恢复并写回",
                path.name,
                backup.name if backup else "失败",
                candidate.name,
            )
            return restored

    get_logger("storage").warning(
        "%s 损坏（已备份为 %s），且没有可用备份", path.name, backup.name if backup else "失败"
    )
    return None


def migrate_legacy_file(legacy: Path, target: Path) -> None:
    if target.exists() or not legacy.exists():
        return
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(legacy, target)
    except OSError:
        pass


class Config:
    def __init__(self, path: Path = CONFIG_FILE) -> None:
        self.path = path
        self._data: dict[str, Any] = {}
        self._listeners: list[tuple[str | None, callable]] = []
        self.load()

    def load(self) -> None:
        try:
            migrate_legacy_file(LEGACY_CONFIG_FILE, self.path)
            raw = read_json(self.path)
            if raw is None and self.path.exists():
                get_logger("config").warning("配置文件不可用，本次使用默认设置（原文件已备份）")
            if not isinstance(raw, dict):
                raw = {}
            self._data = _merge_defaults(raw, DEFAULT_CONFIG)
            self._data["version"] = SCHEMA_VERSION
            if self._data.get("startup") and self._data["startup"].get("autostart") is None:
                self._data["startup"]["autostart"] = self.is_autostart_installed()
        except Exception:
            get_logger("config").exception("读取配置时出错，回退到默认设置")
            self._data = _merge_defaults({}, DEFAULT_CONFIG)
            self._data["version"] = SCHEMA_VERSION
            try:
                if self._data.get("startup"):
                    self._data["startup"]["autostart"] = self.is_autostart_installed()
            except Exception:
                pass

    def save(self) -> bool:
        # 设置文件保留一份上一版，改坏设置后还能手动回滚
        return atomic_write_json(self.path, self._data, backups=1)

    def get(self, group: str, key: str, fallback: Any = None) -> Any:
        return self._data.get(group, {}).get(key, fallback)

    def set(self, group: str, key: str, value: Any, save: bool = True) -> None:
        self._data.setdefault(group, {})[key] = value
        if save:
            self.save()
        self._notify(group, key)

    def update_group(self, group: str, values: dict, save: bool = True) -> None:
        target = self._data.setdefault(group, {})
        target.update(values)
        if save:
            self.save()
        for key in values:
            self._notify(group, key)

    def reset_group(self, group: str) -> None:
        self._data[group] = _merge_defaults({}, DEFAULT_CONFIG.get(group, {}))
        if group == "startup":
            # 恢复默认并不删除实际的自启动文件，界面状态要跟真实文件保持一致
            self._data[group]["autostart"] = self.is_autostart_installed()
        self.save()
        self._notify(group, None)

    @property
    def appearance(self) -> dict:
        return self._data["appearance"]

    @property
    def reminder(self) -> dict:
        return self._data["reminder"]

    @property
    def startup(self) -> dict:
        return self._data["startup"]

    @property
    def data(self) -> dict:
        return self._data["data"]

    def subscribe(self, callback, group: str | None = None) -> None:
        self._listeners.append((group, callback))

    def _notify(self, group: str, key: str | None) -> None:
        for wanted_group, callback in list(self._listeners):
            if wanted_group in (None, group):
                try:
                    callback(group, key)
                except Exception:
                    pass

    def is_autostart_installed(self) -> bool:
        return AUTOSTART_FILE.exists()

    def autostart_entry_path(self) -> Path:
        return AUTOSTART_FILE

    def set_autostart(self, enabled: bool) -> bool:
        if enabled:
            ok = self._install_autostart()
        else:
            ok = self._remove_autostart()
        if ok:
            self._data["startup"]["autostart"] = enabled
            self.save()
            self._notify("startup", "autostart")
        return ok

    def _autostart_exec(self) -> str:
        args = "--hidden" if self._data["startup"].get("start_minimized") else ""
        if FROZEN:
            # AppImage 运行时会设置 APPIMAGE 指向 .AppImage 文件本身；
            # 直接写挂载目录里的 python 路径，重启后就不存在了。
            target = os.environ.get("APPIMAGE") or sys.executable
            return f'"{target}" {args}'.strip()
        if LAUNCH_SCRIPT.exists():
            # 项目目录可能含空格，.desktop 的 Exec 需要按 shell 规则引用
            return f'"{LAUNCH_SCRIPT}" {args}'.strip()
        script = Path(sys.argv[0]).resolve()
        return f'"{sys.executable}" "{script}" {args}'.strip()

    def _install_autostart(self) -> bool:
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Version=1.0\n"
            "Name=琉璃便签 GlassMemo\n"
            "Comment=开机自启动的半透明桌面便签\n"
            f"Exec={self._autostart_exec()}\n"
            "Icon=glassmemo\n"
            "Terminal=false\n"
            "Categories=Utility;Office;\n"
            "X-GNOME-Autostart-enabled=true\n"
            "StartupNotify=false\n"
        )
        try:
            AUTOSTART_FILE.parent.mkdir(parents=True, exist_ok=True)
            AUTOSTART_FILE.write_text(content, encoding="utf-8")
            AUTOSTART_FILE.chmod(0o644)
            return True
        except OSError:
            return False

    def _remove_autostart(self) -> bool:
        try:
            AUTOSTART_FILE.unlink(missing_ok=True)
            return True
        except OSError:
            return False

    def verify_autostart_entry(self) -> bool:
        if not self.is_autostart_installed():
            if self._data["startup"].get("autostart"):
                self._data["startup"]["autostart"] = False
                self.save()
                self._notify("startup", "autostart")
            return False
        try:
            text = AUTOSTART_FILE.read_text(encoding="utf-8")
        except OSError:
            return True
        expected = f"Exec={self._autostart_exec()}"
        # 路径或 --hidden 参数变化时同步更新，避免设置改了而自启项还是旧命令
        if expected not in text:
            self._install_autostart()
        return True


CONFIG = Config()
