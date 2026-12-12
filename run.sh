#!/usr/bin/env bash
# 琉璃便签 GlassMemo 启动脚本（开机自启也走这里）
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_PY="$HERE/.venv/bin/python"

export PATH="$HOME/.local/bin:$PATH"

if [ -x "$VENV_PY" ]; then
    exec "$VENV_PY" "$HERE/main.py" "$@"
elif command -v uv >/dev/null 2>&1; then
    exec uv run --quiet --project "$HERE" python "$HERE/main.py" "$@"
elif command -v python3 >/dev/null 2>&1; then
    exec python3 "$HERE/main.py" "$@"
else
    echo "琉璃便签：未找到 Python，请先运行 ./install.sh" >&2
    exit 1
fi