from __future__ import annotations

import faulthandler
import sys
import threading
import traceback
from datetime import datetime

from .constants import DATA_DIR
from .logging_setup import get_logger, setup_logging

# faulthandler 需要长期持有文件句柄，否则 C 级崩溃时写不进去
_fault_handle = None
_installed = False
_MAX_CRASH_FILES = 10


def _unique_path(prefix: str, suffix: str, stamp: str):
    path = DATA_DIR / f"{prefix}-{stamp}{suffix}"
    index = 1
    while path.exists():
        path = DATA_DIR / f"{prefix}-{stamp}-{index}{suffix}"
        index += 1
    return path


def _prune(directory, pattern: str, keep: int) -> None:
    try:
        files = sorted(directory.glob(pattern), key=lambda item: item.stat().st_mtime, reverse=True)
    except OSError:
        return
    for stale in files[keep:]:
        try:
            stale.unlink()
        except OSError:
            pass


def _enable_faulthandler() -> None:
    """记录原生崩溃（段错误、Qt/C 扩展 abort）的调用栈。

    这类崩溃不会走 sys.excepthook，之前遇到的
    `Fatal Python error: none_dealloc` 就属于这种，只能靠 faulthandler 留证。
    """
    global _fault_handle
    if _fault_handle is not None:
        return
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        fault_path = DATA_DIR / "fault.log"
        mode = "a"
        try:
            # 原生崩溃栈很长，超过 512 KB 就重新开始，避免无限增长
            if fault_path.exists() and fault_path.stat().st_size > 512_000:
                mode = "w"
        except OSError:
            pass
        _fault_handle = fault_path.open(mode, encoding="utf-8")
        _fault_handle.write(f"\n===== 启动 {datetime.now().isoformat()} =====\n")
        _fault_handle.flush()
        faulthandler.enable(file=_fault_handle, all_threads=True)
    except (OSError, ValueError):
        _fault_handle = None


def _write_crash_report(exc_type, exc_value, exc_traceback) -> None:
    """保留原有的 crash-*.log 文件，方便用户直接打包反馈。"""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        log_path = _unique_path("crash", ".log", stamp)
        with log_path.open("w", encoding="utf-8") as handle:
            handle.write("GlassMemo Crash Report\n")
            handle.write(f"Time: {datetime.now().isoformat()}\n")
            handle.write(f"Python: {sys.version}\n")
            handle.write(f"Executable: {sys.executable}\n")
            handle.write(f"argv: {sys.argv}\n\n")
            traceback.print_exception(exc_type, exc_value, exc_traceback, file=handle)
            # 附上全部线程栈：有些问题表面在一个线程，根因在另一个
            try:
                faulthandler.dump_traceback(file=handle, all_threads=True)
            except (OSError, ValueError):
                pass
        _prune(DATA_DIR, "crash-*.log", _MAX_CRASH_FILES)
        get_logger("crash").error(
            "未捕获异常，已写入 %s", log_path.name, exc_info=(exc_type, exc_value, exc_traceback)
        )
    except Exception:
        pass


def _thread_hook(args) -> None:
    if args.exc_type is SystemExit:
        return
    get_logger("crash").error(
        "线程 %s 未捕获异常",
        getattr(args.thread, "name", "?"),
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
    )
    _write_crash_report(args.exc_type, args.exc_value, args.exc_traceback)


def _unraisable_hook(args) -> None:
    """__del__、Qt 回调清理阶段抛出的异常：只记录，不弹任何东西。"""
    try:
        get_logger("crash").warning(
            "未处理的清理期异常（%s）", getattr(args, "obj", None), exc_info=(args.exc_type, args.exc_value, args.exc_traceback)
        )
    except Exception:
        pass


def install_crash_log() -> None:
    """安装全局异常钩子，将未捕获异常写入 data/crash-*.log 与 data/app.log。"""
    global _installed

    setup_logging()
    _enable_faulthandler()

    def _excepthook(exc_type, exc_value, exc_traceback) -> None:
        if exc_type is SystemExit:
            return
        _write_crash_report(exc_type, exc_value, exc_traceback)
        # 保留默认 stderr 输出，从终端启动时仍能看到完整栈
        try:
            if sys.stderr is not None:
                traceback.print_exception(exc_type, exc_value, exc_traceback, file=sys.stderr)
        except Exception:
            pass

    sys.excepthook = _excepthook

    if not _installed:
        # 线程里的未捕获异常不会经过 sys.excepthook，需要单独接管
        if hasattr(threading, "excepthook"):
            threading.excepthook = _thread_hook
        if hasattr(sys, "unraisablehook"):
            sys.unraisablehook = _unraisable_hook
        _installed = True


def install_qt_message_handler() -> None:
    """把 Qt 自己的警告（xcb、字体、样式表解析失败等）也写进 app.log。

    Qt 的默认处理器直接写 stderr，托盘启动时什么都不剩；接进日志后排查
    “界面样式异常”这类问题才有据可查。
    """
    try:
        from PySide6.QtCore import QtMsgType, qInstallMessageHandler
    except ImportError:
        return

    logger = get_logger("qt")
    levels = {
        QtMsgType.QtDebugMsg: logger.debug,
        QtMsgType.QtInfoMsg: logger.info,
        QtMsgType.QtWarningMsg: logger.warning,
        QtMsgType.QtCriticalMsg: logger.error,
        QtMsgType.QtFatalMsg: logger.critical,
    }

    def _handler(mode, context, message) -> None:
        try:
            levels.get(mode, logger.warning)("%s", message)
        except Exception:
            pass

    try:
        qInstallMessageHandler(_handler)
    except Exception:
        pass


def log_environment() -> None:
    """启动时记录一份环境快照，崩溃报告之外还能看出运行条件。"""
    logger = get_logger("app")
    try:
        import PySide6
        from PySide6.QtCore import qVersion

        qt_version = qVersion()
        pyside_version = PySide6.__version__
    except Exception:
        qt_version = pyside_version = "?"
    logger.info(
        "启动：Python %s / PySide6 %s / Qt %s / 平台 %s",
        sys.version.split()[0],
        pyside_version,
        qt_version,
        sys.platform,
    )
