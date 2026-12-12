#!/usr/bin/env bash
# 构建可双击运行的 AppImage。
#
#   bash packaging/build_appimage.sh
#
# 产物：dist/GlassMemo-<版本>-x86_64.AppImage
# 依赖：.venv 内已安装 PySide6 与 pyinstaller；网络可用时自动下载 appimagetool。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PY="$ROOT/.venv/bin/python"
[[ -x "$PY" ]] || { echo "找不到 $PY，请先运行 bash install.sh" >&2; exit 1; }

VERSION="$("$PY" -c 'from glassmemo.constants import APP_VERSION; print(APP_VERSION)')"
ARCH="$(uname -m)"
# PyInstaller 的 onedir 产物依赖符号链接，而 NTFS / 部分共享目录不支持 symlink，
# 所以中间产物统一放到本地临时盘，最后只把单个 AppImage 文件复制回项目。
BUILD="${GLASSMEMO_BUILD_DIR:-${TMPDIR:-/tmp}/glassmemo-build}"
DIST="$BUILD/dist"
APPDIR="$BUILD/AppDir"
TOOLS="$BUILD/tools"

echo "==> 清理旧产物"
rm -rf "$BUILD/glassmemo" "$APPDIR" "$DIST" "$ROOT/dist"
mkdir -p "$BUILD" "$DIST" "$TOOLS" "$ROOT/dist"

echo "==> 生成图标"
"$PY" - "$ROOT/assets/glassmemo.svg" "$BUILD/icons" <<'PY'
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

svg_path, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
out_dir.mkdir(parents=True, exist_ok=True)
data = QByteArray(svg_path.read_bytes())
renderer = QSvgRenderer(data)
app = QGuiApplication([])  # QImage 绘制需要 GUI 应用实例
for size in (16, 24, 32, 48, 64, 128, 256, 512):
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    image.save(str(out_dir / f"glassmemo-{size}.png"), "PNG")
print("icons ok")
PY

echo "==> PyInstaller 打包（onedir）"
"$PY" -m PyInstaller --noconfirm --clean \
    --distpath "$DIST" --workpath "$BUILD/pyinstaller" \
    "$ROOT/packaging/glassmemo.spec"

BUNDLE="$DIST/glassmemo"
[[ -x "$BUNDLE/glassmemo" ]] || { echo "打包失败：缺少 $BUNDLE/glassmemo" >&2; exit 1; }

echo "==> 组装 AppDir"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/icons/hicolor" \
         "$APPDIR/usr/share/applications"
cp -a "$BUNDLE/." "$APPDIR/usr/bin/"
for size in 16 24 32 48 64 128 256 512; do
    dir="$APPDIR/usr/share/icons/hicolor/${size}x${size}/apps"
    mkdir -p "$dir"
    cp "$BUILD/icons/glassmemo-${size}.png" "$dir/glassmemo.png"
done
cp "$BUILD/icons/glassmemo-512.png" "$APPDIR/glassmemo.png"
cp "$BUILD/icons/glassmemo-512.png" "$APPDIR/.DirIcon"

cat > "$APPDIR/glassmemo.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Version=1.0
Name=琉璃便签 GlassMemo
GenericName=桌面便签
Comment=半透明桌面便签 · 时间提醒 · 日程管理
Exec=glassmemo
Icon=glassmemo
Terminal=false
Categories=Utility;
Keywords=note;sticky;reminder;便签;提醒;
StartupNotify=false
X-AppImage-Version=$VERSION
DESKTOP
cp "$APPDIR/glassmemo.desktop" "$APPDIR/usr/share/applications/glassmemo.desktop"

cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/bash
# AppImage 入口：把 AppImage 自身的路径告诉程序，便于开机自启写正确的 Exec
HERE="$(dirname "$(readlink -f "${0}")")"
export APPDIR="$HERE"
export PATH="$HERE/usr/bin:${PATH}"
export LD_LIBRARY_PATH="$HERE/usr/bin:${LD_LIBRARY_PATH:-}"
# Qt 插件都在 usr/bin/PySide6/Qt/plugins 下，显式指路避免找不到 xcb 平台插件
export QT_PLUGIN_PATH="$HERE/usr/bin/PySide6/Qt/plugins"
export QT_QPA_PLATFORM_PLUGIN_PATH="$HERE/usr/bin/PySide6/Qt/plugins/platforms"
exec "$HERE/usr/bin/glassmemo" "$@"
APPRUN
chmod +x "$APPDIR/AppRun" "$APPDIR/usr/bin/glassmemo"

echo "==> 获取 appimagetool"
TOOL="$TOOLS/appimagetool-$ARCH.AppImage"
if [[ ! -s "$TOOL" ]]; then
    asset=""
    if [[ "$ARCH" == "x86_64" ]]; then
        asset_id="715388534"
    elif [[ "$ARCH" == "aarch64" ]]; then
        asset_id="715388203"
    fi
    # github.com 在部分网络环境不可达，依次尝试镜像、直连和 API 资源地址
    primary="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"
    sources=(
        "https://ghfast.top/$primary"
        "https://gh-proxy.com/$primary"
        "$primary"
    )
    if [[ -n "$asset_id" ]]; then
        sources+=("https://api.github.com/repos/AppImage/appimagetool/releases/assets/$asset_id")
    fi
    rm -f "$TOOL"
    for src in "${sources[@]}"; do
        echo "    尝试 $src"
        if [[ "$src" == https://api.github.com/* ]]; then
            curl -fL --retry 3 --connect-timeout 15 --max-time 900 \
                --speed-limit 512 --speed-time 30 \
                -H "Accept: application/octet-stream" -o "$TOOL" "$src" && break
        else
            curl -fL --retry 3 --connect-timeout 15 --max-time 900 \
                --speed-limit 512 --speed-time 30 -o "$TOOL" "$src" && break
        fi
        rm -f "$TOOL"
    done
    if [[ ! -s "$TOOL" ]]; then
        echo "下载 appimagetool 失败。可手动放到 $TOOL 后重试。" >&2
        exit 1
    fi
fi
chmod +x "$TOOL"

# appimagetool 需要 type2 runtime 才能出包；它默认从 GitHub 下载，离线/网络受限时
# 会失败。这里直接从 appimagetool 自身（本身就是一个 AppImage）里截取 runtime：
# runtime 是 ELF 本体，紧随其后的是它自己的 squashfs。
RUNTIME="$TOOLS/runtime-$ARCH"
if [[ ! -s "$RUNTIME" ]]; then
    echo "==> 从 appimagetool 提取 AppImage runtime"
    "$PY" - "$TOOL" "$RUNTIME" <<'PY'
import struct
import sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
data = src.read_bytes()
if data[:4] != b"\x7fELF" or data[4] != 2:
    raise SystemExit("appimagetool 不是 64 位 ELF")
shoff = struct.unpack_from("<Q", data, 0x28)[0]
shentsize = struct.unpack_from("<H", data, 0x3A)[0]
shnum = struct.unpack_from("<H", data, 0x3C)[0]
offset = shoff + shentsize * shnum
if data[offset : offset + 4] != b"hsqs":
    # 节头表不可用时退化为扫描：跳过前 200 KB 的假阳性
    offset = data.find(b"hsqs", 200_000)
if offset <= 0:
    raise SystemExit("找不到 squashfs 起点，无法提取 runtime")
dst.write_bytes(data[:offset])
print(f"runtime 已提取：{offset} 字节")
PY
fi
if [[ ! -s "$RUNTIME" ]]; then
    echo "找不到 runtime，可手动放到 $RUNTIME 后重试。" >&2
    exit 1
fi

echo "==> 生成 AppImage"
OUT="$DIST/GlassMemo-$VERSION-$ARCH.AppImage"
# 没有 FUSE 的环境（容器/部分发行版）用解包模式运行 appimagetool
ARCH="$ARCH" "$TOOL" --appimage-extract-and-run --runtime-file "$RUNTIME" "$APPDIR" "$OUT"
chmod +x "$OUT"

FINAL="$ROOT/dist/GlassMemo-$VERSION-$ARCH.AppImage"
cp "$OUT" "$FINAL"
chmod +x "$FINAL"

echo
echo "完成：$FINAL"
echo "试运行：$FINAL --hidden"
