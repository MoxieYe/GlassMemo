"""平台相关能力：KDE KWin 原生窗口模糊（X11 _KDE_NET_WM_BLUR_BEHIND_REGION）。

Qt 自带的 QGraphicsBlurEffect 在 X11 下只会采样桌面根窗口，会把便签后面
的其它窗口整块盖住；KWin 的模糊是在合成阶段完成的，能真正把背后的所有
内容（含其它应用窗口）一起磨砂，因此优先走 X11 属性。
"""

from __future__ import annotations

import ctypes
import os
from ctypes import POINTER, c_char_p, c_int, c_ubyte, c_long, c_ulong, c_void_p

BLUR_PROPERTY = "_KDE_NET_WM_BLUR_BEHIND_REGION"
_DROP_BLUR_PROPERTY = "_KDE_NET_WM_DROP_SHADOW_REGION"


class _X11:
    def __init__(self) -> None:
        self.lib = None
        self.display = None
        try:
            lib = ctypes.CDLL("libX11.so.6")
        except OSError:
            return
        lib.XOpenDisplay.restype = c_void_p
        lib.XOpenDisplay.argtypes = [c_char_p]
        lib.XInternAtom.restype = c_ulong
        lib.XInternAtom.argtypes = [c_void_p, c_char_p, c_int]
        lib.XChangeProperty.argtypes = [c_void_p, c_ulong, c_ulong, c_ulong, c_int, c_int, POINTER(c_ubyte), c_int]
        lib.XDeleteProperty.argtypes = [c_void_p, c_ulong, c_ulong]
        lib.XFlush.argtypes = [c_void_p]
        self.lib = lib
        self.display = lib.XOpenDisplay(None)

    def atom(self, name: bytes) -> int:
        if not self.display:
            return 0
        return int(self.lib.XInternAtom(self.display, name, 0))

    def set_cardinals(self, window_id: int, atom: int, values: list[int]) -> bool:
        if not self.display or not atom or not window_id:
            return False
        # X11 的 32 位属性在 64 位客户端上按 long 读取，必须用 c_long 填充，否则会读出脏数据
        array = (c_long * len(values))(*values)
        self.lib.XChangeProperty(
            self.display, c_ulong(int(window_id)), c_ulong(int(atom)), c_ulong(int(self.atom(b"CARDINAL"))),
            c_int(32), c_int(0), ctypes.cast(array, POINTER(c_ubyte)), c_int(len(values))
        )
        self.lib.XFlush(self.display)
        return True

    def clear(self, window_id: int, atom: int) -> bool:
        if not self.display or not atom or not window_id:
            return False
        self.lib.XDeleteProperty(self.display, c_ulong(int(window_id)), c_ulong(int(atom)))
        self.lib.XFlush(self.display)
        return True


_x11: _X11 | None = None
_blur_atom = 0
_shadow_atom = 0


def _session() -> _X11:
    global _x11, _blur_atom, _shadow_atom
    if _x11 is None:
        _x11 = _X11()
        _blur_atom = _x11.atom(BLUR_PROPERTY.encode())
        _shadow_atom = _x11.atom(_DROP_BLUR_PROPERTY.encode())
    return _x11


def _is_x11() -> bool:
    """当前是否真的跑在 X11/XCB 上。

    offscreen/minimal 平台下 Qt 会给出占位窗口句柄，此时对 libX11 写属性会直接
    触发 X 错误把进程带崩，必须先排除。
    """
    requested = os.environ.get("QT_QPA_PLATFORM", "").strip().lower()
    if requested and not requested.startswith("xcb"):
        return False
    try:
        from PySide6.QtGui import QGuiApplication

        if QGuiApplication.instance() is not None:
            return QGuiApplication.platformName() in ("xcb", "")
    except Exception:  # pragma: no cover - Qt 不可用时按非 X11 处理
        return False
    return True


def kwin_blur_available() -> bool:
    """KWin 模糊是否可用（X11 会话 + KWin 在跑）。"""
    if not _is_x11():
        return False
    session = _session()
    if not session.display or not _blur_atom:
        return False
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "kde" in desktop or "plasma" in desktop:
        return True
    return bool(os.environ.get("KDE_FULL_SESSION"))


def window_id(widget) -> int:
    """取真正被窗口管理器管理的 X11 窗口 id。

    QWidget.winId() 在 show() 之前被调用过时会返回一个随后被销毁的“过气”
    id（setWindowFlags/映射会让 Qt 重建原生窗口），必须优先用 QWindow 的 id。
    """
    handle = widget.windowHandle()
    if handle is not None:
        native = int(handle.winId())
        if native:
            return native
    # 没有 QWindow 时不要退化成 widget.winId()：那会强行提前创建原生窗口，
    # 而 show() 时 Qt 还会重建一次，属性就写到一个随即失效的过气 id 上了。
    return 0


def apply_blur(widget) -> bool:
    """开启 KWin 毛玻璃：区域格式为 [矩形数, x, y, 宽, 高]。

    KWin 6 只解析每矩形的前 4 个值（额外的圆角半径会被忽略），模糊强度由
    Plasma 的“桌面效果 → 模糊”统一控制，因此这里不需要也无法逐窗口调强度。
    """
    if not kwin_blur_available():
        return False
    win_id = window_id(widget)
    if win_id <= 0:
        return False
    return _session().set_cardinals(win_id, _blur_atom, [1, 0, 0, max(1, widget.width()), max(1, widget.height())])


def clear_blur(widget) -> None:
    if not kwin_blur_available():
        return
    _session().clear(window_id(widget), _blur_atom)


def apply_shadow(widget) -> bool:
    """让 KWin 绘制窗口投影（比 Qt 阴影更柔和，且不会被窗口边界裁掉）。"""
    if not kwin_blur_available():
        return False
    session = _session()
    if not _shadow_atom:
        return False
    values = [1, 0, 0, max(1, widget.width()), max(1, widget.height())]
    return session.set_cardinals(window_id(widget), _shadow_atom, values)


def clear_shadow(widget) -> None:
    if not kwin_blur_available():
        return
    _session().clear(window_id(widget), _shadow_atom)


def backend_name() -> str:
    if kwin_blur_available():
        return "KWin 原生模糊"
    return "Qt 半透明（无模糊）"
