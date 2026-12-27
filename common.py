"""公用的尺寸、图标和 EasyFace 工程写入。"""
from pathlib import Path
from xml.sax.saxutils import quoteattr
import imageio_ffmpeg
from PIL import Image, ImageDraw

ROOT = Path(__file__).parent
OUT = ROOT / "out"
FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, S = 336, 480, 4           # 手环 10 Pro 的画面大小; S 为超采样倍数
DEVICE = "567"                  # EasyFace 里 Mi Band 10 Pro 的代号
BUILD_ID = "169310065"          # 编译器只认 9 位的 ID, 编译后再换成正式的 12 位
PREVIEW = (230, 328)            # 表盘文件自带缩略图的大小
WEEK = "一二三四五六日"
WEATHER = ("sunny", "partly", "cloudy", "rain", "snow", "thunder", "fog")
# 图标序号 (见 WEATHER) -> 手环的天气代码
CODES = {0: [0], 1: [1], 2: [2], 3: [3, 7, 8, 9, 10, 11, 12, 19, 21, 22, 23, 24, 25, 301],
         4: [6, 13, 14, 15, 16, 17, 26, 27, 28, 302], 5: [4, 5], 6: [18, 20, 29, 30, 31, 32, 35, 49, 53, 54, 55, 56, 57, 58]}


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
    ImageDraw.Draw(m).rounded_rectangle([0, 0, W * S - 1, H * S - 1], 48 * S, fill=255)
    out = Image.new("RGB", (W + 40, H + 40), (58, 60, 64))
    out.paste(im.convert("RGB"), (20, 20), m.resize((W, H), Image.LANCZOS))
    return out
