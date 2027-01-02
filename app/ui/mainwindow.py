import os
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..config import APP_TITLE, APP_VERSION, CFG
from .appicon import make_app_icon
from .icons import make_icon
from .settings import SettingsPanel

STYLE = """
QMainWindow, QWidget#Root { background: #141418; }
QFrame#TitleBar { background: #17171c; border-bottom: 1px solid #23232a; }
QWidget#Nav { background: #17171c; border-right: 1px solid #23232a; }
QLabel#Title { color: #f0f0f4; font-family: "Microsoft YaHei UI"; font-size: 14px; font-weight: 600; }
QLabel#Sub { color: #7b7b86; font-family: "Microsoft YaHei UI"; font-size: 12px; }
QLabel#PageTitle { color: #f0f0f4; font-family: "Microsoft YaHei UI"; font-size: 17px; font-weight: 600; }
QLabel#CardTitle { color: #eaeaef; font-family: "Microsoft YaHei UI"; font-size: 13px; font-weight: 600; }
QLabel#CardDesc { color: #85858f; font-family: "Microsoft YaHei UI"; font-size: 11px; }
QLabel#Status { color: #9a9aa5; font-family: "Microsoft YaHei UI"; font-size: 12px;
    background: #17171b; padding: 0 12px; }
QPushButton#NavBtn { background: transparent; color: #a5a5b0; border: none; border-radius: 8px;
    padding: 9px 14px; text-align: left; font-family: "Microsoft YaHei UI"; font-size: 13px; }
QPushButton#NavBtn:hover { background: #1f1f26; color: #dcdce4; }
QPushButton#NavBtn:checked { background: #24242d; color: #6f9cff; }
QPushButton#Card { background: #1b1b21; border: 1px solid #26262e; border-radius: 10px;
    text-align: left; padding: 0; }
QPushButton#Card:hover { background: #22222b; border-color: #35353f; }
QPushButton#Card:pressed { background: #1a1a20; }
QPushButton#Win { background: transparent; border: none; border-radius: 0; padding: 0; }
QPushButton#Win:hover { background: #26262e; }
QPushButton#Win:pressed { background: #33333c; }
QPushButton#WinClose { background: transparent; border: none; border-radius: 0; padding: 0; }
QPushButton#WinClose:hover { background: #cf3a2c; }
QPushButton#WinClose:pressed { background: #b32f24; }
QPushButton { background: #2b2b33; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 6px; padding: 5px 14px; font-family: "Microsoft YaHei UI"; font-size: 13px; }
QPushButton:hover { background: #35353f; }
QPushButton#Primary { background: #2d6cff; border-color: #2d6cff; color: #ffffff; }
QPushButton#Primary:hover { background: #3f7bff; }
QPushButton#Ghost { background: transparent; border: 1px solid #33333c; color: #8f8f9a;
    padding: 3px 10px; font-size: 12px; }
QPushButton#Ghost:hover { background: #26262d; color: #dcdce4; border-color: #45454f; }
QListWidget { background: #1a1a20; border: 1px solid #26262e; border-radius: 8px;
    color: #dcdce4; font-family: "Microsoft YaHei UI"; font-size: 12px; padding: 4px; }
QListWidget::item { padding: 6px 6px; border-radius: 6px; }
QListWidget::item:hover { background: #24242d; }
QListWidget::item:selected { background: #2d6cff; color: #ffffff; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; border: none; }
QScrollBar::handle:vertical { background: rgba(226,226,236,140); border-radius: 4px;
    min-height: 36px; margin: 3px; }
QScrollBar::handle:vertical:hover { background: rgba(240,240,248,200); }
QScrollBar::handle:vertical:pressed { background: rgba(255,255,255,240); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; border: none; background: none; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; border: none; }
QScrollBar::handle:horizontal { background: rgba(226,226,236,140); border-radius: 4px;
    min-width: 36px; margin: 3px; }
QScrollBar::handle:horizontal:hover { background: rgba(240,240,248,200); }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; border: none; background: none; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: none; }
QFrame#Card { background: #1b1b21; border: 1px solid #26262e; border-radius: 10px; }
"""

ACTIONS = [
    ("shot", "截图", "框选、窗口识别、标注", "rect"),
    ("longshot", "长截图", "滚轮滚动，自动拼接", "longshot"),
    ("translate", "屏幕翻译", "框选识别语言，译文落成贴图", "trans"),
    ("record_full", "录屏 · 全屏", "原画质录制整个屏幕", "record"),
    ("record_region", "录屏 · 框选", "只录选中区域", "record"),
    ("gif", "GIF · 框选", "框一块录成动图", "gif"),
    ("pin", "贴图", "从图片库里挑一张贴到屏幕", "pin"),
    ("clear_pin", "清空贴图", "一次关掉屏幕上所有贴图", "trash"),
    ("collage", "拼图", "多图自由移动旋转缩放", "collage"),
]

MANUAL_HTML = """
<html><head><style>
body { color:#cfcfd8; font-family:'Microsoft YaHei UI'; font-size:13px; }
h2 { color:#f0f0f4; font-size:15px; font-weight:600; margin:0 0 8px 0; }
h3 { color:#9ec1ff; font-size:13px; font-weight:600; margin:16px 0 5px 0; }
p { color:#c4c4cf; font-size:13px; line-height:150%; margin:4px 0; }
li { color:#c4c4cf; font-size:13px; line-height:145%; margin:2px 0; }
b { color:#eaeaef; }
.tip { color:#82828e; font-size:12px; }
</style></head><body>
<h2>功能与使用方法</h2>
<p class="tip">这里只讲每个功能能做什么、怎么操作。所有可以自己调整的项目都集中在「设置」页。</p>

<h3>一、截图</h3>
<p>从主界面的「截图」卡片或托盘菜单进入后，整个屏幕会变暗，鼠标按下并拖动即可框选要截的范围，松开后选区固定下来，同时出现一条工具条。</p>
<ul>
<li><b>自动贴合</b>：拖动时如果鼠标经过某个窗口或按钮，选框会自动吸附到它的边缘。不想要贴合效果可以在设置里关掉「自动识别窗口与控件」。</li>
<li><b>选区锁死</b>：松开鼠标后选区就固定下来，不能再拖动选区整体移动，也不能再拖边缘改大小，也不点别处重新框。想换一块范围就按右键清空，重新拉一次。</li>
<li><b>放大镜</b>：还没框选时鼠标附近会跟一个小放大镜，显示局部像素和当前位置的颜色值，方便对齐和取色。</li>
<li><b>标注工具</b>：工具条上依次是矩形、椭圆、箭头、直线、柳叶笔、画笔、荧光笔、文字、编号、马赛克、高亮、填充、取色器。先点一个工具，再在选区里拖动或点击即可绘制；文字工具点一下就能输入。</li>
<li><b>柳叶笔</b>：两头尖、中间饱满的书法笔触，按住拖动沿轨迹成形，线宽越大笔锋越粗，适合划重点和圈批注。</li>
<li><b>编号备注</b>：编号点一下就落一个圆圈数字，落完立刻在旁边弹出浮条，上面能写备注、也能选颜色：第一行色板是备注文字颜色，第二行是圆圈颜色，点色块立即生效，点 ＋ 可以自己调任意颜色。备注是纯文字直接画在圆圈右侧、没有底色，回车确认；之后点回圆圈还能重新改备注和颜色，留空就是纯数字。</li>
<li><b>撤销与重做</b>：画错了点撤销回退一步，重做可以再拿回来。</li>
<li><b>延时</b>：设置里给截图填了延时的话，按下后先在屏幕正中倒数，数完自动进入框选；倒数期间点一下圆圈可以取消。</li>
<li><b>收尾</b>：工具条右侧可以复制到剪贴板、把选区贴成屏幕上的小窗、或者把选区送去拼图。最右边并排两个按钮，对勾是保存到设置里的保存目录，× 是取消，取消什么都不产生。</li>
</ul>

<h3>二、长截图</h3>
<p>进入后先框选出要滚动的区域，然后让内容滚动起来：可以推动鼠标滚轮，也可以直接用鼠标拖动画面。程序一边滚一边把画面拼成一张完整的长图，滚到想要的位置停下，点工具条上的保存或复制即可。拼接时会自动跳过重复的区域，接缝处不会重影。</p>

<h3>三、识别文字</h3>
<p>框选完成后点工具条上的识别文字按钮，选区里的文字会在本机识别一遍，识别结果铺在一块浮层里，可以像在网页上一样用鼠标按住拖选任意几个字、半句话或整段。选中以后旁边会冒出一个小浮条，上面有「复制」和「翻译」两个按钮。</p>
<p>识别在后台线程里跑，界面不会卡住，选区中间会显示识别进度，跑完自动铺字；整屏或长图分块多，等几十秒属正常。</p>
<ul>
<li><b>复制</b>：选中的文字直接进剪贴板，按钮会短暂变成「已复制」。</li>
<li><b>翻译</b>：点开一条细长的语言栏，左边选原文语言（默认自动识别），右边选要译成的语言，点翻译后会弹出一个小窗，里面是译文，只读可复制。</li>
<li><b>整体操作</b>：浮层右上角有「全选」和「复制全部」，× 关掉浮层回到画面。</li>
</ul>

<h3>四、改字</h3>
<p>截图框选完成后，点工具条上的改字按钮（方框里一个改字）进入改字模式。这时不预先识别，直接在画面上按住左键拖出要改的那块文字，松手就对这一块识别一次，原字、字号、颜色、字重自动填进面板，输入框里也带出原文，直接改字就行。</p>
<ul>
<li><b>选目标</b>：拖住要改的那一行文字框选，松手即识别；想圈不规则的一块就把框选形状换成画笔圈选，按住左键像拿笔画画一样围着字描一圈（笔迹是一条细蓝线带一圈淡光），松手时首尾自动连上闭合成一块，只擦掉圈住的部分，圈外的字一点不动。</li>
<li><b>框选形状</b>：面板最上面可以切换矩形、圆角矩形、椭圆、画笔圈选，随时切换。</li>
<li><b>改样式</b>：输入新文字后字号、粗体、字距、对齐、颜色可调，方向按钮微调位置，改动立刻在画面上重绘预览。字体不用手选，松手时已按原字自动匹配，面板里只显示匹配结果。</li>
<li><b>应用与退出</b>：点应用写入画面，可以接着拖下一处继续改；点面板的 × 或右键退出，已应用的改字保留，撤销可以回退。</li>
<li><b>只动这几个字</b>：先把这一小块里的墨迹找出来，再按圈定形状抠一遍，只擦落在墨迹上的像素，同一行左右邻居和上下一行都不碰。</li>
<li><b>字体跟着原字</b>：用原字墨迹和雅黑、雅黑粗、黑体、宋体、楷体、仿宋逐个比对，取最像的填进面板，粗体、字距、颜色一起量出来；字号按新字墨迹高度找原生字号直接画，不缩放，笔画粗细和边缘清晰度和原字一致，左上角按像素对齐；新字的墨迹覆盖率再按原字补一遍，连粗细分量都对得上。</li>
<li><b>补底</b>：纯色或平色背景直接取周围底色补平，渐变或纹理背景按四周像素扩散式修补，原字不留残影；修好之后按原图周围的颗粒感补一层一样的噪点，凑近看也看不出补过的方块。</li>
</ul>

<h3>五、屏幕翻译</h3>
<p>框选一块区域后点工具栏的「翻译」，弹出一条细长的语言栏：左边是原文语言（默认自动识别，也可以自己指定），右边是要译成的语言，点翻译。识别和翻译都在本机完成，译好之后截图界面直接关掉，把排版好的译文以一张浅色卡片落在原选区的位置上，卡片左上角标着「译文」。
</p>
<ul>
<li><b>语言</b>：语言栏里列了常见语种，不止中英。</li>
<li><b>版式</b>：译文按选区宽度自动换行，段落之间留空行，内容多的时候卡片变成竖长条；字号跟着原文字号走并适当放大，装不下就自动收一点字号重排，保证整张卡片一次看得全。一行被切成几块时按位置拼回整句、上下相邻的折行并成一整段再送翻译，不会出现半句碎片译文。
<li><b>识别</b>：整块、分片、增强、锐化放大一共六路一起跑取最好的一份，取完再把每一行单独放大重认一次，把首尾被切掉的字补回来；深浅底、标准机器体中文都能认；剩下的漏行按墨迹再找一遍补识别。
<li><b>配色</b>：卡片统一浅底深字，不跟随原界面的深色底，避免和原截图混在一起。</li>
<li><b>模型</b>：翻译走本机离线模型，中英互译优先用更通顺的成对模型，其他语种走多语种模型；第一次使用需要把模型文件夹放到软件同目录的 models 里，全程不联网。</li>
<li><b>收尾</b>：卡片贴在原选区左上角，可以像普通贴图一样拖动、缩放、复制、保存，点 × 关掉；原截图不改动，译得不满意就关掉重来。识别或翻译中途出错会给你一句提示，不会静默关掉界面。</li>
</ul>
<h3>六、录屏</h3>
<ul>
<li><b>全屏录制</b>：直接录整个屏幕，保持原画质。</li>
<li><b>框选录制</b>：先框出一块区域，之后只录这块区域。</li>
<li><b>GIF 框选</b>：和框选录制一样先框一块，录完自动转成循环播放的 GIF 动图存到截图目录，帧率和宽度在设置里调。</li>
<li><b>倒计时</b>：如果在设置里给了延时，开始前屏幕正中间会出现一个大号倒计时，数到 1 就自动开始；不想等了点一下圆圈即可取消。</li>
<li><b>录制中</b>：屏幕上会出现一个小控制条，可以暂停、继续、停止，也可以把控制条隐藏起来只留录制状态。</li>`r`n<li><b>录制区域</b>：录制开始后，录制区域以外的画面会盖上一层半透明灰，只留录制区域明亮，四周再显示一圈细边框和尺寸标签，视频是红色、GIF 是蓝色、暂停变黄；遮罩和框线都画在区域之外，不会被录进画面，停下就消失。</li>
<li><b>结果</b>：停止后视频自动保存到设置里的录屏目录，文件名带时间。画质档和帧率都在设置里调。</li>
<li><b>依赖</b>：录屏需要 ffmpeg，默认会找软件同目录下的 ffmpeg.exe，找不到可以在设置里手动指定路径。</li>
</ul>

<h3>七、贴图</h3>
<p>点「贴图」会先弹出一个挑图的窗口，默认列出保存目录里已经截好的图片，从左到右、从上到下按时间排，最新的排在左上角，越往右往下越早。点一张就选中，点右下角贴到屏幕，双击一张可以直接贴。挑图窗口上方可以换目录，也可以刷新。贴出来的图片是一个始终置顶的小窗：拖动移动，滚轮以鼠标位置为中心放大缩小（最大放到屏幕刚好能放下，不会撑到屏幕外也点不着；缩小时有下限，最小也保留一小块看得见的样子，不会缩成一个点），右键菜单里还能复制、另存为、左右旋转、翻转、恢复原始大小、调透明度、鼠标穿透和关闭。</p>
<p>右键菜单里还有「清空屏幕上的贴图」，点一下屏幕上所有贴图连同它们开着的窗口一起关掉，只留桌面。主界面的「清空贴图」卡片是同一件事，设置里也给了单独的快捷键。</p>

<h3>八、拼图</h3>
<p>从主界面「拼图」卡片进入，也可以把截图选区直接送进来。窗口上方是工具条，中间是画布。</p>
<ul>
<li><b>加图</b>：点工具条上的加号选本地图片；也可以用右键菜单里的粘贴把剪贴板里的图片放进来，直接把图片拖进窗口也行。</li>
<li><b>移动与选中</b>：点一下图片即选中，按住拖动可以移动。</li>
<li><b>改大小</b>：选中后四周出现八个方块。拖左右两边的方块只改宽度，上边或下边固定不动；拖上下两边的方块只改高度，对边固定；拖四个角是等比缩放，对角固定。</li>
<li><b>旋转</b>：选中后图片上沿外侧有一段距离的地方有一个圆形箭头，拖动它就能任意角度旋转。</li>
<li><b>裁剪</b>：点工具条上的裁剪按钮，按钮会变成蓝底表示已经进入裁剪状态，然后在图片上按住左键拉出要保留的范围，点确定生效、点取消放弃；确定或取消之后按钮恢复原样，裁剪状态结束，要再裁一次得重新点。裁剪状态下拖动边缘是画裁剪框，不会改图片大小。</li>
<li><b>层次</b>：置顶、置底调整图片的叠放顺序。</li>
<li><b>重置与撤销</b>：重置把选中的图片恢复到刚加进来时的位置与大小；撤销、重做可以在操作之间前后走，能点的时候图标是白的，走到头了图标变灰点不动。</li>
<li><b>画布</b>：上方的宽高输入框可以改画布尺寸，图片始终被限制在画布范围内，不会跑到画布外面去。背景色可以换成纯色，画布边界有边框和四角标记，一眼能看清范围。</li>
<li><b>缩放</b>：滚轮缩放选中的那张图片，鼠标指在哪就以哪为中心放大缩小，鼠标底下那一点始终不动，图片和画布都不跟着缩放。</li>
<li><b>导出</b>：点导出，按画布尺寸输出一张图片到保存目录。</li>
</ul>

<h3>九、在线更新</h3>
<ul>
<li>主界面「功能」页右上角显示当前版本号，右边就是「检查更新」按钮，点一下立刻弹出检查面板，检查结果直接写在面板里。设置页里不再放检查更新的按钮。</li>
<li>检查到新版本会列出这次改了什么，点「立即更新」立刻开始连服务器，进度条走完自动换上新版本并重新启动程序；点「后台更新」则把主界面收进托盘，更新在后台下完并重启回托盘，期间可以继续做别的事。</li>
<li>下载中途网络断了会接着已经下好的部分继续，不会从头再来，也不会卡在一个百分比上不动。</li>
<li>更新包直接下到程序旁边的 .update 目录，替换时只改文件名，不再把几百兆的文件整份复制一遍；替换完顺手清掉残留的临时运行目录，再自己把新程序拉起来。</li>
<li>程序换文件用的是「先把旧程序改名，再把新程序放到原位」的办法，旧程序没关干净也不会卡住，替换不成功会保留原来的程序并在下次启动时提示重新更新。</li>
<li>放在托盘里的时候检查到新版本，只在屏幕右下角弹一条提示，不打扰当前工作，更新在后台做完就回托盘。</li>
<li>托盘右键菜单里也有「检查更新」。</li>
</ul>

<h3>十、托盘与关闭</h3>
<ul>
<li>关掉主窗口后默认只是隐藏到托盘，程序还在后台运行，功能随时可用。</li>
<li>单击托盘图标可以重新打开主界面，右键是完整的功能菜单。</li>
<li>要彻底退出，用托盘右键菜单里的「退出」。</li>
<li>如果更习惯关掉就退出，在设置里把「点击关闭按钮时」改成「关闭并退出软件」。</li>
<li>程序同一时间只跑一个，重复打开会把已经在跑的窗口叫出来。</li>
</ul>

<h3>十一、设置</h3>
<ul>
<li><b>开机自启</b>：设置页最上面单独一条。打开开关后点右侧的「应用」立即写进系统，开机时只在托盘里运行，不弹主界面，功能照常可用；关掉同理。</li>
<li><b>截图</b>：保存目录、图片格式、是否自动识别窗口、放大镜开关与倍数、自动清理保留数量、水印文字、保存后是否同时复制、截图延时。</li>
<li><b>录屏</b>：保存目录、ffmpeg 路径、画质档、帧率、录屏延时。</li>
<li><b>GIF</b>：动图的帧率与宽度、GIF 延时。截图、录屏、GIF 三份延时互相独立，填 0 就是不延时。</li>
<li><b>悬浮球</b>：开机自启下面单独一条，打开后屏幕上会出现一个始终置顶的小球，关掉即收起。
<li><b>窗口</b>：关闭按钮的行为。</li>
<li>每个分区右下角有「恢复默认」，底部的「全部恢复默认」一次性把整页恢复，改完点「保存设置」生效。</li>
</ul>

<h3>十二、悬浮球</h3>
<p>在设置里打开「悬浮球」后，屏幕上多出一个始终置顶的小球，按住可以直接拖到任意位置。</p>
<ul>
<li><b>吸边</b>：松手时靠近哪条边就贴到哪条边。贴左右两边会收成一条竖着的发光线，鼠标移过去球会从线里滑出来；贴上边也收成一条线，鼠标靠过去球会被一根细线吊着从上边弹下来晃两下；贴下边同样收成线，鼠标靠过去会有一块带渐变的底座升起来把球托住。</li>
<li><b>离开</b>：鼠标移开一会儿，球就重新收回线里，不会一直挡着画面。</li>
<li><b>点开的菜单</b>：点一下球，七个圆形图标沿弧线旋转着铺开，依次是设置、录屏框选、拼图、GIF 框选、翻译、截图、截长图，点哪个就进哪个功能。点球外面的空白处或者再点一次球就收起菜单。</li>
<li><b>关闭</b>：在设置里把悬浮球开关关掉，球立刻消失，下次打开软件也不会再出现。</li>
</ul>

<h3>十三、文件都在哪</h3>
<ul>
<li>截图默认保存在 图片/Pd²Q摄 文件夹，录屏默认保存在 视频/Pd²Q摄 文件夹，都可以在设置里改。</li>
<li>配置文件在 %APPDATA%/Pd2QShot/config.json。</li>
<li>离线翻译模型放在软件同目录的 models/nllb 文件夹。</li>
</ul>
</body></html>
"""


BLUE_BTN = (
    "QPushButton { background:#2d6cff; color:#ffffff; border:1px solid #2d6cff;"
    " border-radius:6px; padding:4px 14px; font-family:'Microsoft YaHei UI';"
    " font-size:12px; font-weight:700; }"
    "QPushButton:hover { background:#3f7bff; }"
)
GREEN_BTN = (
    "QPushButton { background:#1f9d55; color:#ffffff; border:1px solid #1f9d55;"
    " border-radius:6px; padding:4px 14px; font-family:'Microsoft YaHei UI';"
    " font-size:12px; font-weight:700; }"
)


class CopyButton(QPushButton):
    def __init__(self, payload, text="复制", parent=None):
        super().__init__(text, parent)
        self.payload = payload
        self.base_text = text
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet(BLUE_BTN)
        self.clicked.connect(self._do_copy)

    def _do_copy(self):
        QApplication.clipboard().setText(str(self.payload))
        self.setText("已复制")
        self.setStyleSheet(GREEN_BTN)
        self.setEnabled(False)
        QTimer.singleShot(1600, self._restore)

    def _restore(self):
        self.setText(self.base_text)
        self.setStyleSheet(BLUE_BTN)
        self.setEnabled(True)
        self.setCursor(Qt.PointingHandCursor)


class Card(QPushButton):
    def __init__(self, key, title, desc, icon_name, parent=None):
        super().__init__(parent)
        self.key = key
        self.setObjectName("Card")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(94)
        self.setMinimumWidth(196)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 12, 12)
        lay.setSpacing(12)

        ic = QLabel(self)
        ic.setFixedSize(QSize(34, 34))
        pm = make_icon(icon_name, "#6f9cff").pixmap(QSize(30, 30))
        ic.setPixmap(pm)
        ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet("background:#22304d;border-radius:8px;padding:2px;")
        lay.addWidget(ic, 0, Qt.AlignTop)

        col = QVBoxLayout()
        col.setSpacing(3)
        t = QLabel(title, self)
        t.setObjectName("CardTitle")
        d = QLabel(desc, self)
        d.setObjectName("CardDesc")
        d.setWordWrap(True)
        col.addWidget(t)
        col.addWidget(d)
        col.addStretch(1)
        lay.addLayout(col, 1)


class MainWindow(QMainWindow):
    actionRequested = Signal(str)
    settingsSaved = Signal()
    quitRequested = Signal()
    updateCheckRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setStyleSheet(STYLE)
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(make_app_icon())
        self.resize(1010, 700)
        self.setMinimumSize(QSize(880, 600))
        self._drag = None
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(lambda: self.status.setText(""))

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_title())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self._build_nav())

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_home())
        self.settings_panel = SettingsPanel()
        self.settings_panel.saved.connect(self._on_saved)
        self.settings_panel.closeModeChanged.connect(self._sync_close_tip)
        self.settings_panel.checkUpdate.connect(self.updateCheckRequested.emit)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(18, 10, 18, 10)
        wl.addWidget(self.settings_panel)
        self.stack.addWidget(wrap)
        self.stack.addWidget(self._build_manual())
        body.addWidget(self.stack, 1)
        outer.addLayout(body, 1)

        self.status = QLabel("")
        self.status.setObjectName("Status")
        self.status.setFixedHeight(28)
        outer.addWidget(self.status)

        self._center()
        self._sync_close_tip()
        self.goto(0)

    def _build_title(self):
        bar = QFrame()
        bar.setObjectName("TitleBar")
        bar.setFixedHeight(46)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 0, 0, 0)
        lay.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(make_app_icon().pixmap(QSize(20, 20)))
        lay.addWidget(ic)
        t = QLabel(APP_TITLE)
        t.setObjectName("Title")
        lay.addWidget(t)
        lay.addStretch(1)

        mn = QPushButton()
        mn.setObjectName("Win")
        mn.setIcon(make_icon("minimize", "#c8c8d2", 18))
        mn.setIconSize(QSize(18, 18))
        mn.setFixedSize(QSize(46, 32))
        mn.setCursor(Qt.ArrowCursor)
        mn.setFocusPolicy(Qt.NoFocus)
        mn.setAttribute(Qt.WA_Hover, True)
        mn.setToolTip("最小化")
        mn.clicked.connect(self.showMinimized)
        lay.addWidget(mn)

        self.max_btn = QPushButton()
        self.max_btn.setObjectName("Win")
        self.max_btn.setIcon(make_icon("maximize", "#c8c8d2", 18))
        self.max_btn.setIconSize(QSize(18, 18))
        self.max_btn.setFixedSize(QSize(46, 32))
        self.max_btn.setCursor(Qt.ArrowCursor)
        self.max_btn.setFocusPolicy(Qt.NoFocus)
        self.max_btn.setAttribute(Qt.WA_Hover, True)
        self.max_btn.setToolTip("最大化")
        self.max_btn.clicked.connect(self.toggle_max)
        lay.addWidget(self.max_btn)

        cl = QPushButton()
        cl.setObjectName("WinClose")
        cl.setIcon(make_icon("close", "#d8d8e0", 18))
        cl.setIconSize(QSize(18, 18))
        cl.setFixedSize(QSize(46, 32))
        cl.setCursor(Qt.ArrowCursor)
        cl.setFocusPolicy(Qt.NoFocus)
        cl.setAttribute(Qt.WA_Hover, True)
        cl.setToolTip("关闭到托盘")
        cl.clicked.connect(self.close)
        lay.addWidget(cl)
        self._title_bar = bar
        self.close_btn = cl
        return bar

    def _sync_close_tip(self):
        tray = CFG.get("close_to_tray", True)
        self.close_btn.setToolTip("关闭到托盘" if tray else "关闭并退出软件")
        self.nav_tip.setText(
            "关闭窗口只是隐藏\n功能与托盘继续可用"
            if tray
            else "关闭窗口即退出\n可在设置里改回托盘"
        )
    def toggle_max(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _sync_max_icon(self):
        if self.isMaximized():
            self.max_btn.setIcon(make_icon("restore", "#c8c8d2", 18))
            self.max_btn.setToolTip("还原")
        else:
            self.max_btn.setIcon(make_icon("maximize", "#c8c8d2", 18))
            self.max_btn.setToolTip("最大化")

    def _build_nav(self):
        nav = QWidget()
        nav.setObjectName("Nav")
        nav.setFixedWidth(150)
        lay = QVBoxLayout(nav)
        lay.setContentsMargins(10, 12, 10, 12)
        lay.setSpacing(4)
        self.nav_btns = []
        for i, (text, icon) in enumerate((("功能", "shot"), ("设置", "settings"), ("说明书", "book"))):
            b = QPushButton(text)
            b.setObjectName("NavBtn")
            b.setCheckable(True)
            b.setIcon(make_icon(icon, "#a5a5b0"))
            b.setIconSize(QSize(16, 16))
            b.clicked.connect(lambda _=False, x=i: self.goto(x))
            lay.addWidget(b)
            self.nav_btns.append(b)
        lay.addStretch(1)
        self.nav_tip = QLabel("")
        self.nav_tip.setObjectName("Sub")
        self.nav_tip.setWordWrap(True)
        lay.addWidget(self.nav_tip)
        return nav

    def _build_home(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        head = QHBoxLayout()
        t = QLabel("功能")
        t.setObjectName("PageTitle")
        head.addWidget(t)
        head.addStretch(1)
        self.ver_label = QLabel("v%s" % APP_VERSION)
        self.ver_label.setObjectName("Sub")
        head.addWidget(self.ver_label)
        self.upd_btn = QPushButton("检查更新")
        self.upd_btn.setObjectName("Primary")
        self.upd_btn.setCursor(Qt.PointingHandCursor)
        self.upd_btn.setFixedHeight(30)
        self.upd_btn.setToolTip("向 GitHub 仓库查询是否有新版本")
        self.upd_btn.clicked.connect(self.updateCheckRequested.emit)
        head.addWidget(self.upd_btn)
        lay.addLayout(head)

        grid = QGridLayout()
        grid.setSpacing(10)
        for i, (key, title, desc, icon) in enumerate(ACTIONS):
            c = Card(key, title, desc, icon)
            c.clicked.connect(lambda _=False, k=key: self._on_card(k))
            grid.addWidget(c, i // 3, i % 3)
        lay.addLayout(grid)

        row = QHBoxLayout()
        row.setSpacing(12)
        recent_box = QFrame()
        recent_box.setObjectName("Card")
        rl = QVBoxLayout(recent_box)
        rl.setContentsMargins(12, 10, 12, 10)
        rl.setSpacing(8)
        rh = QHBoxLayout()
        rt = QLabel("最近文件")
        rt.setObjectName("CardTitle")
        rh.addWidget(rt)
        rh.addStretch(1)
        rb = QPushButton("刷新")
        rb.setObjectName("Ghost")
        rb.clicked.connect(self.refresh_recent)
        rh.addWidget(rb)
        cb = QPushButton("清空")
        cb.setObjectName("Ghost")
        cb.clicked.connect(self.clear_recent)
        rh.addWidget(cb)
        od = QPushButton("打开目录")
        od.setObjectName("Ghost")
        od.clicked.connect(self.open_dirs)
        rh.addWidget(od)
        rl.addLayout(rh)
        self.recent = QListWidget()
        self.recent.itemDoubleClicked.connect(self._open_item)
        self.recent.setContextMenuPolicy(Qt.CustomContextMenu)
        self.recent.customContextMenuRequested.connect(self._recent_menu)
        rl.addWidget(self.recent, 1)
        row.addWidget(recent_box, 1)
        lay.addLayout(row, 1)

        contact = QFrame()
        contact.setObjectName("Card")
        contact.setFixedHeight(54)
        cl = QHBoxLayout(contact)
        cl.setContentsMargins(14, 8, 12, 8)
        cl.setSpacing(10)
        ct = QLabel("联系作者")
        ct.setObjectName("CardTitle")
        cl.addWidget(ct)
        cv = QLabel("抖音号  da_wu_lu_dan")
        cv.setStyleSheet(
            "color:#b9b9c4;font-family:'Microsoft YaHei UI';font-size:12px;background:transparent;"
        )
        cv.setTextInteractionFlags(Qt.TextSelectableByMouse)
        cl.addWidget(cv)
        cl.addStretch(1)
        self.douyin_copy = CopyButton("da_wu_lu_dan")
        cl.addWidget(self.douyin_copy)
        lay.addWidget(contact)

        self.refresh_recent()
        return page

    def set_check_busy(self, busy):
        btn = getattr(self, "upd_btn", None)
        if btn is None:
            return
        btn.setEnabled(not busy)
        btn.setText("正在检查…" if busy else "检查更新")

    def _build_manual(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("说明书")
        t.setObjectName("PageTitle")
        head.addWidget(t)
        head.addStretch(1)
        lay.addLayout(head)

        tb = QTextBrowser()
        tb.setFrameShape(QFrame.NoFrame)
        tb.setOpenExternalLinks(False)
        tb.setHtml(MANUAL_HTML)
        tb.setStyleSheet(
            "QTextBrowser { background:#1a1a20; border:1px solid #26262e; border-radius:8px;"
            " color:#cfcfd8; }"
        )
        lay.addWidget(tb, 1)
        return page

    def goto(self, index):
        self.stack.setCurrentIndex(index)
        for i, b in enumerate(self.nav_btns):
            b.setChecked(i == index)
        if index == 1 and getattr(self, "settings_panel", None) is not None:
            self.settings_panel.refresh_autostart()

    def _on_card(self, key):
        if key == "settings":
            self.goto(1)
            return
        self.actionRequested.emit(key)

    def _on_saved(self):
        self.set_status("设置已保存")
        self._sync_close_tip()
        self.settingsSaved.emit()

    def set_status(self, text, ms=4000):
        self.status.setText(text)
        if ms:
            self._status_timer.start(ms)

    def _shot_dir(self):
        d = Path(CFG.get("save_dir") or (Path.home() / "Pictures" / APP_TITLE))
        return d

    def _rec_dir(self):
        d = Path(CFG.get("record_dir") or (Path.home() / "Videos" / APP_TITLE))
        return d

    def _collect_recent(self, limit=40):
        items = []
        floor = float(CFG.get("recent_cleared") or 0)
        for d in (self._shot_dir(), self._rec_dir()):
            try:
                if not d.exists():
                    continue
                for p in d.iterdir():
                    if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp", ".mp4", ".gif"):
                        if p.stat().st_mtime <= floor:
                            continue
                        items.append(p)
            except Exception:
                continue
        items.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return items[:limit]

    def clear_recent(self):
        CFG["recent_cleared"] = time.time()
        self.refresh_recent()
        self.set_status("最近文件列表已清空，原文件仍保留在磁盘")

    def refresh_recent(self):
        self.recent.clear()
        for p in self._collect_recent():
            kind = "视频" if p.suffix.lower() in (".mp4", ".gif") else "图片"
            try:
                t = datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M")
            except Exception:
                t = ""
            it = QListWidgetItem("%s   %s   %s" % (kind, p.name, t))
            it.setData(Qt.UserRole, str(p))
            self.recent.addItem(it)
        if self.recent.count() == 0:
            it = QListWidgetItem("最近没有新文件，截一张图就会出现在这里")
            it.setFlags(Qt.NoItemFlags)
            self.recent.addItem(it)

    def _open_item(self, item):
        p = item.data(Qt.UserRole)
        if p:
            try:
                os.startfile(p)
            except Exception:
                pass

    def _recent_menu(self, pos):
        item = self.recent.itemAt(pos)
        if item is None:
            return
        p = item.data(Qt.UserRole)
        if not p:
            return
        m = QMenu(self)
        m.setStyleSheet(
            "QMenu{background:#232328;color:#e8e8ee;border:1px solid rgba(255,255,255,30);"
            "padding:4px;}QMenu::item{padding:5px 22px;}QMenu::item:selected{background:#2d6cff;}"
        )
        a1 = QAction("打开", m)
        a1.triggered.connect(lambda: os.startfile(p))
        a2 = QAction("打开所在文件夹", m)
        a2.triggered.connect(lambda: os.startfile(str(Path(p).parent)))
        m.addAction(a1)
        m.addAction(a2)
        m.exec(self.recent.mapToGlobal(pos))

    def open_dirs(self):
        try:
            d = self._shot_dir()
            d.mkdir(parents=True, exist_ok=True)
            os.startfile(str(d))
        except Exception:
            pass

    def _center(self):
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(
            scr.center().x() - self.width() // 2,
            scr.center().y() - self.height() // 2,
        )

    def show_and_raise(self):
        if self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        top = bool(self.windowFlags() & Qt.WindowStaysOnTopHint)
        if not top:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.show()
        self.raise_()
        self.activateWindow()
        hwnd = int(self.winId())
        try:
            import ctypes

            ctypes.windll.user32.SetForegroundWindow(hwnd)
            ctypes.windll.user32.BringWindowToTop(hwnd)
        except Exception:
            pass
        if not top:
            QTimer.singleShot(700, self._drop_top)
        self.refresh_recent()

    def _drop_top(self):
        if not self.isVisible():
            return
        pos = self.pos()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, False)
        self.show()
        self.move(pos)
        self.raise_()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() < 46:
            if self.isMaximized():
                super().mousePressEvent(e)
                return
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() < 46:
            self.toggle_max()
            e.accept()
            return
        super().mouseDoubleClickEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag = None
        super().mouseReleaseEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "max_btn", None) is not None:
            self._sync_max_icon()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.WindowStateChange and getattr(self, "max_btn", None) is not None:
            self._sync_max_icon()

    def closeEvent(self, e):
        if getattr(self, "_force_quit", False):
            e.accept()
            return
        if CFG.get("close_to_tray", True):
            e.ignore()
            self.hide()
        else:
            e.ignore()
            self.quitRequested.emit()
