"""公用的尺寸、图标和 EasyFace 工程写入。"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from xml.sax.saxutils import quoteattr
import imageio_ffmpeg
from PIL import Image, ImageDraw

ROOT = Path(__file__).parent
OUT = ROOT / "out"
FF = imageio_ffmpeg.get_ffmpeg_exe()
S = 4                           # 超采样倍数
# 版式。time: 时间数字的宽、高、字高, 冒号宽, 上沿; rule: 时间下方分隔线; row: 日期行中线; frame: 人物画框上下沿;
# panel: 底部面板 x0, x1, y0, y1; cols、centers: 面板分栏线与四项的中线; top: 顶部一条 (徽记、符文、两角) 相对手环版的位移;
# date: 日期, 分隔菱形, 热量图标, 热量, 分隔菱形, 天气图标, 气温, 度数符号的 x; move_top: 会动的区域从哪一行开始
BAND = SimpleNamespace(time=(52, 78, 60, 24, 41), rule=119, row=138, frame=(160, 361), panel=(14, 322, 377, 445), cols=(104, 188, 244),
                       centers=(59.5, 146.5, 216.5, 283.5), top=(0, 0), date=(17, 121, 132, 157, 226, 239, 267, 309), move_top=152)
WATCH = SimpleNamespace(time=(62, 92, 71, 28, 46), rule=139, row=159, frame=(182, 386), panel=(22, 410, 402, 470), cols=(135, 241, 312),
                        centers=(79, 188.5, 277, 361), top=(48, 6), date=(30, 150, 180, 205, 291, 320, 348, 390), move_top=175)
# 型号 -> (名称, EasyFace 代号, 宽, 高, 圆角, 缩略图大小, 版式)
DEVICES = {
    "band10pro": ("小米手环 10 Pro", "567", 336, 480, 48, (230, 328), BAND),
    "band9pro": ("小米手环 9 Pro", "367", 336, 480, 48, (230, 328), BAND),
    "watch5": ("REDMI Watch 5", "465", 432, 514, 103, (432, 514), WATCH),
    "watch6": ("REDMI Watch 6", "565", 432, 514, 103, (432, 514), WATCH),
}


def chosen():
    """命令行 --device 选的型号。各处尺寸在载入时就要用到, 所以先于其他参数读取; 经环境变量传给画预览的子进程。"""
    for i, a in enumerate(sys.argv):
        if a == "--device" and i + 1 < len(sys.argv):
            os.environ["WATCHFACE_DEVICE"] = sys.argv[i + 1]
        elif a.startswith("--device="):
            os.environ["WATCHFACE_DEVICE"] = a.split("=", 1)[1]
    key = os.environ.get("WATCHFACE_DEVICE", "band10pro")
    if key not in DEVICES:
        raise SystemExit(f"--device 只能是 {', '.join(DEVICES)}")
    return key


MODEL = chosen()
MODEL_NAME, DEVICE, W, H, RADIUS, PREVIEW, LAYOUT = DEVICES[MODEL]  # PREVIEW 为表盘文件自带缩略图的大小
# 背景里的坐标都按手环的 336x480 书写; 换成别的屏幕时等比放大 K 倍并居中, 左右多出来的部分露出更宽的画面
K = H / 480
OX = (W - 336 * K) / 2
BUILD_ID = "169310065"          # 编译器只认 9 位的 ID, 编译后再换成正式的 12 位
WEEK = "一二三四五六日"
WEATHER = ("sunny", "partly", "cloudy", "rain", "snow", "thunder", "fog")
# 图标序号 (见 WEATHER) -> 手环的天气代码
CODES = {0: [0], 1: [1], 2: [2], 3: [3, 7, 8, 9, 10, 11, 12, 19, 21, 22, 23, 24, 25, 301],
         4: [6, 13, 14, 15, 16, 17, 26, 27, 28, 302], 5: [4, 5], 6: [18, 20, 29, 30, 31, 32, 35, 49, 53, 54, 55, 56, 57, 58]}


def px(x):
    """手环坐标 -> 本机坐标 (横向)。"""
    return x * K + OX


def py(y):
    return y * K


def box(q):
    """手环坐标的 (左, 上, 右, 下) -> 本机像素。"""
    return round(px(q[0])), round(py(q[1])), round(px(q[2])), round(py(q[3]))


class Project:
    def __init__(self, folder, name, title):
        self.dir, self.name, self.title = folder, name, title
        self.widgets = []
        (folder / "images").mkdir(parents=True)
        (folder / "output").mkdir()

    def img(self, name, im):
        im.save(self.dir / "images" / f"{name}.png")
        return f"{name}.png"

    def add(self, shape, name, x, y, w, h, **kw):
        at = {"Shape": shape, "Name": name, **kw, "X": round(x), "Y": round(y), "Width": w, "Height": h, "Alpha": 255, "Visible_Src": 0}
        self.widgets.append("    <Widget " + " ".join(f"{k}={quoteattr(str(v))}" for k, v in at.items()) + " />")

    def image(self, name, im, x, y):
        self.add(30, name, x, y, *im.size, Bitmap=self.img(name, im))

    def number(self, name, ims, x, y, src, digits=1, align=0, hide=0):
        # 图片文件名按组件区分, 避免不同数据源共用同一张图
        files = [self.img(f"{name}_{i}", im) for i, im in enumerate(ims)]
        self.add(32, name, x, y, ims[0].width * digits, ims[0].height, BitmapList="|".join(files), Digits=digits,
                 Alignment=align, Value_Src=src, Spacing=0, Blanking=hide)

    def images(self, name, pairs, x, y, src, default=0):
        files, size = {}, None
        for _, key, im in pairs:
            files.setdefault(key, self.img(f"{name}_{key}".replace("[", "").replace("]", "").replace("@", "_"), im))
            size = im.size
        self.add(31, name, x, y, *size, BitmapList="|".join(f"({i}):{files[k]}" for i, k, _ in pairs),
                 DefaultIndex=default, Index_Src=src)

    def script(self, text, images):
        """脚本层: main.lua 与它用到的图片放在 app/lua; 叠放次序与其他组件相同, 按添加先后。"""
        (self.dir / "app" / "lua").mkdir(parents=True)
        (self.dir / "app" / "lua" / "main.lua").write_text(text, encoding="utf-8", newline="\n")
        for name, im in images.items():
            im.save(self.dir / "app" / "lua" / f"{name}.png", optimize=True)
        self.widgets.append(f'    <Widget Shape="34" Name="app_lua%2Fmain.lua" X="0" Y="0" Width="{W}" Height="{H}" Alpha="0" Visible_Src="0" />')

    def write(self, preview):
        self.img("preview", preview)
        xml = ['<?xml version="1.0" encoding="utf-8"?>', f'<FaceProject DeviceType="{DEVICE}" Id="{BUILD_ID}">',
               f'  <Screen Title={quoteattr(self.title)} Bitmap="preview.png">', *self.widgets, "  </Screen>", "</FaceProject>"]
        path = self.dir / f"{self.name}.fprj"
        path.write_text("\n".join(xml), encoding="utf-8")
        return path


def icon(kind, size, color):
    """睡眠、心率、步数图标, 32 网格。"""
    k = size * S / 32
    im = Image.new("RGBA", (size * S, size * S), color + (0,))
    d = ImageDraw.Draw(im)

    def e(cx, cy, r, c=color):
        d.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=c + (255,))

    def poly(pts, c=color):
        d.polygon([(x * k, y * k) for x, y in pts], fill=c + (255,))

    if kind == "sleep":
        e(15, 17, 11, color)
        d.ellipse([10 * k, 2 * k, 30 * k, 22 * k], fill=color + (0,))
    elif kind == "heart":
        e(10.5, 12, 6.2), e(21.5, 12, 6.2), poly([(5, 15), (27, 15), (16, 28)])
    elif kind == "steps":
        for x, y in ((10, 11), (21, 7)):
            d.ellipse([(x - 4) * k, (y - 6) * k, (x + 4) * k, (y + 6) * k], fill=color + (255,))
            e(x, y + 11, 3)
    return im.resize((size, size), Image.LANCZOS)


def on_device(im):
    """裁成屏幕的圆角, 放在灰底上。"""
    m = Image.new("L", (W * S, H * S))
    ImageDraw.Draw(m).rounded_rectangle([0, 0, W * S - 1, H * S - 1], RADIUS * S, fill=255)
    out = Image.new("RGB", (W + 40, H + 40), (58, 60, 64))
    out.paste(im.convert("RGB"), (20, 20), m.resize((W, H), Image.LANCZOS))
    return out
