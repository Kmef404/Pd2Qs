# Pd²Q摄 Pd2QShot

Windows 上的本地截图 / 录屏 / 拼图工具，功能对照 PC 版 QQ 截图，纯 Python + PySide6 写成，不联网也能用。

> 部署速览：克隆仓库后 `pip install -r requirements.txt`，再 `python main.py` 就能跑；要单文件 exe 就 `build.ps1`。完整步骤见下方「部署」。

## 功能

- 截图：矩形框选、窗口与控件自动识别、屏幕缩放与多屏、放大镜取色；框选松开即锁定选区，只能编辑
- 标注：矩形、椭圆、箭头、直线、柳叶笔、画笔、记号笔、文字、序号（可加纯文字备注、文字色与圆圈色各可选）、马赛克、自动打码、高亮、填充、取色
- 编辑：撤销 / 重做、颜色与线宽、水印平铺
- 输出：保存到本地、复制到剪贴板、贴到屏幕（贴图置顶、旋转、缩放、透明、鼠标穿透）
- 长截图：框选后自己滚动页面，程序自动拼接，滚到底点完成
- 录屏：全屏或框选区域，h264 原画质，无损 / 高 / 标准三档，可暂停继续
- 识别文字：本地 OCR，结果铺成可任意拖选的文字层，选中后浮出复制 / 翻译
- 改字：拖框即识别，擦掉原字并按原字号、颜色、字体重绘新字，可换字体、字号、字重、字距、对齐、颜色与位置，实时预览，支持撤销
- 屏幕翻译：框选自动识别语言，选目标语言后原地擦掉原字写上译文，版式与原图一致，走本地离线模型，二十种语言
- 贴图：内置图片库挑图面板，按时间从左上到右下排列，也可换目录；贴上屏后滚轮以鼠标为中心缩放
- 拼图：多张图片自由移动、四角等比缩放、边缘单向拉伸、图上箭头旋转、框选式裁剪、撤销重做（到头变灰）、置顶置底、滚轮缩放画布视图，导出成品图
- 主界面：功能入口、最近文件、说明书页、全部设置（路径、全部快捷键自定义、开机自启、画质、关闭到托盘或直接退出），底部带联系作者抖音号与一键复制

## 部署

### 1. 环境

- Windows 10 / 11
- Python 3.10 以上（3.11 最稳），安装时勾选 `Add python.exe to PATH`
- Git（也可以直接在网页下载 ZIP 解压）

### 2. 拉代码

```bash
git clone https://github.com/Kmef404/Pd2Qs.git
cd Pd2Qs
```

### 3. 装依赖

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

`Pillow` 只有生成 exe 图标时才需要，缺了就 `pip install pillow`。

想完全复现已经验证过的那套环境（PySide6 6.12.1、numpy 2.6.0、ctranslate2 4.9.5、onnxruntime 1.32.0 等），就改用 `requirements-lock.txt`：`pip install -r requirements-lock.txt`，里面是逐条锁定的精确版本。

### 4. 补两个不进仓库的东西

仓库里没有下面两样，缺了程序照样能开，只是对应功能不能用：

- 录屏要 `ffmpeg.exe`：Windows 版下载 <https://www.gyan.dev/ffmpeg/builds/>（选 `ffmpeg-release-essentials.zip`），或者 <https://github.com/BtbN/FFmpeg-Builds/releases>（选 `ffmpeg-master-latest-win64-gpl.zip`），解压后把 `bin\ffmpeg.exe` 放到项目根目录，也可以放进 `PATH`，或者在设置里填绝对路径
- 离线翻译要模型：NLLB-200-distilled-600M 原始权重在 <https://huggingface.co/facebook/nllb-200-distilled-600M>，装好 `ctranslate2` 和 `transformers` 后按下面「离线翻译模型」一节转换一次，把结果放到 `models\nllb`

`requirements.txt` 里的依赖全部走 pip 公共源，不需要额外下载别的东西：OCR 用的是 `rapidocr-onnxruntime`，模型随 pip 包一起装好；翻译推理用 `ctranslate2` 和 `sentencepiece`；抓屏用 `mss`，热键用 `pywin32`。

### 5. 启动

```bash
python main.py
```

也可以直接双击 `启动.bat`（有 `venv` 就用 `venv`，没有就用系统 `pythonw`）。

启动后常驻托盘，关掉主界面只是隐藏，热键继续生效。带 `--tray` 参数启动时只驻留托盘、不显示主界面，供开机自启使用。

首次运行会在 `%APPDATA%\Pd2QShot\config.json` 生成配置，截图默认存到 `图片\Pd²Q摄`，录屏默认存到 `视频\Pd²Q摄`。

### 6. 打包成单文件 exe

```bash
pip install pyinstaller
powershell -ExecutionPolicy Bypass -File build.ps1
```

产物是 `dist\Pd2QShot.exe`。`build.ps1` 发现 `assets\pd2q.ico` 不存在时会先调 `tools\make_icon.py` 生成图标，不用手动准备。分发时把 exe 和 `ffmpeg.exe`、`models` 放在同一个文件夹里就行。

### 7. 开机自启

设置页最上面打开「开机自启」开关，再点右侧的「应用」即可。等价于在注册表 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 里写一项 `Pd2QShot = "<程序路径>" --tray`，开机只驻留托盘，功能照常可用。想取消就关掉开关再点应用。

## 在线更新

程序内置 GitHub 在线更新，仓库是 <https://github.com/Kmef404/Pd2Qs>，当前版本号写在 `app/version_info.py`。

- 主界面打开后 2.5 秒自动检查一次；`--tray` 常驻托盘时 6 秒后静默检查。
- 主界面在用的时候发现新版本：弹窗写明版本号和更新说明，点「立即更新」开始下载，进度条显示已下载和总量，下完自动替换 exe 并重启。
- 托盘静默态发现新版本：桌面右下角弹一条提示，同时在后台静默下载，更新完自动重启回托盘。
- 设置页可以关掉「启动时自动检查」，也可以点「检查更新」手动查一次。

检查顺序：先看仓库最新的 release（`releases/latest`），tag 写成 `v1.1.0` 这种，比内置版本新才算有更新，release 正文当更新说明，附件里优先取 `.exe`，其次取 `.zip`；仓库还没有 release 时退到看最新 commit，和打包时写进 `BUILD_SHA` 的短 sha 比对，这种情况只提示仓库已更新、不自动替换。

发版流程：

1. 改 `app/version_info.py` 里的 `APP_VERSION`。`build.ps1` 打包时会自动把 `BUILD_SHA` 写成当前 git 短 sha，打完自动恢复成 `dev`，不用手动改。
2. `powershell -ExecutionPolicy Bypass -File build.ps1` 打包，产物 `dist\Pd2QShot.exe`。
3. 在仓库 Releases 里新建 tag `v<新版本号>`，正文写更新内容，把 exe 作为附件传上去。
4. 老版本下次启动就会提示并自动更新。

## 快捷键

| 功能 | 默认 |
| --- | --- |
| 截图 | Ctrl+Alt+A |
| 长截图 | Ctrl+Alt+L |
| 识别屏幕文字 | Ctrl+Alt+O |
| 屏幕翻译 | Ctrl+Alt+F |
| 录屏 | Ctrl+Alt+R |
| 贴图 | F3 |

全部可以在主界面「设置 → 快捷键」里改，每项都标了完整功能说明，清空表示不启用。设置页最上面的开机自启开关配独立的应用按钮，写入 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`，开机只驻留托盘。

## 离线翻译模型

翻译不联网，用的是 Meta 的 NLLB-200-distilled-600M（<https://huggingface.co/facebook/nllb-200-distilled-600M>），转成 ctranslate2 的 int8 格式，约 600 MB，支持中、繁中、英、日、韩、法、德、西、葡、俄、意、阿、泰、越、印尼、荷、波、土耳其、印地、乌克兰共二十种语言，源语言自动识别。

不想自己转的话，Release 里带了一个现成的 `nllb-models.zip`（557 MB），解压后把 `models` 文件夹放到 exe 同目录就能直接用。目录结构：

```
models/
  nllb/  config.json  model.bin  sentencepiece.bpe.model  shared_vocabulary.json
```

自己转换一次即可（要有 transformers 和 torch，转换只做一次，运行时不需要）：

```bash
pip install ctranslate2 transformers torch
ct2-transformers-converter --model facebook/nllb-200-distilled-600M --quantization int8 \
  --output_dir models/nllb --copy_files sentencepiece.bpe.model
```

模型不进仓库，程序优先读 exe 同目录的 `models`，其次读源码根目录的 `models`，也可以在 `config.json` 的 `models_dir` 里写绝对路径。找不到 `models/nllb` 时，程序会退回读旧版 Argos 的 OPUS-MT 目录（`models/en-zh`、`models/zh-en`）作为后备。

## 目录结构

```
main.py                 程序入口、托盘、热键、录制、拼图调度
app/config.py           配置读写
app/version_info.py     版本号与打包时的 commit 短 sha
app/update.py           检查 GitHub 更新、下载、解包、自替换
app/autostart.py        开机自启（HKCU Run 键读写）
app/hotkey.py           Win32 全局热键
app/capture/            抓屏、窗口识别、长截图拼接与控制条
app/overlay/            截图蒙层与标注
app/pin/                贴图窗口与图片库挑图面板
app/collage/            拼图编辑器
app/record/             ffmpeg 录制与控制条
app/ocr/                本地 OCR 与翻译
app/retype/             改字引擎（擦除背景、样式分析、新字重绘）
app/ui/                 主界面、工具栏、设置、图标
app/ui/updateui.py      更新弹窗与托盘更新提示
tools/make_icon.py      用代码渲染图标并生成 assets\pd2q.ico
```

## 说明

发送到手机、插入表情包这类依赖 QQ 账号体系的功能没有实现，其余本地可做的功能基本对齐。

## 协议

MIT
