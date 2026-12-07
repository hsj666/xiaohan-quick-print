# 小韩快捷打印 v2.3（DropPrint）

面向 Windows 打印店、文印店的桌面打印工具。将文件拖入方案卡片后，程序先转换文件、统计纸张和金额并语音播报，用户确认后才提交打印。

## 功能

- 卡片式打印方案：打印机、纸张、彩色/黑白、单双面、页范围、缩放与纸盒设置。
- 整批打印预检：保留转换后的 PDF 快照，显示打印面、计划用纸和金额；取消不提交打印。
- 预检窗口选择 1–999 份，每个文件使用相同份数；自动更新统计与语音，仅对本次打印生效。
- 打印队列、打印记录、按纸张及颜色配置价格。
- 关闭主窗口时选择“后台运行”“退出程序”或“取消”。后台运行保留打印队列，通过 Windows 托盘恢复窗口；待处理任务完成后可退出。
- 设置 → 行为 → 开机自启动：当前 Windows 用户登录后打开程序，可随时取消。
- 本地 PDF 合并、拆分、转图、水印、加密、压缩、旋转，以及外部 PDF 工具入口。

纸张数量是按设置计算的计划用纸；任务已发送不代表打印机已经实际出纸。Office 文档转换依赖本机 Office/WPS。

## 从源码运行

推荐 Windows 10/11 64 位、Python 3.12。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

从 [SumatraPDF 官网](https://www.sumatrapdfreader.org/download-free-pdf-viewer) 下载 64 位便携版，将可执行文件命名为 `SumatraPDF.exe`，放入 `engine/`。也可在程序设置中指定已有的打印引擎。源码包不包含第三方引擎二进制文件。

## 构建 Windows 程序

先准备打印引擎，然后执行：

```powershell
python -m PyInstaller --noconfirm DropPrint.spec
```

单文件产物：`dist/小韩快捷打印.exe`。

目录版：

```powershell
python -m PyInstaller --noconfirm DropPrintDir.spec
```

目录版产物：`dist/小韩快捷打印-便携版/`，需完整保留整个目录。

开启自启动前，请将程序放到固定位置。若之后移动程序，需在新位置重新关闭并开启自启动。

## 验证

逻辑回归（不提交真实打印任务，不修改真实自启动注册项）：

```powershell
python -m unittest test_startup test_preflight test_printer_enhanced test_price_matrix
```

Windows 图形桌面验证：

```powershell
python test_ui_smoke.py
python test_preflight_layout.py
python test_desktop_lifecycle.py
```

界面测试会打开测试窗口；托盘测试会临时创建并清理真实托盘图标。部分界面测试的截图输出路径目前为 `D:\code`，在其他电脑运行时请先调整测试脚本中的截图保存路径。

## 上传 GitHub

1. 解压源码 ZIP，将内部文件和目录上传到仓库根目录，而非只上传 ZIP。
2. 保留 `.github/` 和 `.gitignore`，不要上传虚拟环境、构建缓存、配置及打印记录。
3. GitHub Actions → `build-windows` → `Run workflow` 可手动构建；推送 `v*` 标签也会触发。
4. 构建完成后在该次运行的 Artifacts 下载 `XiaohanQuickPrint-windows`。自动构建尝试获取 SumatraPDF；如未获取，可在程序设置中自行指定引擎。

## 主要源码

| 文件 | 用途 |
|---|---|
| `app.py` | 主窗口、打印流程、记录 |
| `preflight.py` | 转换快照、份数选择、统计与打印确认 |
| `printer.py` / `pricing.py` | 打印参数、页数统计、计价 |
| `desktop_lifecycle.py` / `windows_tray.py` | 关闭选择、后台运行和托盘 |
| `startup.py` | 当前用户 Windows 登录自启动 |
| `ui_settings.py` | 设置界面 |
| `ui_tiles.py` / `ui_preset.py` / `ui_batch.py` | 方案卡片、方案编辑和批量打印 |
| `notifications.py` | Windows 离线语音播报 |
| `store.py` | 配置及打印记录 |
| `pdftools.py` / `ui_pdftools.py` | PDF 工具 |

配置与记录位于 `%APPDATA%\DropPrint`，可在设置中打开数据目录。

## 第三方组件

- SumatraPDF：静默打印引擎，AGPLv3，需单独获取。
- PyMuPDF：PDF 处理，AGPLv3 或商业许可。
- pypdf：BSD-3-Clause。
- tkinterdnd2：MIT。
- pystray：LGPLv3。
- Pillow：HPND。
- `web/xcpdf.html`：原项目提供的 PDF 工具页面，保留其中第三方声明；内含 pdf.js（Apache-2.0）。

第三方组件各自遵循其许可证。本次源码打包未为原项目新增或变更开源许可证。
