# 琉璃便签 GlassMemo

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#系统要求)
[![Platform](https://img.shields.io/badge/Platform-Linux-FCC624?logo=linux&logoColor=black)](#系统要求)

半透明毛玻璃风格的桌面便签，支持多便签、颜色与透明度自定义、时间提醒与重复日程、托盘常驻和开机自启动。

基于 PySide6（Qt 6），全部代码与数据都在项目目录内，不依赖云端服务。

## 下载

| 平台 | 文件 | 说明 |
| --- | --- | --- |
| Linux x86_64 | [GlassMemo-1.0.0-x86_64.AppImage](https://github.com/MoxieYe/GlassMemo/releases/latest) | 免安装，单个文件直接运行 |

从 [Releases](https://github.com/MoxieYe/GlassMemo/releases) 页面下载后：

```bash
chmod +x GlassMemo-1.0.0-x86_64.AppImage
./GlassMemo-1.0.0-x86_64.AppImage
```

没有 FUSE 的环境用 `TMPDIR=/tmp APPIMAGE_EXTRACT_AND_RUN=1 ./GlassMemo-1.0.0-x86_64.AppImage` 运行。
也可以按下面的「快速开始」用源码运行。

## 功能一览

- 多便签：自由拖动、缩放、折叠，单便签颜色与透明度独立可调。
- 毛玻璃：KDE KWin 原生模糊，非 KDE / Wayland 自动回退到 Qt 阴影与模糊。
- 提醒与日程：一次性、每天、工作日、每周、每月、每年重复，支持提前量与稍后提醒。
- 托盘常驻：托盘菜单、单实例唤醒、开机自启动、启动时恢复便签。
- 便签搜索：`Ctrl+F` 或面板搜索框，匹配标题与正文。
- 中英双语界面，数据本地原子写入并自动保留备份。

## 系统要求

- Linux 桌面（X11 优先；已在 Debian 13 + KDE Plasma 6.3.6 验证，Wayland 未完整测试）。
- Python 3.10 及以上。
- macOS / Windows 未测试，不保证可用。

## 快速开始

```bash
git clone <你的仓库地址> GlassMemo
cd GlassMemo

./install.sh --autostart   # 建虚拟环境、装依赖、写桌面图标与自启动项
./run.sh                   # 启动
```

`install.sh` 优先使用 `uv`（`UV_LINK_MODE=copy`，适合网络盘、共享盘等挂载目录），没有 `uv` 时回退到 `python3 -m venv`。只想先看看界面的话，可以跳过 `--autostart`。

卸载：

```bash
./uninstall.sh            # 只移除自启、桌面入口与图标
./uninstall.sh --purge    # 连 .venv 与 data 一起删（会二次确认）
```

## 使用

| 操作 | 方式 |
| --- | --- |
| 新建便签 | 面板「新建便签」/ 托盘菜单 / `Ctrl+N` |
| 移动便签 | 拖动便签顶部空白处 |
| 缩放便签 | 拖动右下角手柄 |
| 折叠便签 | 双击顶部空白处，标题栏右侧 `—` |
| 单便签颜色 / 透明度 | 便签右上角色块 / 滑块图标 |
| 编辑提醒 | 便签右上角闹钟图标，或面板日程区的「提醒」 |
| 搜索便签 | 主控面板左侧搜索框，或 `Ctrl+F`（匹配标题与正文） |
| 提醒操作 | 提醒触发后，面板顶部操作条可「稍后 10 分钟」/「完成」 |
| 主控面板 | 托盘图标左键，或面板双击标题栏可收起全部便签 |
| 退出程序 | 托盘菜单「退出琉璃便签」 |

便签内容在停笔后自动保存；点击便签外、切换到其它应用或关闭便签时也会立即落盘。关闭主程序后重新打开会恢复上次的窗口位置与可见状态。

## 提醒与日程

- 支持一次性、每天、工作日、每周、每月、每年重复。
- 新建日程点击日期框会弹出浅色毛玻璃悬浮月历，可按月 / 按年翻页，选完自动收起；也可用「今天 / 明天 / 后天 / 下周」快捷选择。重复方式不需要日期时会自动收起日期区。
- 保存前会预览实际提醒时间（含提前量）；所选时间已过会明确提示，「今天」快捷项还会自动顺延，避免误建立即提醒。
- 重复日程的起点若已过去，会自动推进到下一次，不会立刻补弹旧提醒。
- 可设置提前提醒分钟数，触发时间按「发生时间 − 提前量」计算，重复日程触发后自动推进到下一次。
- 免打扰时段内的提醒只静默记录，不弹通知。
- 延迟超过 12 小时才启动程序时，不再补弹过期通知。

## 设置

主控面板左下角「设置」，四个分区：

- **外观**：透明度、圆角、阴影、模糊强度、便签默认颜色、时钟 24 小时制。
- **提醒**：总开关、系统通知、免打扰时段、测试通知。
- **启动与托盘**：开机自启动、启动时恢复便签、最小化到托盘启动、启动后面板是否显示、界面语言。
- **数据**：打开数据目录、导入 / 导出备份、清空便签、恢复默认设置。

## 界面语言

界面默认跟随系统语言，中文 / 英文文案内置在 `glassmemo/i18n.py`，不依赖系统语言包。
可在「设置 → 启动与托盘 → 界面语言」切换「跟随系统 / 中文 / English」，**重启后生效**。

临时强制某一种语言（排查界面溢出、截图时很有用）：

```bash
GLASSMEMO_LANG=en ./run.sh   # 英文界面
GLASSMEMO_LANG=zh ./run.sh   # 中文界面
```

环境变量优先级高于设置项，只影响本次运行，不会写回配置。

磨砂效果优先走 KDE KWin 原生模糊（X11 属性 `_KDE_NET_WM_BLUR_BEHIND_REGION` 与
`_KDE_NET_WM_DROP_SHADOW_REGION`），由合成器在合成阶段处理，因此便签后面的**其它窗口**
也会一起被磨砂；模糊强度统一由 Plasma「桌面效果 → 模糊」控制。
非 KDE 桌面（或 Wayland）下自动回退到 Qt 的 `QGraphicsBlurEffect` + `QGraphicsDropShadowEffect`。

## 数据

```
data/config.json   设置
data/notes.json    便签与日程
```

可用环境变量 `GLASSMEMO_DATA_DIR` 改到别的目录；AppImage 打包版默认使用
`~/.local/share/glassmemo`（因为 AppImage 挂载目录只读）。写入采用「临时文件 + 原子替换」，
并自动保留最近几份备份：

| 文件 | 说明 |
| --- | --- |
| `notes.json.bak.1` ~ `.bak.3` | 最近三次成功保存的便签数据（`.bak.1` 最新） |
| `config.json.bak.1` | 上一版设置 |
| `*.bak.<时间>.corrupt` | 读取失败时自动留存的损坏原件 |
| `app.log` | 运行日志，按 1 MB 轮转保留 3 份 |
| `crash-*.log` | 未捕获异常的完整栈，保留最近 10 份 |
| `fault.log` | 原生崩溃（段错误 / Qt 内部 abort）的栈，由 faulthandler 记录 |

`notes.json` / `config.json` 解析失败时会先备份损坏文件，再自动尝试从
`.bak.1` → `.bak.2` → `.bak.3` 恢复并写回，因此偶发的文件损坏不会让便签“凭空消失”。
收到 SIGTERM（关机会话、`kill`）时也会先落盘再退出。

### 故障排查

```bash
tail -n 50 data/app.log        # 最近发生了什么
ls data/crash-*.log            # 有没有崩溃报告
.venv/bin/python -m unittest discover -s tests -v   # 运行稳定性自检
```


## 命令行

```bash
./run.sh              # 正常启动（已有实例时唤醒现有窗口）
./run.sh --hidden     # 静默启动，不显示主控面板
./run.sh --version    # 输出版本号
```

单实例通过本地 socket 实现，重复启动只会唤起原窗口。

## 打包 AppImage

```bash
bash packaging/build_appimage.sh
```

产物为 `dist/GlassMemo-1.0.0-x86_64.AppImage`，单个文件即可分发。`dist/` 已在
`.gitignore` 中忽略，发布时请把 AppImage 上传到 GitHub Releases，而不是提交进仓库：

```bash
./dist/GlassMemo-1.0.0-x86_64.AppImage          # 双击或命令行启动
./dist/GlassMemo-1.0.0-x86_64.AppImage --hidden # 静默启动到托盘
```

- AppImage 内是只读挂载，数据自动改存到 `~/.local/share/glassmemo/`
  （仍可用 `GLASSMEMO_DATA_DIR` 覆盖）。
- 打包脚本把中间产物放在 `/tmp/glassmemo-build`，因为 NTFS / 共享目录不支持
  符号链接；最终只把单个 AppImage 复制回项目 `dist/`。
- `appimagetool` 与 AppImage runtime 会缓存在 `/tmp/glassmemo-build/tools`；网络
  受限时脚本会从 `appimagetool` 自身提取 runtime，仍可离线出包。
- 需要 `.venv` 中有 `pyinstaller`（`install.sh` 不装）：

  ```bash
  .venv/bin/python -m pip install pyinstaller
  ```

  没有 FUSE 的环境可用 `TMPDIR=/tmp APPIMAGE_EXTRACT_AND_RUN=1 ./dist/GlassMemo-1.0.0-x86_64.AppImage` 运行；
  显式指定本地 `/tmp`，避免在 NTFS 共享目录里解包时无法创建符号链接。

## 目录结构

```
main.py              入口
glassmemo/
  app.py             QApplication、单实例、CLI
  controller.py      窗口与托盘协调
  note_window.py     便签窗口
  panel.py           主控面板（便签搜索 + 日程 + 提醒操作条）
  settings_dialog.py 总设置
  reminder.py        提醒引擎（支持稍后提醒）
  reminder_time.py   重复日程推算、免打扰、时间格式化
  i18n.py            中英文案、日期格式与静态控件翻译
  reminder_dialog.py 日程编辑对话框
  tray.py            托盘图标与菜单
  platform.py        KWin 原生模糊 / 投影（X11 属性）
  storage.py         便签 / 日程数据与持久化
  config.py          设置读写与自启动管理
  logging_setup.py   统一日志（data/app.log）
  crashlog.py        未捕获异常与原生崩溃记录
  theme.py           全局 QSS 与内嵌 SVG 图标
  widgets.py         复用组件（含 LayerStack 背景层 / 内容层管理）
assets/              桌面图标与 .desktop 模板
packaging/           PyInstaller 配置与 AppImage 构建脚本
tests/               标准库 unittest 稳定性自检
install.sh / uninstall.sh / run.sh
```

## 环境

已在 Debian 13 + KDE Plasma 6.3.6（X11）下验证，Python 3.13 + PySide6 6.12
（源码运行与 AppImage 打包版均可用）。

## 许可

MIT License，见 [LICENSE](LICENSE)。