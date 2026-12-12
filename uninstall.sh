#!/usr/bin/env bash
# 琉璃便签 GlassMemo 卸载脚本
#   ./uninstall.sh            移除自启/桌面入口，保留数据
#   ./uninstall.sh --purge    连同 .venv 与 data 一起删除
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PURGE=0
for arg in "$@"; do
    [ "$arg" = "--purge" ] && PURGE=1
done

rm -f "$HOME/.config/autostart/glassmemo.desktop"
rm -f "$HOME/.local/share/applications/glassmemo.desktop"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/glassmemo.svg"
echo "已移除：开机自启、桌面入口、图标"

if [ "$PURGE" = "1" ]; then
    read -r -p "将同时删除 $HERE/.venv 与 $HERE/data，确定吗？[y/N] " reply
    case "$reply" in
        [yY]*)
            rm -rf "$HERE/.venv" "$HERE/data"
            echo "已删除虚拟环境与数据"
            ;;
        *)
            echo "已保留虚拟环境与数据"
            ;;
    esac
else
    echo "已保留虚拟环境与数据（加 --purge 可一并删除）"
fi