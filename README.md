# 小韩快捷打印 v2.8.1（DropPrint）

面向 Windows 打印店、文印店的桌面打印工具。将文件拖入方案卡片后，程序会转换文件并统计用纸张数和金额。在预检窗口核对打印机、份数和金额，点击“确认并打印”后提交任务。

## v2.8.1 证件照默认张数

证件照排版中，一寸照片默认 9 张，二寸照片默认 4 张。切换到其他规格时使用自动铺满，张数仍可手动调整。预览、JPG、PDF 和打印均按同一张数生成。

## v2.6.0 证件照换底

打开「证件照排版」，导入或拖入正向单人照片。在左侧「证件照换底」中选择白底、蓝底、红底或自定义颜色。选「原底」可恢复原图，原始文件会保留。首次换底在本机加载内置模型，后续切换颜色复用人像轮廓。透明 PNG 直接使用原有透明区域。

在「裁切预览」中检查脸部、发丝和衣领，调整照片尺寸、缩放和位置。「保存单张 JPG」按所选尺寸导出 300 DPI 电子照。「整版 JPG」「整版 PDF」和「统计并确认打印」均使用当前底色。若自动识别失败，程序会恢复原底并显示提示，可调整人像方向后重新选择底色。

## v2.7.0 照片相纸拼版

批量照片打印增加 3 寸（50.8 × 76.2 mm），并提供 6 寸（101.6 × 152.4 mm）和 7 寸（127 × 177.8 mm）相纸拼版。照片按实际尺寸平铺到纸张上，预览、分页、PDF 输出和打印统计都使用同一排版。

## v2.8.0 横竖版与照片间距

批量照片打印增加「版式方向」切换，可选择竖版或横版页面。A4、A3 及相纸拼版的页面宽高会随方向切换，预览、分页、PDF 和打印预检使用相同方向。

「照片间距（mm）」可设置 0–50 mm，允许 0.5 mm 步进。拼版会按间距重新计算每页容量和页数；导出 PDF 和打印使用相同布局。打印预检会显示纸张方向、毫米尺寸和间距。

## v2.5.1 更新

### 批量照片打印

点击“批量照片打印”，多选或拖入一张或多张照片。选择 3 寸（50.8×76.2 mm）、4 寸（76.2×101.6 mm）、5 寸（88.9×127 mm）、6 寸（101.6×152.4 mm）或 7 寸（127×177.8 mm）。同一批使用相同尺寸及每张份数。横竖照片自动转向，完整留白会保留原画面，居中裁满会裁去超出边缘的内容。

A4、A3 自动拼版、分页并添加裁切线。排版纸张还可选择 5、6、7 寸相纸拼版或同尺寸相纸。较小尺寸照片按纸张容量自动铺排。切换到固定相纸时，过大的照片自动改为相纸尺寸，需在打印机驱动中选择相符的相纸。逐页预览后导出 PDF，或点击“统计并确认打印”选择打印机。预检中的份数会重复整份排版，默认 1 份。

### 声音播放

在主窗口勾选“声音播放”，或在“设置 → 行为”中勾选后保存。程序会播报预计用纸张数、金额和打印异常。关闭开关会停止当前播报并清除排队的语音。预检完成后即可确认打印，即使语音仍在播放或播报失败。程序会记住开关状态，沿用旧配置中的 `pricing.speak`，首次使用默认开启。

### 证件照排版

1. 点击“证件照排版 → 导入照片”，也可把照片拖到“整版预览”区域。
2. 选择一寸（25 × 35 mm）、二寸（35 × 49 mm）等规格，或选择“自定义”并输入宽高。切到“裁切预览”，用放大、水平位置和垂直位置滑块调整人像，必要时顺时针旋转 90°。
3. 选择 6 寸、5 寸、A4、A5 或自定义纸张，设置页边距和照片间距。一寸默认排 9 张，二寸默认排 4 张，其他规格可填 0 铺满纸张。照片张数仍可手动调整。可以开启自动旋转排版以容纳更多照片，也可开关裁切标记。
4. 查看整版效果后，导出 300 DPI 的 JPG 或按指定毫米尺寸生成的 PDF。直接打印时，选择打印机和整版打印份数，点击“统计并确认打印”，再到预检窗口确认。

证件照默认使用彩色、单面、实际大小（100%）。使用相纸时，请在打印机驱动中选择与排版一致的纸张尺寸并装入对应相纸。费用按整张纸计算。例如，一版默认排 9 张一寸照片，打印 2 份，共得到 18 张照片，按 2 张纸计费。

### 选择打印机

主界面已移除打印机下拉框和刷新按钮。可在方案设置、证件照窗口或打印预检中选择设备。预检选择仅用于本批任务。


## v2.3.2 更新

- 顶部“收起操作区”可隐藏标题、工具按钮及尺寸控制，只留下展开入口；重启保留折叠状态。
- 新增独立“方格字号”滑块（8–48），调整标题和下方说明文字，自动保存。长名称会按可用空间缩小或省略。
- 收起后方格区域自动扩大，滚动和拖入打印功能保持可用。

## v2.3.1 修复

- 文档转换兼容 Microsoft Office 与 WPS，转换失败显示可读的中文提示。
- 主界面新增“方格大小”滑块、加减按钮及“自适应”，调整即时生效并保存。
- 拖动窗口边框或右下角可调整窗口大小，支持最大化；最小窗口为 420×360。
- 小窗口自动减少方格列数，方格较多时可滚动；设置中仍可单独指定宽度、高度、列数及间距。

文档转换仍需要电脑安装可用的 Office/WPS 自动化组件。若提示组件未注册，请修复 Office/WPS 安装，或先在办公软件中导出 PDF 后拖入打印。

## 功能

- 卡片式打印方案：打印机、纸张、彩色/黑白、单双面、页范围、缩放与纸盒设置。
- 整批打印预检：保留转换后的 PDF 快照，显示打印面、计划用纸和金额；取消不提交打印。
- 预检窗口可为整批文件统一选择 1–999 份。修改份数会更新统计，开启声音时还会播报新金额。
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
python -m unittest test_startup test_preflight test_printer_enhanced test_price_matrix test_office_conversion test_sound test_idphoto test_photos
```

Windows 图形桌面验证：

```powershell
python -m unittest test_printer_picker test_idphoto_ui test_resize_ui test_photos_ui
python test_ui_smoke.py
python test_preflight_layout.py
python test_desktop_lifecycle.py
```

界面测试会打开测试窗口。`test_ui_smoke.py` 使用模拟打印机、打印队列和语音，截图保存在临时目录，测试结束后自动清理。`test_desktop_lifecycle.py` 会临时创建并清理真实托盘图标。

## 上传 GitHub

1. 解压源码 ZIP，将内部文件和目录上传到仓库根目录，而非只上传 ZIP。
2. 保留 `.github/` 和 `.gitignore`，不要上传虚拟环境、构建缓存、配置及打印记录。
3. GitHub Actions → `build-windows` → `Run workflow` 可手动构建；推送 `v*` 标签也会触发。
4. 构建完成后在该次运行的 Artifacts 下载 `XiaohanQuickPrint-windows`。自动构建尝试获取 SumatraPDF；如未获取，可在程序设置中自行指定引擎。

## 主要源码

| 文件 | 用途 |
|---|---|
| `app.py` | 主窗口、打印流程、记录 |
| `preflight.py` | 转换快照、份数与临时打印机选择、统计与打印确认 |
| `ui_printers.py` | 打印机列表、刷新、设备选择与校验 |
| `idphoto.py` / `ui_idphoto.py` | 证件照换底、裁切、毫米排版、单张和整版导出、打印入口 |
| `photo_background.py` | 本机人像抠图、纯色背景边缘处理和换底 |
| `printer.py` / `pricing.py` | 打印参数、页数统计、计价 |
| `desktop_lifecycle.py` / `windows_tray.py` | 关闭选择、后台运行和托盘 |
| `startup.py` | 当前用户 Windows 登录自启动 |
| `ui_settings.py` | 设置界面 |
| `ui_tiles.py` / `ui_preset.py` / `ui_batch.py` | 方案卡片、方案编辑和批量打印 |
| `notifications.py` | Windows 离线语音播报、静音与队列控制 |
| `store.py` | 配置及打印记录 |
| `pdftools.py` / `ui_pdftools.py` | PDF 工具 |

配置与记录位于 `%APPDATA%\DropPrint`，可在设置中打开数据目录。

## 第三方组件

- [MODNet](https://github.com/ZHKKKe/MODNet) 人像抠图模型使用 Apache-2.0 许可。源码包已含 [ONNX 格式的官方权重](https://github.com/Zeyi-Lin/HivisionIDPhotos/releases/download/pretrained-model/modnet_photographic_portrait_matting.onnx) 和 assets/MODNet-LICENSE.txt。请保留 assets 中的模型文件和许可说明。
- ONNX Runtime（MIT）与 NumPy（BSD-3-Clause）用于本地推理。许可及第三方声明见 assets 目录。
- SumatraPDF：静默打印引擎，AGPLv3，需单独获取。
- PyMuPDF：PDF 处理，AGPLv3 或商业许可。
- pypdf：BSD-3-Clause。
- tkinterdnd2：MIT。
- pystray：LGPLv3。
- Pillow：HPND。
- `web/xcpdf.html`：原项目提供的 PDF 工具页面，保留其中第三方声明；内含 pdf.js（Apache-2.0）。

第三方组件各自遵循其许可证。本次源码打包未为原项目新增或变更开源许可证。
