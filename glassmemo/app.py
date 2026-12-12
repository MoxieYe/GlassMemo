from __future__ import annotations

import ctypes
import os
import shutil
import signal
import sys
import tempfile
from pathlib import Path

import PySide6
from PySide6.QtCore import QCoreApplication, QLocale, QLockFile, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from .config import CONFIG
from .constants import APP_TITLE, APP_VERSION, AUTOSTART_FILE, DATA_DIR, NOTES_FILE
from .controller import GlassMemoController
from .crashlog import install_crash_log, install_qt_message_handler, log_environment
from .i18n import current_language, set_language, t
from .logging_setup import get_logger

SERVER_NAME = f"{APP_TITLE.replace(' ', '')}-{str(NOTES_FILE)[-16:].replace('/', '_')}"

# 各输入法对应的平台输入上下文插件（QT_IM_MODULE 的取值 -> 插件文件名）
IM_PLUGIN_FILES = {
    "fcitx": ("libfcitx5platforminputcontextplugin.so", "libfcitxplatforminputcontextplugin.so"),
    "fcitx5": ("libfcitx5platforminputcontextplugin.so", "libfcitxplatforminputcontextplugin.so"),
    "ibus": ("libibusplatforminputcontextplugin.so",),
}
# 系统 Qt6 的插件目录，pip 版 PySide6 不会去这些地方找
SYSTEM_QT_PLUGIN_DIRS = (
    "/usr/lib/x86_64-linux-gnu/qt6/plugins",
    "/usr/lib64/qt6/plugins",
    "/usr/lib/qt6/plugins",
    "/usr/local/lib/qt6/plugins",
)
# 系统输入法插件会链接这些 Qt 库，预加载同名库才能让它们绑到 PySide6 的 Qt 上
IM_QT_LIBS = ("libQt6Core.so.6", "libQt6Gui.so.6", "libQt6Widgets.so.6", "libQt6DBus.so.6", "libQt6WaylandClient.so.6")


def _qt_root() -> Path:
    return Path(PySide6.__file__).resolve().parent / "Qt"


def _requested_im_module() -> str:
    """要用的输入法模块：优先 QT_IM_MODULE，其次 XMODIFIERS（Qt6 没有 XIM 了）。"""
    module = (os.environ.get("QT_IM_MODULE") or "").strip().lower()
    if module:
        return module
    modifiers = (os.environ.get("XMODIFIERS") or "").strip().lower()
    if modifiers.startswith("@im="):
        module = modifiers[4:].split(":")[0].strip()
        if module:
            os.environ["QT_IM_MODULE"] = module
    return module


def _find_system_im_plugin(names: tuple[str, ...]) -> Path | None:
    for root in SYSTEM_QT_PLUGIN_DIRS:
        base = Path(root) / "platforminputcontexts"
        for name in names:
            candidate = base / name
            if candidate.is_file():
                return candidate
    return None


def _preload_qt_libs(lib_dir: Path) -> None:
    """先用 PySide6 自带的 Qt 库占住 SONAME，系统插件随后就会链接同一套 Qt。"""
    for name in IM_QT_LIBS:
        path = lib_dir / name
        if not path.exists():
            continue
        try:
            ctypes.CDLL(str(path), mode=ctypes.RTLD_GLOBAL)
        except OSError:
            pass


def _link_im_plugin(source: Path) -> Path | None:
    """把系统插件软链到一个只放它自己的目录，避免 Qt 顺带加载系统的其它插件。"""
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()) / f"glassmemo-im-{os.getuid()}"
    target_dir = base / "platforminputcontexts"
    target = target_dir / source.name
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        if target.is_symlink() or target.exists():
            target.unlink()
        target.symlink_to(source)
    except OSError:
        try:  # 软链不行（挂载盘/只读）就复制一份
            shutil.copy2(source, target)
        except OSError:
            return None
    return base


def prepare_input_method() -> str:
    """让 pip 版 PySide6 用上系统的 fcitx5/ibus 平台输入法插件。

    PySide6 wheel 自带的 Qt 插件目录里没有 fcitx 插件，而 wheel 也不会去读系统
    的 qt6/plugins，于是会话里的 QT_IM_MODULE=fcitx 找不到对应插件，Qt 退回
    compose 空上下文——所有输入框都打不出中文。系统里 fcitx5-frontend-qt6 的
    插件本来是齐的，只是它链的是发行版的 Qt，直接 dlopen 会因私有符号版本不匹配
    失败；Qt 6 在次版本之间二进制兼容，所以先把 PySide6 自带的同名 Qt 库预加载
    进来，插件就能绑到同一套 Qt 上。

    必须在 QApplication 构造前调用（输入上下文是在那时创建的）。
    """
    module = _requested_im_module()
    names = IM_PLUGIN_FILES.get(module)
    if not names:
        return ""
    qt_root = _qt_root()
    bundled = qt_root / "plugins" / "platforminputcontexts"
    if any((bundled / name).exists() for name in names):
        return ""  # 自带插件够用（ibus 就是这种情况）
    source = _find_system_im_plugin(names)
    if source is None:
        return ""
    _preload_qt_libs(qt_root / "lib")
    link_root = _link_im_plugin(source)
    if link_root is None:
        return ""
    current = os.environ.get("QT_PLUGIN_PATH", "")
    paths = [item for item in current.split(":") if item]
    if str(link_root) not in paths:
        paths.insert(0, str(link_root))
    os.environ["QT_PLUGIN_PATH"] = ":".join(paths)
    return module


def parse_args(argv: list[str]) -> dict:
    result = {"install": False, "uninstall": False, "show": "--show" in argv, "hidden": "--hidden" in argv}
    if "--version" in argv or "-v" in argv:
        print(f"{t(APP_TITLE)} {APP_VERSION}")
        raise SystemExit(0)
    for item in argv:
        if item in ("--install-autostart", "--autostart"):
            result["install"] = True
        elif item in ("--uninstall-autostart", "--no-autostart"):
            result["uninstall"] = True
    return result


def claim_single_instance(show: bool = True) -> tuple[QLockFile | None, QLocalServer | None, bool]:
    logger = get_logger("app")
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        # 数据目录只读（只读挂载、权限问题）时仍然允许运行，只是无法保存
        logger.warning("数据目录不可写：%s，本次运行不会保存数据", DATA_DIR)

    try:
        lock = QLockFile(str(DATA_DIR / "instance.lock"))
        # 保留默认的陈旧判定，并额外按 PID 立即清理上次崩溃留下的锁；
        # 一旦设成 0（禁用陈旧判定），进程被强杀后锁会永远留着，应用再也起不来。
        lock.setStaleLockTime(30_000)
        lock.removeStaleLockFile()
        if not lock.tryLock(250):
            # 锁文件建不出来（目录只读）时不能误判成“已有实例”而静默退出
            error = lock.error()
            permission_error = getattr(QLockFile, "PermissionError", None)
            unknown_error = getattr(QLockFile, "UnknownError", None)
            if error in (permission_error, unknown_error):
                logger.warning("单实例锁不可用（%s），继续以独立实例启动", error)
                return None, None, True
            # 开机自启是 --hidden：已有实例在跑时静默退出，不能把主控面板弹出来
            if show:
                socket = QLocalSocket()
                socket.connectToServer(SERVER_NAME)
                if socket.waitForConnected(400):
                    socket.write(b"show")
                    socket.flush()
                    socket.waitForBytesWritten(400)
                    socket.disconnectFromServer()
            return None, None, False

        server = QLocalServer()
        server.setSocketOptions(QLocalServer.UserAccessOption)
        QLocalServer.removeServer(SERVER_NAME)
        if not server.listen(SERVER_NAME):
            # 唤醒通道失败不影响主功能，最多重复启动时开不出新窗口
            logger.warning("单实例唤醒通道创建失败：%s", server.errorString())
            server = None
        return lock, server, True
    except Exception:
        logger.exception("初始化单实例锁失败，继续以独立实例启动")
        return None, None, True


def main(argv: list[str] | None = None) -> int:
    install_crash_log()
    try:
        return _run(argv)
    except SystemExit:
        raise
    except BaseException:
        get_logger("app").exception("主程序异常退出")
        return 1


def _run(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    set_language(CONFIG.get("general", "language", "auto"))
    flags = parse_args(argv)

    if flags["install"]:
        ok = CONFIG.set_autostart(True)
        print(f"{t('开机自启动已开启' if ok else '写入自启动文件失败，请检查权限')} → {AUTOSTART_FILE}")
        return 0 if ok else 1
    if flags["uninstall"]:
        ok = CONFIG.set_autostart(False)
        print(t("开机自启动已关闭") if ok else t("写入自启动文件失败，请检查权限"))
        return 0 if ok else 1

    log_environment()
    QCoreApplication.setApplicationName(APP_TITLE)
    QCoreApplication.setOrganizationName("GlassMemo")
    QCoreApplication.setApplicationVersion(APP_VERSION)
    if current_language() == "en":
        QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
    else:
        QLocale.setDefault(QLocale(QLocale.Language.Chinese, QLocale.Country.China))

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    prepare_input_method()
    qapp = QApplication(sys.argv[:1])
    qapp.setQuitOnLastWindowClosed(False)
    qapp.setDesktopFileName("glassmemo")
    install_qt_message_handler()

    lock, server, is_primary = claim_single_instance(show=not flags["hidden"])
    if not is_primary:
        return 0

    if server is not None:
        def on_new_connection() -> None:
            connection = server.nextPendingConnection()
            if connection is None:
                return
            connection.readyRead.connect(lambda: (connection.readAll(), QTimer.singleShot(0, controller.show_panel)))
            connection.disconnected.connect(connection.deleteLater)

        server.newConnection.connect(on_new_connection)

    if flags["hidden"]:
        CONFIG.set("startup", "start_minimized", True, save=False)

    controller = GlassMemoController(qapp)
    controller.start()

    def request_quit(*_args) -> None:
        controller.quit()

    signal.signal(signal.SIGTERM, request_quit)
    signal.signal(signal.SIGINT, request_quit)
    # Qt 事件循环阻塞在 C 层时 Python 信号处理器不会执行（关机、Ctrl+C 会被
    # 一直压着直到下次字节码运行）。这个空转定时器提供执行点，保证退出前能落盘。
    signal_timer = QTimer(qapp)
    signal_timer.setInterval(400)
    signal_timer.timeout.connect(lambda: None)
    signal_timer.start()

    qapp.aboutToQuit.connect(controller.persist)
    if flags["show"]:
        controller.show_panel()
    code = qapp.exec()
    signal_timer.stop()
    get_logger("app").info("退出：code=%s", code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
