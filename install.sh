#!/usr/bin/env bash
# 琉璃便签 GlassMemo 安装脚本
#   ./install.sh              仅安装依赖与桌面入口
#   ./install.sh --autostart  额外开启开机自启
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$HERE/.venv"
ICONS_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
APPS_DIR="$HOME/.local/share/applications"
AUTOSTART_DIR="$HOME/.config/autostart"

export PATH="$HOME/.local/bin:$PATH"
WITH_AUTOSTART=0
for arg in "$@"; do
    [ "$arg" = "--autostart" ] && WITH_AUTOSTART=1
done

echo "==> 检查 Python"
if command -v python3 >/dev/null 2>&1; then
    PYV="$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
    if [ "$(printf '%s\n3.10\n' "$PYV" | sort -V | head -n1)" != "3.10" ]; then
        echo "需要 Python 3.10 及以上（当前 $PYV）" >&2
        exit 1
    fi
else
    echo "未找到 python3" >&2
    exit 1
fi

echo "==> 创建虚拟环境 .venv"
if command -v uv >/dev/null 2>&1; then
    if [ -d "$VENV_DIR" ]; then
        echo "    已存在，保留并补装依赖"
        UV_LINK_MODE=copy uv pip install --python "$VENV_DIR/bin/python" -r "$HERE/requirements.txt"
    else
        UV_LINK_MODE=copy uv venv --python 3.11 "$VENV_DIR"
        UV_LINK_MODE=copy uv pip install --python "$VENV_DIR/bin/python" -r "$HERE/requirements.txt"
    fi
else
    [ -d "$VENV_DIR" ] || python3 -m venv "$VENV_DIR"
    "$VENV_DIR/bin/python" -m pip install --upgrade pip
    "$VENV_DIR/bin/python" -m pip install -r "$HERE/requirements.txt"
fi

chmod +x "$HERE/run.sh"

echo "==> 安装桌面入口与图标"
mkdir -p "$ICONS_DIR" "$APPS_DIR" "$AUTOSTART_DIR"
cp "$HERE/assets/glassmemo.svg" "$ICONS_DIR/glassmemo.svg"
sed -e "s|@EXEC@|\"$HERE/run.sh\"|g" -e "s|@ICON@|glassmemo|g" \
    "$HERE/assets/glassmemo.desktop.in" > "$APPS_DIR/glassmemo.desktop"
chmod +x "$APPS_DIR/glassmemo.desktop" 2>/dev/null || true

if [ "$WITH_AUTOSTART" = "1" ]; then
    echo "==> 开启开机自启"
    sed -e "s|@EXEC@|\"$HERE/run.sh\" --hidden|g" -e "s|@ICON@|glassmemo|g" \
        "$HERE/assets/glassmemo.desktop.in" > "$AUTOSTART_DIR/glassmemo.desktop"
    chmod 644 "$AUTOSTART_DIR/glassmemo.desktop"
fi

echo
echo "安装完成："
echo "  启动      $HERE/run.sh"
echo "  便签数据  $HERE/data（config.json / notes.json）"
echo "  开机自启  在应用内「设置 → 启动」里开关，或运行 $HERE/run.sh --install-autostart"