"""「深渊圣咏」表盘生成器: 小米手环 10 Pro / 9 Pro, REDMI Watch 5 / 6 (用 --device 选, 见 common.py)。符文、数字、图标与蝠鲼徽记均由代码绘制。

只出预览:   python abyss.py
编译表盘:   python abyss.py --compiler EasyFace所在目录
日光、夜景和夜里的眼睛在 daynight.py。
"""
import argparse
import functools
import math
import re
import shutil
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
import common as b
import daynight as dn

W, H, S, LAY = b.W, b.H, b.S, b.LAYOUT
# 表盘 ID: 12 位, 前 4 位固定为 9798。ID 相同的表盘会互相覆盖, 发布自己的改版前请用 --id 换一个
NAME, TITLE, FACE_ID, VERSION = "abyssal_hymn", "Abyssal Hymn", "979816930101", (1, 0, 0)
GOLD, ICE, IVORY, DIM = (226, 198, 142), (138, 204, 246), (244, 239, 226), (170, 166, 156)
# 睁眼循环: 原速; 开头闭眼约 1 秒后睁开。起点、长度和帧数见 dn.START、dn.PERIOD、dn.FRAMES
SHUTTER = .04  # 每帧混合这么长时间 (秒) 内的原片, 像电影快门一样带一点拖影, 帧率不高时看起来更顺
STILL = .37  # 静态部分取日光循环的这一刻, 光斑正好落在身体上
FADE = 17  # 循环末尾这么多帧 (1 秒) 渐渐换成开头之前的画面: 姿势相同, 只差发丝边缘, 看不出接头
CROP_X = 0.165  # 16:9 视频的裁切位置, 越大, 画面内容越靠左
CORAL = (255, 128, 112)
# (起始分数, 档位); 分段是本表盘自定的, 不是小米官方标准。0 视为无数据
STRESS_STEPS = [(0, 0), (1, 1), (30, 2), (60, 3), (80, 4)]
TIME_W, TIME_H, TIME_FONT, COLON_W, TIME_Y = LAY.time
# 版式: 日期行与底部面板的数字高 18 px (真机约 1.4 mm), 字形略收窄
NUM_H, NUM_CELL, NUM_LINE, NUM_WIDE = 18, (14, 28), 2.1, .88
RULE_Y, ROW_Y, FRAME_Y, PANEL = LAY.rule, LAY.row, LAY.frame, LAY.panel  # 各型号的位置见 common.py
COLS = LAY.cols                 # 面板分栏线: 平时四项都居中, 睡眠 4 位、步数 5 位、心率 3 位、电量 100 也放得下
TOP_X, TOP_Y = LAY.top
BACKGROUND = f"anim_[0@{dn.STEP}]"
SOFT = 14                       # 会动的区域 (dn.MOVE) 四边用这么多像素过渡到静态画面
AOD_LIGHT = .62                 # 息屏图片的亮度
# 原创符文: 6x10 网格上的折线 (p) 与圆 (c)
RUNES = [
    [("p", (3, 0), (3, 10)), ("p", (0, 3), (3, 6), (6, 3))],
    [("p", (0, 0), (0, 7), (3, 10), (6, 7)), ("c", 3, 3, 1.5)],
    [("p", (0, 10), (3, 0), (6, 10)), ("p", (0, 6), (6, 6))],
    [("c", 3, 3, 3), ("p", (3, 6), (3, 10)), ("p", (1, 8.5), (5, 8.5))],
    [("p", (6, 0), (1, 3), (5, 6), (0, 10))],
    [("p", (0, 0), (6, 0), (3, 5), (3, 10)), ("c", 3, 7.5, .6)],
    [("p", (0, 0), (0, 10)), ("p", (0, 2), (5, 4), (0, 7)), ("p", (5, 8), (5, 10))],
    [("p", (0, 2), (3, 0), (6, 2)), ("p", (0, 6), (3, 4), (6, 6)), ("p", (3, 4), (3, 10))],
    [("p", (1, 0), (1, 10), (5, 10)), ("p", (5, 0), (5, 6), (1, 6))],
    [("p", (3, 0), (6, 5), (3, 10), (0, 5), (3, 0)), ("p", (3, 3), (3, 7))],
    [("p", (0, 0), (6, 10)), ("p", (6, 0), (3, 5))],
    [("p", (0, 0), (0, 10), (6, 10)), ("c", 4, 4, 1.6)],
    [("p", (0, 10), (0, 2), (3, 0), (6, 2), (6, 10)), ("p", (3, 5), (3, 10))],
    [("p", (0, 10), (0, 0), (6, 10), (6, 0))],
    [("c", 3, 5, 3), ("p", (3, 0), (3, 10))],
    [("p", (0, 10), (0, 0), (6, 3), (0, 6))],
    [("c", 3, 3.5, 3), ("p", (3, 5), (6, 10))],
    [("p", (0, 0), (6, 2.5), (0, 5), (6, 7.5), (0, 10))],
    [("p", (6, 1), (2, 1), (0, 3), (6, 7), (4, 9), (0, 9))],
    [("p", (0, 1), (6, 1)), ("p", (3, 1), (3, 10)), ("p", (1, 7), (3, 10), (5, 7))],
    [("p", (0, 0), (0, 8), (6, 8), (6, 0)), ("p", (3, 4), (3, 8))],
    [("p", (0, 0), (3, 10), (6, 0)), ("c", 3, 2, 1)],
    [("p", (0, 0), (1.5, 10), (3, 3), (4.5, 10), (6, 0))],
    [("p", (0, 0), (6, 10)), ("p", (6, 0), (0, 10)), ("p", (0, 5), (6, 5))],
    [("p", (0, 0), (3, 4), (6, 0)), ("p", (3, 4), (3, 10)), ("p", (0, 8), (6, 8))],
    [("p", (0, 0), (6, 0), (0, 10), (6, 10)), ("p", (1, 5), (5, 5))],
]
# 26 个原创字形依次对应 A~Z, 改这里就能换词 (字数需与位置一致)
WORDS = {"左": "CLEMENTIA", "上左": "ABYSSAL", "上右": "HYMN", "下": "AETERRNO AMORA"}  # 空格画成菱形
# 放入 text/<名字>.png 即可替换对应位置: (x, y, 宽, 高)
SLOTS = {"左": (7, FRAME_Y[0] + 10, 14, 181), "上左": (58 + TOP_X, 10 + TOP_Y, 66, 12), "上右": (212 + TOP_X, 10 + TOP_Y, 66, 12), "下": (W // 2 - 70, PANEL[3] + 5, 140, 12)}


def slot_image(name):
    """读取用户文字图: 透明底取透明度, 否则按明暗自动判断底色; 返回蒙版。"""
    f = b.ROOT / "text" / f"{name}.png"
    if not f.exists():
        return None
    im = Image.open(f).convert("RGBA")
    m = im.getchannel("A")
    if m.getextrema()[0] > 250:
        m = im.convert("L")
        if m.getpixel((0, 0)) > 127:
            m = ImageOps.invert(m)
    box = m.getbbox()
    if not box:
        raise ValueError(f"{f} 里没有可见的文字")
    return ImageOps.contain(m.crop(box), SLOTS[name][2:], Image.LANCZOS)


def place_slots(im, color, alpha, names, dx=0, dy=0):
    for n in names:
        m = slot_image(n)
        if m:
            x, y, w, h = SLOTS[n]
            layer = Image.new("RGBA", m.size, color + (0,))
            layer.putalpha(m.point(lambda v: v * alpha // 255))
            im.alpha_composite(layer, (x + dx + (w - m.width) // 2, y + dy + (h - m.height) // 2))
    return im


def word(d, name, x, y, dx, dy, h, color, w):
    if slot_image(name) is None:
        for i, ch in enumerate(WORDS[name]):
            if ch == " ":
                diamond(d, x + i * dx + h * .3, y + i * dy + h / 2, 2.2, color)
            else:
                rune(d, ord(ch) - 65, x + i * dx, y + i * dy, h, color, w)


def rune(d, i, x, y, h, color, w=1.0):
    k = h / 10
    for kind, *v in RUNES[i % len(RUNES)]:
        if kind == "p":
            d.line([((x + a * k) * S, (y + c * k) * S) for a, c in v], fill=color, width=round(w * S), joint="curve")
        else:
            cx, cy, r = v
            d.ellipse([(x + (cx - r) * k) * S, (y + (cy - r) * k) * S, (x + (cx + r) * k) * S, (y + (cy + r) * k) * S], outline=color, width=round(w * S))


def curve(p0, p1, p2, n=16):
    return [tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * c + t * t * e for a, c, e in zip(p0, p1, p2)) for t in (i / n for i in range(n + 1))]


def ray(d, cx, cy, width, color, cut=None, bend=lambda x, y: (x, y)):
    """俯视蝠鲼: 头鳍、弧形翼、长尾, 中央镂空菱形与鳃线。"""
    k = width / 72
    half = [(0, -9), (3, -9), (4, -17), (7, -11)] + curve((7, -11), (22, -11), (36, 5)) + curve((36, 5), (20, 3), (7, 13)) + [(2, 16), (0, 40)]
    pts = half + [(-x, y) for x, y in reversed(half)]

    def t(ps):
        return [((cx + x * k) * S, (cy + y * k) * S) for x, y in (bend(*q) for q in ps)]
    d.polygon(t(pts), fill=color)
    if cut:
        d.polygon(t([(0, -5), (3, 1), (0, 9), (-3, 1)]), fill=cut)
        for s in (1, -1):
            d.line(t([(s * 7, -5), (s * 9, 4)]), fill=cut, width=max(1, round(1.3 * k * S)))
            d.line(t([(s * 13, -4), (s * 16, 3)]), fill=cut, width=max(1, round(1.3 * k * S)))


MANTA_MS, MANTA_FRAMES = 150, 16
MANTAS = {"top": (21 + TOP_Y, 46, GOLD), "panel": (PANEL[2] - 3, 30, ICE)}  # 中心 y, 翼展, 颜色; 水平居中


def manta_frames(width, color):
    """游动: 翼波从身体传向翼尖, 尾部滞后轻摆, 身体微微浮沉。返回 (帧, 中心在画布内的坐标)。"""
    w, h, cx, cy = round(width * 1.12) + 2, round(width * .98) + 4, 0, 0
    w += w % 2
    cx, cy = w / 2, width * .34 + 2
    out = []
    for i in range(MANTA_FRAMES):
        t = math.tau * i / MANTA_FRAMES

        def bend(x, y):
            u = min(1, abs(x) / 36)
            lift = 6.5 * u ** 1.5 * math.sin(t - 1.3 * u)
            tail = max(0, (y - 13) / 27) if abs(x) < 3 else 0
            return x * (1 - .05 * u * (1 - math.cos(2 * t - 1.3 * u)) / 2) + 2.4 * tail ** 2 * math.sin(t - 1.6), y + lift - 1.1 * math.sin(t + .5)
        im = Image.new("RGBA", (w * S, h * S), color + (0,))
        ray(ImageDraw.Draw(im), cx, cy, width, color + (255,), (8, 14, 26, 255), bend)
        out.append(im.resize((w, h), Image.LANCZOS))
    return out, cx, cy


def manta(pr, key, moving):
    y, width, color = MANTAS[key]
    ims, cx, cy = manta_frames(width, color)
    if moving:
        pr.images(f"anim_[0@{MANTA_MS}]_manta_{key}", [(i, f"{i:02d}", f) for i, f in enumerate(ims)], W / 2 - cx, y - cy, 0)
    else:
        pr.image(f"manta_{key}", ims[0], W / 2 - cx, y - cy)


def diamond(d, x, y, r, color):
    d.polygon([(x * S, (y - r) * S), ((x + r) * S, y * S), (x * S, (y + r) * S), ((x - r) * S, y * S)], fill=color)


def line(d, pts, color, w=1.0):
    d.line([(x * S, y * S) for x, y in pts], fill=color, width=max(1, round(w * S)), joint="curve")


def ornaments():
    im = Image.new("RGBA", (W * S, H * S))
    d = ImageDraw.Draw(im)
    g, soft, ice = GOLD + (255,), GOLD + (120,), ICE + (190,)
    # 顶部徽记与展开的细线
    for s in (1, -1):
        c = W / 2
        line(d, [(c + s * 32, 24 + TOP_Y), (c + s * 80, 24 + TOP_Y)], soft)  # 两角留给达标进度和压力
        diamond(d, c + s * 82, 24 + TOP_Y, 1.8, soft)
        diamond(d, c + s * 32, 24 + TOP_Y, 2.6, g)
    # 时间下方的刻度分隔线
    line(d, [(18, RULE_Y), (W / 2 - 10, RULE_Y)], soft)
    line(d, [(W / 2 + 10, RULE_Y), (W - 18, RULE_Y)], soft)
    diamond(d, W / 2, RULE_Y, 4, g)
    diamond(d, W / 2 - 9, RULE_Y, 1.8, ice)
    diamond(d, W / 2 + 9, RULE_Y, 1.8, ice)
    # 日期 | 热量 | 天气 之间的菱形
    for x in (LAY.date[1], LAY.date[4]):
        diamond(d, x, ROW_Y, 2.4, g)
    # 左侧符文柱与右侧深度刻度
    f0, f1 = FRAME_Y
    line(d, [(24, f0 + 8), (24, f1 - 8)], soft)
    word(d, "左", 10.5, f0 + 15, 0, 20, 11, GOLD + (225,), 1.1)
    word(d, "上左", 58.5 + TOP_X, 12 + TOP_Y, 10, 0, 8.5, GOLD + (205,), .95)
    word(d, "上右", 212.5 + TOP_X, 12 + TOP_Y, 13, 0, 8.5, GOLD + (205,), .95)
    line(d, [(W - 14, f0 + 10), (W - 14, f0 + 190)], ICE + (120,))
    for i in range(19):
        n = 10 if i % 6 == 0 else 5
        line(d, [(W - 14 - n, f0 + 10 + i * 10), (W - 14, f0 + 10 + i * 10)], ice if n == 10 else ICE + (120,))
    # 四角取景框
    for x, sx in ((32, 1), (W - 32, -1)):
        line(d, [(x, f0 + 12), (x, f0), (x + sx * 12, f0)], soft)
        line(d, [(x, f1 - 12), (x, f1), (x + sx * 12, f1)], soft)
    # 底部切角面板
    x0, x1, y0, y1, c = *PANEL, 12
    line(d, [(W / 2 - 24, y0), (x0 + c, y0), (x0, y0 + c), (x0, y1 - 15), (x0 + 15, y1), (x1 - 15, y1), (x1, y1 - 15), (x1, y0 + c), (x1 - c, y0), (W / 2 + 24, y0)], GOLD + (170,))
    for x in COLS:
        line(d, [(x, y0 + 16), (x, y1 - 12)], GOLD + (80,))
        diamond(d, x, (y0 + y1) / 2 + 2, 2, soft)
    word(d, "下", W / 2 - 67.5, y1 + 7, 10, 0, 8.5, GOLD + (205,), .95)
    return place_slots(im.resize((W, H), Image.LANCZOS), GOLD, 210, SLOTS)


def shade(img):
    m = Image.new("L", (1, H))
    for y in range(H):
        top = 180 * min(1, max(0, 1 - (y - ROW_Y - 13) / 45))
        bottom = 195 * min(1, max(0, (y - PANEL[2] + 37) / 38))
        m.putpixel((0, y), round(max(top, bottom)))
    dark = Image.new("RGBA", (W, H), dn.SEA + (0,))
    dark.putalpha(m.resize((W, H)))
    img.alpha_composite(dark)
    # 两侧轻微压暗, 衬托符文与刻度
    side = Image.new("L", (W, 1))
    for x in range(W):
        side.putpixel((x, 0), round(100 * max(0, 1 - min(x, W - 1 - x) / 44)))
    edge = Image.new("RGBA", (W, H), dn.SEA + (0,))
    edge.putalpha(side.resize((W, H)))
    img.alpha_composite(edge)
    return img


def grab(video, fps, start, length):
    """从视频取原始画面, 裁成表盘大小; 已是表盘比例的视频不再裁切。"""
    vf = f"fps={fps},crop=w='min(iw,ih*{W}/{H})':h=ih:x=iw*{CROP_X}-ih*{b.OX / H}:y=0,scale={W}:{H}:flags=lanczos"
    with tempfile.TemporaryDirectory() as t:
        subprocess.run([b.FF, "-v", "error", "-ss", str(start), "-t", str(length), "-i", str(video), "-an", "-vf", vf, str(Path(t) / "%03d.png")], check=True)
        return [Image.open(f).convert("RGB") for f in sorted(Path(t).glob("*.png"))][:round(length * fps)]


def dress(raw, u, deco):
    """给一帧原画加上日光、文字区底色和界面线条; u 为 0~1 的循环相位。四周是水里的雾光, 人物保持通透。"""
    raw = dn.even(raw)
    im = Image.composite(dn.sunbeams(shade(dn.sunlit(raw, u).convert("RGBA")), u), dn.lucid(raw, u), dn.around(dn.FOG)).convert("RGBA")
    im.alpha_composite(deco)
    return im


def loop_raw(video):
    """睁眼循环的原始画面, 末尾已和开头接好。"""
    rate, first = 60, round(dn.START - FADE / dn.RATE - .1, 1)  # 按每秒 60 帧取, 从 first 秒取起
    film = grab(video, rate, first, dn.START + dn.PERIOD + .1 - first)

    def shot(t):  # 原片第 t 秒前后共 SHUTTER 秒的平均画面
        a, z = (t - first - SHUTTER / 2) * rate, (t - first + SHUTTER / 2) * rate
        im, total = film[int(a)], 0
        for i in range(int(a), math.ceil(z)):
            k = min(i + 1, z) - max(i, a)
            total += k
            im = Image.blend(im, film[i], k / total)
        return im
    fr = [shot(dn.START + i / dn.RATE) for i in range(dn.FRAMES)]
    for j in range(FADE):
        i = dn.FRAMES - FADE + j
        fr[i] = Image.blend(fr[i], shot(dn.START + i / dn.RATE - dn.PERIOD), dn.smooth((j + 1) / (FADE + 1)))
    return fr


def frames(raw):
    """返回静态画面和 dn.MOVE 那一块的每一帧; 每帧四边渐变到静态画面, 避免接缝。"""
    deco, (x0, y0, x1, y1) = ornaments(), dn.MOVE
    w, h = x1 - x0, y1 - y0
    across, down = Image.new("L", (w, 1)), Image.new("L", (1, h))
    across.putdata([round(255 * min(1, x / SOFT, (w - 1 - x) / SOFT)) for x in range(w)])
    down.putdata([round(255 * min(1, y / SOFT, (h - 1 - y) / SOFT)) for y in range(h)])
    m = ImageChops.multiply(across.resize((w, h)), down.resize((w, h)))
    still = dress(raw[0], STILL, deco).convert("RGB")
    edge = still.crop(dn.MOVE)
    with ThreadPoolExecutor() as pool:
        return still, list(pool.map(lambda i: Image.composite(dress(raw[i], i / len(raw), deco).convert("RGB").crop(dn.MOVE), edge, m), range(len(raw))))


def sky_icon(kind, size=28):
    """原创天气图标: 鎏金线描 + 冰蓝点缀, 28 网格。"""
    k = size / 28
    im = Image.new("RGBA", (size * S, size * S), GOLD + (0,))
    d = ImageDraw.Draw(im)
    g, i, ink = GOLD + (255,), ICE + (255,), GOLD + (0,)  # ink 为镂空, 白天夜里都不突兀

    def ln(pts, c=g, w=1.7):
        line(d, [(x * k, y * k) for x, y in pts], c, w * k)

    def star(cx, cy, r, inner, n, c, turn=0.0):
        pts = []
        for j in range(2 * n):
            q = r if j % 2 == 0 else inner
            a = math.pi * j / n - math.pi / 2 + turn
            pts.append(((cx + q * math.cos(a)) * k * S, (cy + q * math.sin(a)) * k * S))
        d.polygon(pts, fill=c)

    def ring(cx, cy, r, c=g, w=1.5, fill=None):
        d.ellipse([(cx - r) * k * S, (cy - r) * k * S, (cx + r) * k * S, (cy + r) * k * S], outline=c, width=round(w * k * S), fill=fill)

    def cloud(dy=0):
        # 先画金色外形再内缩镂空, 得到描边云朵; 底部卷浪
        for grow, c in ((0, g), (-1.7, ink)):
            for cx, cy, q in ((8.5, 15.5, 5.5), (15, 11.5, 6.8), (21, 16, 5)):
                q += grow
                d.ellipse([(cx - q) * k * S, (cy + dy - q) * k * S, (cx + q) * k * S, (cy + dy + q) * k * S], fill=c)
            d.rectangle([(8.5) * k * S, (14 - grow) * k * S + dy * k * S, 21 * k * S, (21 + grow) * k * S + dy * k * S], fill=c)
        ln(curve((9, 17 + dy), (13, 12.5 + dy), (16, 17 + dy)), i, 1.4)
    if kind == "sunny":
        star(14, 14, 13, 4.4, 4, g)
        star(14, 14, 9, 4.4, 4, g, math.pi / 4)
        ring(14, 14, 4.6, ink, 1.3, g)
        diamond(d, 14 * k, 14 * k, 2.1 * k, i)
    elif kind == "partly":
        star(20, 8.5, 8, 2.8, 4, g)
        star(20, 8.5, 5.5, 2.8, 4, g, math.pi / 4)
        cloud(4)
    elif kind == "cloudy":
        cloud(0)
        ln([(6, 24.5), (22, 24.5)], i, 1.3)
    elif kind == "rain":
        cloud(-4)
        for x, y in ((8.5, 22), (14.5, 24), (20.5, 22)):
            d.polygon([(x * k * S, (y - 3.6) * k * S), ((x + 1.7) * k * S, (y + .6) * k * S), (x * k * S, (y + 3) * k * S), ((x - 1.7) * k * S, (y + .6) * k * S)], fill=i)
    elif kind == "snow":
        cloud(-4)
        for x, y in ((8.5, 22), (14.5, 24), (20.5, 22)):
            star(x, y, 3.3, 1, 6, i)
    elif kind == "thunder":
        cloud(-4)
        d.polygon([(x * k * S, y * k * S) for x, y in ((16.5, 13.5), (9.5, 21.5), (13.6, 21.5), (11.5, 28), (19.5, 19), (15, 19))], fill=i, outline=ink)
    elif kind == "fog":
        for j, y in enumerate((8, 14, 20)):
            c = i if j == 1 else g
            ln(curve((3, y), (8.5, y - 5), (14, y)) + curve((14, y), (19.5, y + 5), (25, y)), c, 1.8)
        diamond(d, 14 * k, 25.5 * k, 1.8 * k, g)
    return im.resize((size, size), Image.LANCZOS)


# 原创刻线数字与符号, 6x10 网格; 与符文同样由直线、折角和小圆构成
NUMERALS = {
    "0": [("p", (3, 0), (6, 2.6), (6, 7.4), (3, 10), (0, 7.4), (0, 2.6), (3, 0), (6, 2.6))],
    "1": [("p", (.8, 2.4), (3.4, 0), (3.4, 10)), ("p", (1.2, 10), (5.6, 10))],
    "2": [("p", (0, 2.4), (3, 0), (6, 2.4), (6, 3.8), (0, 10), (6, 10))],
    "3": [("p", (0, 0), (6, 0), (2.8, 4.2), (6, 6.4), (6, 7.8), (3, 10), (0, 8))],
    "4": [("p", (4.4, 10), (4.4, 0), (0, 7), (6.2, 7))],
    "5": [("p", (6, 0), (.6, 0), (.6, 4.6), (3.6, 4), (6, 5.8), (6, 7.8), (3, 10), (0, 8.4))],
    "6": [("p", (5, 0), (0, 5.4), (0, 7.8), (3, 10), (6, 7.8), (6, 6.4), (3, 4.4), (0, 6.4))],
    "7": [("p", (0, 0), (6, 0), (2, 10)), ("p", (1.8, 5.2), (5.6, 5.2))],
    "8": [("p", (3, 0), (5.6, 2.3), (0, 7.4), (3, 10), (6, 7.4), (.4, 2.3), (3, 0), (5.6, 2.3))],
    "9": [("p", (1, 10), (6, 4.6), (6, 2.2), (3, 0), (0, 2.2), (0, 3.6), (3, 5.6), (6, 3.6))],
    "-": [("p", (1, 5), (5, 5))],
    "/": [("p", (5, 0), (1, 10))],
    "%": [("p", (5.6, .6), (.4, 9.4)), ("c", 1.2, 2, 1.2), ("c", 4.8, 8, 1.2)],
    "H": [("p", (.6, 0), (.6, 10)), ("p", (5.4, 0), (5.4, 10)), ("p", (.6, 5), (5.4, 5))],
    "°": [("c", 3, 1.5, 1.4)],
    ".": [("d", 3, 8.8, 1.0)],
}


def numeral(ch, cell, height, color, w, wide=1.0, dx=0, dy=0):
    """在 cell 中央绘制一个字形, 所有字形共用同一基线; wide 为横向收窄比例。"""
    im = Image.new("RGBA", (cell[0] * S, cell[1] * S), color + (0,))
    d = ImageDraw.Draw(im)
    k = height / 10
    kx = k * wide
    x0, y0 = cell[0] / 2 - 3 * kx + dx, (cell[1] - height) / 2 + dy
    for kind, *v in NUMERALS[ch]:
        if kind == "p":
            pts = [(x0 + x * kx, y0 + y * k) for x, y in v]
            line(d, pts, color + (255,), w)
            q = w * .5
            for x, y in (pts[0], pts[-1]):  # 菱形收笔, 像刻痕
                diamond(d, x, y, q * 1.25, color + (255,))
        else:
            x, y, q = x0 + v[0] * kx, y0 + v[1] * k, v[2] * k
            if kind == "d":
                diamond(d, x, y, q + .5, color + (255,))
            else:
                d.ellipse([(x - q) * S, (y - q) * S, (x + q) * S, (y + q) * S], outline=color + (255,), width=round(w * S))
    return im.resize(cell, Image.LANCZOS)


def flame(t=0.0, size=22):
    """原创热量图标: 三股火舌此起彼伏, 火星上升; 中轴不动。t 为 0~1 的循环相位。"""
    im = Image.new("RGBA", (size * S, size * S), GOLD + (0,))
    k = size / 22 * S
    a = math.tau * t

    def tongue(cx, base, half, tip, color):
        """水滴形火舌: 圆底、尖顶, 左右对称。"""
        layer = Image.new("RGBA", im.size, color + (0,))
        mid = base - half
        left = curve((cx - half, mid), (cx - half * .75, (mid + tip) / 2), (cx, tip))
        right = curve((cx, tip), (cx + half * .75, (mid + tip) / 2), (cx + half, mid))
        bottom = [(cx + half * math.cos(q), mid + half * math.sin(q)) for q in (math.pi * j / 20 for j in range(21))]
        ImageDraw.Draw(layer).polygon([(x * k, y * k) for x, y in left + right + bottom], fill=color + (255,))
        im.alpha_composite(layer)
    outer = (236, 172, 92)
    tongue(6.6, 19.6, 3.6, 8.6 + 2.4 * math.sin(a + .6) + .9 * math.sin(3 * a), outer)
    tongue(15.4, 19.6, 3.6, 8.2 + 2.4 * math.sin(a + 3.5) + .9 * math.sin(3 * a + 2), outer)
    tongue(11, 21, 6.4, 3.4 + 1.7 * math.sin(2 * a) + .8 * math.sin(3 * a + 1), GOLD)
    tongue(11, 20.2, 3.7, 10.6 + 1.5 * math.sin(2 * a + 2.2), (8, 14, 26))
    tongue(11, 19.4, 2.3, 13 + 1.2 * math.sin(2 * a + 2.8), ICE)
    for x, shift in ((7.4, .1), (14.4, .6)):  # 火星
        u = (t + shift) % 1
        dot = Image.new("RGBA", im.size, GOLD + (0,))
        y, q = 8 - 7.5 * u, 1.15 * (1 - .5 * u)
        ImageDraw.Draw(dot).polygon([(x * k, (y - q) * k), ((x + q) * k, y * k), (x * k, (y + q) * k), ((x - q) * k, y * k)], fill=GOLD + (round(255 * math.sin(math.pi * u)),))
        im.alpha_composite(dot)
    return im.resize((size, size), Image.LANCZOS)


def level(steps, v):
    return [k for start, k in steps if v >= start][-1]


def goal(v, size=25):
    """达标进度 0~100: 外圈按进度填满, 中心星芒随进度变大; 达标后转为鎏金并加四颗小星。"""
    im = Image.new("RGBA", (size * S, size * S), ICE + (0,))
    d = ImageDraw.Draw(im)
    c, box, done = size / 2, [2.4 * S, 2.4 * S, (size - 2.4) * S, (size - 2.4) * S], v >= 100
    color = GOLD if done else ICE
    d.arc(box, 0, 360, fill=ICE + (70,), width=round(2.2 * S))
    if v:
        d.arc(box, -90, -90 + 3.6 * v, fill=color + (255,), width=round(2.2 * S))
        glint(im, c, c, 3 + 4.2 * v / 100, color)
    if done:
        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            glint(im, c + x * 4.6, c + y * 4.6, 1.7, IVORY)
    return im.resize((size, size), Image.LANCZOS)


def tide(k, size=25):
    """压力: 圆窗中的海面, 压力越大浪越高越尖; 0 = 无数据。"""
    im = Image.new("RGBA", (size * S, size * S), ICE + (0,))
    q = size / 25 * S
    color = {0: ICE, 1: ICE, 2: (176, 214, 206), 3: GOLD, 4: CORAL}[k]
    sea = Image.new("RGBA", im.size, color + (0,))
    d = ImageDraw.Draw(sea)
    if k:
        amp, waves, base, sharp = {1: (.7, 1, 15.5, 1), 2: (1.7, 1.5, 14.5, 1), 3: (3.2, 2, 13.5, 1.5), 4: (5.2, 2.5, 12.5, 2.2)}[k]
        top = []
        for i in range(101):
            t = i / 100
            v = (math.sin(t * waves * math.tau - math.pi / 2) + 1) / 2
            top.append((2 + 21 * t, base + amp - 2 * amp * v ** sharp))
        d.polygon([(x * q, y * q) for x, y in top + [(23, 25), (2, 25)]], fill=color + (255,))
        d.line([(x * q, (y + 4.6) * q) for x, y in top], fill=(8, 14, 26, 255), width=round(1.3 * q))
    m = Image.new("L", im.size)
    ImageDraw.Draw(m).ellipse([3.6 * q, 3.6 * q, 21.4 * q, 21.4 * q], fill=255)
    im.paste(sea, (0, 0), m)
    ImageDraw.Draw(im).ellipse([2 * q, 2 * q, 23 * q, 23 * q], outline=color + (255 if k else 130,), width=round(1.3 * q))
    return im.resize((size, size), Image.LANCZOS)


def battery(v, size=25):
    """电量图标: 格子随电量变长, 不超过 20 % 时变红。"""
    color, k = (CORAL if v <= 20 else ICE) + (255,), S
    im = Image.new("RGBA", (32 * k, 32 * k), color[:3] + (0,))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([3 * k, 9 * k, 26 * k, 23 * k], 3 * k, outline=color, width=round(2.4 * k))
    d.rectangle([27.5 * k, 13 * k, 30 * k, 19 * k], fill=color)
    d.rectangle([7 * k, 13 * k, (7 + 15 * max(v, 6) / 100) * k, 19 * k], fill=color)
    return im.resize((size, size), Image.LANCZOS)


def second_hand(s):
    """潜深秒针: 金色菱形每分钟从刻度顶端沉到底端, 经过的一段亮起。左上角对应屏幕的 (W - 30, FRAME_Y[0])。"""
    im = Image.new("RGBA", (24 * S, 200 * S), ICE + (0,))
    d, y = ImageDraw.Draw(im), 10 + 180 * s / 60
    line(d, [(16, 10), (16, y)], ICE + (255,), 1.8)
    line(d, [(3, y), (16, y)], GOLD + (255,), 1.3)
    diamond(d, 16, y, 4.5, GOLD + (255,))
    im = im.resize((24, 200), Image.LANCZOS)
    back = Image.new("RGBA", im.size, (4, 18, 34, 0))  # 深色衬底, 白天划过浅色区域时也看得清
    back.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(2)).point(lambda v: min(190, v * 2)))
    back.alpha_composite(im)
    return back


# 数据源 1828 为当日达标进度, 0826 为压力
# (名称, 数据源, 分段, 图标, 图标 x, 数字 x, y, 数字对齐); 左右镜像
BADGES = (("goal", "1828", None, goal, 17 + TOP_X, 44 + TOP_X, 22 + TOP_Y, 0), ("stress", "0826", STRESS_STEPS, tide, 294 + TOP_X, 259 + TOP_X, 22 + TOP_Y, 2),)
# 图标动画每帧的毫秒数各不相同, 免得几个图标总在同一刻重画, 拖慢背景
ICON_MS, ICON_FRAMES = {"calorie": 90, "heart": 100, "steps": 105, "stress": 95, "goal": 115, "weather": 120, "battery": 125, "sleep": 135}, 12


def icon_frames(kind, base):
    """固定图标的循环动画, 首尾衔接。"""
    w, h = base.size
    big = base.resize((w * S, h * S), Image.LANCZOS)
    out = []
    for i in range(ICON_FRAMES):
        t = i / ICON_FRAMES
        wave = math.sin(t * math.tau)
        im = Image.new("RGBA", big.size, base.getpixel((0, 0))[:3] + (0,))
        if kind == "heart":  # 两次搏动后停顿
            k = .86 + .14 * max(math.exp(-((t - .15) / .07) ** 2), .7 * math.exp(-((t - .42) / .07) ** 2))
            q = big.resize((round(w * S * k), round(h * S * k)), Image.LANCZOS)
            im.alpha_composite(q, ((im.width - q.width) // 2, (im.height - q.height) // 2))
        elif kind == "steps":  # 左右脚交替
            cut = round(im.width * 15.5 / 32)
            for box, on in (((0, 0, cut, im.height), wave), ((cut, 0, im.width, im.height), -wave)):
                q = big.crop(box)
                q.putalpha(q.getchannel("A").point(lambda v, on=on: round(v * (.65 + .35 * on))))
                im.alpha_composite(q, (box[0], round(S * (.7 - .7 * on))))
        elif kind == "sleep":  # 月亮不动, 只有小星闪烁
            im.alpha_composite(big)
            glint(im, 19 * w / 25, 7 * w / 25, 3.4 * w / 25 * (.55 + .45 * math.cos(t * math.tau)), IVORY)
        elif kind == "calorie":
            out.append(flame(t, w))
            continue
        out.append(im.resize((w, h), Image.LANCZOS))
    return out


def glint(im, x, y, r, color):
    ImageDraw.Draw(im).polygon([((x + q * math.cos(a)) * S, (y + q * math.sin(a)) * S) for q, a in ((r if j % 2 == 0 else r * .28, math.pi * j / 4) for j in range(8))], fill=color + (255,))


def overlay_frames(kind, size=25):
    """叠在随数据变化的图标上的光效: 达标为闪星, 压力为绕圈流光, 电量为一道光扫过。"""
    out = []
    for i in range(ICON_FRAMES):
        t = i / ICON_FRAMES
        im = Image.new("RGBA", (size * S, size * S), (255, 255, 255, 0))
        d = ImageDraw.Draw(im)
        if kind == "goal":
            glint(im, 20, 5, .4 + 3.6 * max(0, math.sin(t * math.tau)), IVORY)
            glint(im, 5, 20, .3 + 2.4 * max(0, -math.sin(t * math.tau)), IVORY)
        elif kind == "weather":  # 适用于任何天气: 两颗闪星 + 随风飘过的光点
            glint(im, 25, 4, .3 + 2.9 * max(0, math.sin(t * math.tau)), IVORY)
            glint(im, 3.5, 7.5, .3 + 2.3 * max(0, -math.sin(t * math.tau)), ICE)
            for shift, y0, q in ((0, 10, 1.15), (.5, 19, .95)):
                u = (t + shift) % 1
                x, y = 2 + 24 * u, y0 + 1.8 * math.sin(u * math.tau)
                mote = Image.new("RGBA", im.size, (255, 255, 255, 0))
                diamond(ImageDraw.Draw(mote), x, y, q, IVORY + (round(235 * math.sin(math.pi * u)),))
                im.alpha_composite(mote)
        elif kind == "battery":  # 只扫过电池外形以内
            x, m = (-6 + 37 * t) * S, Image.new("L", im.size)
            ImageDraw.Draw(m).polygon([(x, 0), (x + 5 * S, 0), (x + 2 * S, im.height), (x - 3 * S, im.height)], fill=150)
            body = Image.new("L", im.size)
            ImageDraw.Draw(body).rounded_rectangle([size * S * q // 32 for q in (3, 9, 26, 23)], 2 * S, fill=255)
            im.putalpha(ImageChops.multiply(m, body))
        else:
            for j in range(6):
                a = 360 * t - j * 11
                d.arc([2 * S, 2 * S, 23 * S, 23 * S], a - 12, a, fill=(255, 255, 255, 230 - 36 * j), width=round(1.5 * S))
        out.append(im.resize((size, size), Image.LANCZOS))
    return out


def moving_icon(pr, name, base, x, y, animate_it):
    if not animate_it:
        pr.image(f"icon_{name}", base, x, y)
        return
    pr.images(f"anim_[0@{ICON_MS[name]}]_{name}", [(i, f"{i:02d}", f) for i, f in enumerate(icon_frames(name, base))], x, y, 0)


def overlay(pr, name, x, y, size=25):
    pr.images(f"anim_[0@{ICON_MS[name]}]_{name}", [(i, f"{i:02d}", f) for i, f in enumerate(overlay_frames(name, size))], x, y, 0)


def badges(pr, a, moving):
    nums = [a[f"corner_{i}"] for i in range(10)]
    for name, src, steps, draw_icon, x, nx, y, align in BADGES:
        # 0~100 每个数值都写一项, 不依赖固件对缺省区间的处理
        if steps:
            ims = [draw_icon(k) for k in range(5)]
            pairs = [(v, level(steps, v), ims[level(steps, v)]) for v in range(101)]
        else:
            pairs = [(v, f"{v:03d}", draw_icon(v)) for v in range(101)]
        pr.images(f"icon_{name}", pairs, x, y, src)
        if moving:
            overlay(pr, name, x, y)
        pr.number(name, nums, nx, y, src, 3, align, 1)


def digit(ch, color, glow=None, w=4.6):
    im = numeral(ch, (TIME_W, TIME_H), TIME_FONT, color, w * TIME_FONT / 60)
    if not glow:
        return im
    halo = Image.new("RGBA", im.size, glow + (0,))
    halo.putalpha(im.getchannel("A").point(lambda v: v // 2))
    halo = halo.filter(ImageFilter.GaussianBlur(3))
    halo.alpha_composite(im)
    return halo


# 原创刻线星期字, 10x10 网格; 与数字、符文同样由直线、折角和菱形收笔构成
WEEK_STROKES = {
    "一": [((.5, 5), (9.5, 5))],
    "二": [((2, 2), (8, 2)), ((.5, 8.5), (9.5, 8.5))],
    "三": [((1.2, 1), (8.8, 1)), ((2.2, 5), (7.8, 5)), ((.5, 9), (9.5, 9))],
    "四": [((.6, 1), (9.4, 1), (9.4, 9.2), (.6, 9.2), (.6, 1), (9.4, 1)), ((3.8, 1), (3.8, 4), (2.4, 6.4)), ((6.2, 1), (6.2, 5.6), (7.8, 6.4))],
    "五": [((1, .8), (9, .8)), ((4.8, .8), (3.4, 9.2)), ((1.8, 4.6), (7.8, 4.6), (7.3, 9.2)), ((.3, 9.2), (9.7, 9.2))],
    "六": [((5, 0), (5, 1.9)), ((.4, 3.6), (9.6, 3.6)), ((3.6, 5.6), (1, 9.6)), ((6.4, 5.6), (9, 9.6))],
    "日": [((2, .6), (8, .6), (8, 9.4), (2, 9.4), (2, .6), (8, .6)), ((2, 5), (8, 5))],
}


def week_glyph(ch, cell=(22, 28), height=17.5, w=1.9):
    """星期单字, 与数字共用中线。"""
    im = Image.new("RGBA", (cell[0] * S, cell[1] * S), GOLD + (0,))
    d = ImageDraw.Draw(im)
    k = height / 10
    for stroke in WEEK_STROKES[ch]:
        pts = [(cell[0] / 2 + (x - 5) * k, cell[1] / 2 + (y - 5) * k) for x, y in stroke]
        line(d, pts, GOLD + (255,), w)
        for x, y in (pts[0], pts[-1]):
            diamond(d, x, y, w * .62, GOLD + (255,))
    return im.resize(cell, Image.LANCZOS)


def colon(color):
    im = Image.new("RGBA", (COLON_W * S, TIME_H * S), color + (0,))
    d = ImageDraw.Draw(im)
    for y in (TIME_H / 2 - TIME_FONT / 5, TIME_H / 2 + TIME_FONT / 5):
        diamond(d, COLON_W / 2, y, 5, color + (255,))
    return im.resize((COLON_W, TIME_H), Image.LANCZOS)


def assets():
    a = {}
    for i in range(10):
        a[f"time_{i}"] = digit(str(i), IVORY, ICE)
        a[f"aod_{i}"] = digit(str(i), IVORY, w=3.6)  # 息屏: 笔画细一些, 不带光晕
    a["time_colon"] = a["aod_colon"] = colon(GOLD)
    for ch in "0123456789.":  # 日期行与底部面板
        a[f"data_{ch}"] = numeral(ch, NUM_CELL, NUM_H, IVORY, NUM_LINE, NUM_WIDE)
    a["data_-"] = numeral("-", NUM_CELL, NUM_H, IVORY, NUM_LINE, NUM_WIDE, dx=1.5)  # 负号贴近数字
    a["data_/"], a["data_°"] = numeral("/", (10, 28), NUM_H, GOLD, 1.8, NUM_WIDE), numeral("°", (9, 28), NUM_H, GOLD, 1.6)
    unit, low = (196, 190, 174), (NUM_H - 11) / 2  # 单位与数字底边对齐
    pct, h = numeral("%", (12, 28), 11, unit, 1.35, dy=low), numeral("H", (10, 28), 11, unit, 1.5, dy=low)
    for key, dx in (("near", 0), ("far", NUM_CELL[0])):  # 睡眠满 10 小时后数字多一位, 单位随之右移
        a[f"unit_{key}"] = Image.new("RGBA", (NUM_CELL[0] + 10, 28), unit + (0,))
        a[f"unit_{key}"].alpha_composite(h, (dx, 0))
    for n, dx in enumerate((0, NUM_CELL[0] // 2, NUM_CELL[0]), 1):  # 电量 1、2、3 位数时百分号随之移动, 整组始终居中
        a[f"percent_{n}"] = Image.new("RGBA", (NUM_CELL[0] + 12, 28), unit + (0,))
        a[f"percent_{n}"].alpha_composite(pct, (dx, 0))
    a["icon_calorie"] = flame(size=24)
    for ch in "0123456789":  # 左右上角
        a[f"corner_{ch}"] = numeral(ch, (11, 25), 14.5, IVORY, 1.9, .88)
    for i, ch in enumerate(b.WEEK, 1):
        a[f"week_{i}"] = week_glyph(ch)
    for i, k in enumerate(b.WEATHER):
        a[f"weather_{i}_{k}"] = sky_icon(k)
    for k in ("sleep", "steps", "heart"):
        a[f"icon_{k}"] = b.icon(k, 25, ICE)
    return a


def clock(pr, a, pre, y):
    x = (W - TIME_W * 4 - COLON_W) / 2
    digits = [a[f"{pre}_{i}"] for i in range(10)]
    right = 2 * TIME_W + COLON_W
    for name, dx, src in (("hh", 0, "1000911"), ("hl", TIME_W, "0911"), ("mh", right, "1211"), ("ml", right + TIME_W, "1111")):
        pr.number(f"{pre}_{name}", digits, x + dx, y, src)
    pr.image(f"{pre}_colon", a[f"{pre}_colon"], x + 2 * TIME_W, y)


def date(pr, a, pre, x, y):
    """月/日 + 单字星期, 总宽 91, x 为左边缘。"""
    nums = [a[f"data_{i}"] for i in range(10)]
    for name, dx, src in (("monh", 0, "1212"), ("monl", 14, "1112"), ("dayh", 38, "1001912"), ("dayl", 52, "1912")):
        pr.number(f"{pre}_{name}", nums, x + dx, y, src)
    pr.image(f"{pre}_slash", a["data_/"], x + 28, y)
    pr.images(f"{pre}_week", [(i, i, a[f"week_{i or 7}"]) for i in range(7)], x + 69, y, "2012")


class Dim(b.Project):
    """息屏用的工程: 图片统一压暗。"""
    def img(self, name, im):
        if name != "preview":
            red, green, blue, alpha = im.convert("RGBA").split()
            im = Image.merge("RGBA", [c.point(lambda v: v * AOD_LIGHT) for c in (red, green, blue)] + [alpha])
        return super().img(name, im)


def upper(pr, a, digits, pre, moving):
    """徽记、时间、日期行和左右上角。亮屏与息屏位置完全相同, 抬腕时不会跳。"""
    manta(pr, "top", moving)
    clock(pr, a, digits, TIME_Y)
    data, y = [a[f"data_{i}"] for i in range(10)], ROW_Y - NUM_CELL[1] // 2
    x = LAY.date
    date(pr, a, pre, x[0], y)
    moving_icon(pr, "calorie", a["icon_calorie"], x[2], ROW_Y - 12, moving)
    pr.number("calorie", data, x[3], y, "0823", 4, 1, 1)
    codes = sorted((c, k) for k, cs in b.CODES.items() for c in cs)
    pr.images("weather", [(c, k, a[f"weather_{k}_{b.WEATHER[k]}"]) for c, k in codes], x[5], ROW_Y - 14, "3031")
    if moving:
        overlay(pr, "weather", x[5], ROW_Y - 14, 28)
    pr.number("temp", data + [a["data_-"]], x[6], y, "2031", 3, 2, 1)  # 右对齐, 紧跟度数符号
    pr.image("degree", a["data_°"], x[7], y)
    badges(pr, a, moving)


def night_layer(video, raw, still, eyes=True):
    """脚本层要用的图片: 夜景小块和眼部贴图。raw 为背景循环的原画, still 为白天的静态画面。"""
    deco = ornaments()
    tiles = {f"n{i:02d}": t for i, (_, t) in enumerate(dn.night_tiles(raw[0], still, deco))}
    if not eyes:  # 脚本开头要载入 e000.png, 放一张全透明的
        return {**tiles, "e000": Image.new("RGBA", (2, 2))}
    patches = dn.eye_patches(raw, grab(video, *dn.SOURCE), grab(video, *dn.LIDS), lambda f, u: dress(f, u, deco))
    return {**tiles, **{f"e{i:03d}": p for i, p in enumerate(patches)}}


def make(a, still, fr, night, folder, name, title, test=False, eyes=True):
    pr = b.Project(folder, name, title)
    for i, box in enumerate(dn.outside()):
        pr.image(f"bg{i:02d}", still.crop(box), *box[:2])
    pr.images(BACKGROUND, [(i, f"{i:03d}", f) for i, f in enumerate(fr)], *dn.MOVE[:2], 0)
    pr.script(dn.script(test, eyes), night)
    pr.images("second", [(s, f"{s:02d}", second_hand(s)) for s in range(60)], W - 30, FRAME_Y[0], "1811")
    manta(pr, "panel", True)
    upper(pr, a, "time", "d", True)
    data, y = [a[f"data_{i}"] for i in range(10)], PANEL[2] + 7
    sleep, steps, heart, power = LAY.centers
    for k, cx in (("sleep", sleep), ("steps", steps), ("heart", heart)):
        moving_icon(pr, k, a[f"icon_{k}"], cx - 12.5, y, True)
    pr.images("icon_battery", [(v, f"{v:03d}", battery(v)) for v in range(101)], power - 12.5, y, "0841")
    overlay(pr, "battery", power - 12.5, y)
    y = PANEL[3] - 37
    # 位数 20 = 固件的小数模式, 共 12 张图: 0~9, 负号位, 小数点 (见 Mi-Create issue #9 所附样例); 只能左对齐
    pr.number("sleep", data + [a["data_0"], a["data_."]], sleep - 26.5, y, "0828", 20, 0, 1)
    pr.images("sleep_unit", [(v, "far" if v >= 10 else "near", a["unit_far" if v >= 10 else "unit_near"]) for v in range(25)], sleep + 16.5, y, "0828")
    pr.number("steps", data, steps - 35.5, y, "0821", 5, 1, 1)
    pr.number("heart", data, heart - 21.5, y, "0822", 3, 1, 1)
    pr.number("battery", data, power - 27.5, y, "0841", 3, 1, 1)
    pr.images("percent", [(v, str(len(str(v))), a[f"percent_{len(str(v))}"]) for v in range(101)], power + 1.5, y, "0841")
    aod = Dim(folder / "AOD", "AOD", title)
    aod.image("aod_lines", ornaments().crop((0, 0, W, FRAME_Y[0] - 4)), 0, 0)
    upper(aod, a, "aod", "ad", False)
    path = pr.write(Image.new("RGB", b.PREVIEW))
    aod_path = aod.write(Image.new("RGB", b.PREVIEW))
    for project, q in ((pr, path), (aod, aod_path)):  # 用真实坐标渲染预览图
        project.img("preview", draw(q, 3000, DAY).resize(b.PREVIEW, Image.LANCZOS))
    return path


# 日出 7:20, 日落 16:40; 时间取白天、日落和夜里各一例
SAMPLE = {"20009031": 7, "20009831": 20, "30009031": 16, "30009831": 40, "1811": 20, "1000911": 2, "0911": 1, "1211": 3, "1111": 8, "1828": 72, "1212": 1, "1112": 2, "1001912": 2, "1912": 4, "2012": 4, "3031": 1, "2031": -3, "0828": 7.4, "0821": 8642, "0822": 72, "0823": 326, "0826": 24, "0841": 85}
DAY = {**SAMPLE, "1000911": 1, "0911": 0, "1211": 0, "1111": 8}
DUSK = {**SAMPLE, "1000911": 1, "0911": 6, "1211": 4, "1111": 0}
EXTREME = {**DAY, "1828": 100, "0826": 100, "0823": 1280, "0828": 10.5, "3031": 4, "2031": -12, "0821": 12642, "0822": 108, "0841": 100}


def draw(proj, ms=0, values=SAMPLE):
    """按工程文件中的坐标还原进入表盘后第 ms 毫秒的画面; ms 为负表示还没抬腕, 画息屏。"""
    if ms < 0:
        proj = proj.parent / "AOD" / "AOD.fprj"
    im, folder = Image.new("RGBA", (W, H), (0, 0, 0, 255)), proj.parent / "images"
    for w in ET.parse(proj).getroot().iter("Widget"):
        g = w.get
        x, y = int(g("X")), int(g("Y"))
        if g("Shape") == "34":
            t = [values[k] for k in ("1000911", "0911", "1211", "1111")]
            sun = [values[h] * 60 + values[m] for h, m in (("20009031", "20009831"), ("30009031", "30009831"))]
            dn.layer(im, proj.parent / "app" / "lua", ms, (t[0] * 10 + t[1]) * 60 + t[2] * 10 + t[3], *sun)
        elif g("Shape") == "30":
            im.alpha_composite(Image.open(folder / g("Bitmap")).convert("RGBA"), (x, y))
        elif g("Shape") == "31":
            m = dict(re.match(r"\((\d+)\):(.*)", t).groups() for t in g("BitmapList").split("|"))
            if "anim" in g("Name"):
                i = (dn.beat(ms) if g("Name") == BACKGROUND else ms // int(re.search(r"@(\d+)", g("Name"))[1])) % len(m)
            elif g("Index_Src") == "1811":
                i = (values["1811"] + ms // 1000) % 60
            else:
                i = int(values[g("Index_Src")])
            im.alpha_composite(Image.open(folder / m[str(i)]).convert("RGBA"), (x, y))
        else:
            if g("Digits") in ("20", "30"):  # 小数模式, 数据单位为小时
                files, text = g("BitmapList").split("|"), f"{values[g('Value_Src')]:.1f}"
                for i, c in enumerate(text):
                    d = Image.open(folder / files[11 if c == "." else int(c)]).convert("RGBA")
                    im.alpha_composite(d, (x + i * d.width, y))
                continue
            files, n = g("BitmapList").split("|"), int(g("Digits"))
            s = [10 if c == "-" else int(c) for c in str(int(values[g("Value_Src")]))]
            assert len(s) <= n, g("Name")
            pad = [0, (n - len(s)) / 2, n - len(s)][int(g("Alignment"))]
            for i, c in enumerate(s):
                d = Image.open(folder / files[c]).convert("RGBA")
                im.alpha_composite(d, (round(x + (pad + i) * d.width), y))
    return im.convert("RGB")


def rle(src):
    """固件的字节 RLE: 标志 <0x80 重复下一字节, >=0x80 原样拷贝低 7 位个字节。"""
    out, pos = bytearray(), 0

    def literal(end):
        for k in range(pos, end, 127):
            part = src[k:min(end, k + 127)]
            out.append(0x80 | len(part))
            out.extend(part)
    for m in re.finditer(rb"(.)\1{2,126}", src, re.S):
        literal(m.start())
        out += bytes((m.end() - m.start(), src[m.start()]))
        pos = m.end()
    literal(len(src))
    return bytes(out)


def unrle(data, at):
    """解开 at 处一段压缩数据: 4 字节标记, 4 字节 (长度 << 4 | 单元字节数), 然后是压缩内容。"""
    head = struct.unpack_from("<I", data, at + 4)[0]
    size, unit, pos, out = head >> 4, head & 15, at + 8, bytearray()
    while len(out) < size:
        n = data[pos]
        if n & 0x80:
            out += data[pos + 1:pos + 1 + (n & 127) * unit]
            pos += 1 + (n & 127) * unit
        else:
            out += data[pos + 1:pos + 1 + unit] * n
            pos += 1 + unit
    return bytes(out[:size])


def pack_background(data, images):
    """把背景动画换成 8 位索引色 + RLE 存法, 并修正后续偏移。10 Pro 的原厂表盘、9 Pro 和 Watch 5 / 6 的一些公开表盘都用这种存法。"""
    w, h = images[0].size
    pick = images[::max(1, len(images) // 12)]
    sheet = Image.new("RGB", (w, h * len(pick)))
    for i, im in enumerate(pick):
        sheet.paste(im, (0, h * i))
    pal = sheet.quantize(255, Image.Quantize.MEDIANCUT, kmeans=2)  # 全部帧共用调色板, 避免颜色闪动
    rgb = (pal.getpalette()[:765] + [0] * 765)[:765] + [0, 0, 0]
    table = b"".join(bytes((rgb[i + 2], rgb[i + 1], rgb[i], 255)) for i in range(0, 768, 3))
    subs = [b"\xe0\x21\xa5\x5a" + struct.pack("<I", (w * h + 1024) << 4 | 1) + rle(table + im.quantize(palette=pal, dither=Image.Dither.NONE).tobytes()) for im in images]
    block = struct.pack("<4BHHI", 0x10, len(subs), 4, 0, w, h, sum(map(len, subs))) + struct.pack(f"<{len(subs)}I", *map(len, subs)) + b"".join(subs)
    tables = [struct.unpack_from("<II", data, 168 + 88 * e + 8 + 8 * k) for e in range(2) for k in range(10)]
    rows = {o + 16 * i for n, o in tables for i in range(n)}
    at = next(r for r in rows if data[r + 3] == 3 and struct.unpack_from("<HH", data, struct.unpack_from("<I", data, r + 8)[0] + 4) == (w, h))
    off, size = struct.unpack_from("<II", data, at + 8)
    assert data[off:off + 2] == bytes((0, len(images)))
    delta = len(block) - size
    for p in [r + 8 for r in rows] + [32, 172]:  # 所有绝对偏移
        v = struct.unpack_from("<I", data, p)[0]
        if v > off:
            struct.pack_into("<I", data, p, v + delta)
    struct.pack_into("<I", data, at + 12, len(block))
    data[off:off + size] = block
    return data


def compile_face(tool, proj, name, fid):
    """调用 EasyFace 的编译器, 再写入表盘 ID 和版本号。"""
    out = proj.parent / "output"
    r = subprocess.run([str(tool / "Compiler.exe"), "-b", str(proj), str(out), f"{name}.face", b.BUILD_ID], cwd=tool, capture_output=True, timeout=110)
    log = (r.stdout + r.stderr).decode("utf-8", "replace")
    if "No Errors" not in log:
        raise SystemExit("编译失败:\n" + log)
    data = bytearray((out / f"{name}.face").read_bytes())
    assert data[:4] == b"\x5a\xa5\x34\x12" and data[40:49].isdigit() and not any(data[49:52]), "文件头与预期不符"
    data[40:52] = fid.encode()  # 编译器写入的是固定 ID
    struct.pack_into("<I", data, 4, VERSION[0] << 16 | VERSION[1] << 8 | VERSION[2])
    return data


def scenes():
    """三段预览: 名称 -> [(毫秒, 数值), ...], 每秒 dn.RATE 帧。"""
    lift = [round(i * 1000 / dn.RATE) for i in range(-9, dn.FRAMES)]  # 先看半秒息屏, 再抬腕
    sunset = []
    for i in range(2 * dn.FRAMES):  # 两遍循环里走完 80 分钟, 日落正好在第二遍开头
        t = 16 * 60 + i * 40 // dn.FRAMES
        sunset.append((round(i * 1000 / dn.RATE), {**DAY, "0911": t // 60 % 10, "1211": t % 60 // 10, "1111": t % 10}))
    return {"白天": [(ms, DAY) for ms in lift], "日落": sunset, "晚上": [(ms, {**SAMPLE, "0841": 18}) for ms in lift]}


def render(job):
    """在子进程里画一批预览帧。"""
    proj, items = job
    read = Image.open
    Image.open = functools.lru_cache(None)(lambda p: read(p).convert("RGBA"))  # 同一张图只读一次
    for path, ms, values in items:
        b.on_device(draw(proj, ms, values)).save(path, compress_level=1)


def preview(proj, done):
    """导出白天、日落、晚上三段动态预览 (GIF 与 MP4)。"""
    gif = "split[a][b];[a]palettegen=max_colors=255:stats_mode=full[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"
    with tempfile.TemporaryDirectory() as t:
        items, cmds = [], []
        for name, shots in scenes().items():
            folder = Path(t) / name
            folder.mkdir()
            items += [(folder / f"{i:03d}.png", *shot) for i, shot in enumerate(shots)]
            cmd = [b.FF, "-v", "error", "-y", "-framerate", str(dn.RATE), "-i", str(folder / "%03d.png")]
            cmds += [[*cmd, "-filter_complex", gif, "-loop", "0", str(done / f"{name}.gif")], [*cmd, "-pix_fmt", "yuv420p", "-crf", "16", str(done / f"{name}.mp4")]]
        with ProcessPoolExecutor(8) as pool:
            list(pool.map(render, [(proj, items[k::32]) for k in range(32)]))
        jobs = [subprocess.Popen(c) for c in cmds]
        assert not any([j.wait() for j in jobs]), "预览编码失败"


def options():
    p = argparse.ArgumentParser(description="「深渊圣咏」表盘生成器")
    p.add_argument("--device", choices=b.DEVICES, default=b.MODEL, help="型号, 默认 band10pro (小米手环 10 Pro)")
    p.add_argument("video", type=Path, nargs="?", default=b.ROOT / "media" / ("clementia.mp4" if b.LAYOUT is b.BAND else "clementia_watch.mp4"), help="背景视频 (16:9 或与屏幕同比例, 至少 10 秒), 不填则用 media 里的那段")
    p.add_argument("--compiler", type=Path, help="EasyFace 所在目录, 内有 Compiler.exe 和 DeviceInfo.db; 不填则只出预览")
    p.add_argument("--id", default=FACE_ID, help="表盘 ID, 9798 开头的 12 位数字")
    p.add_argument("--no-eyes", action="store_true", help="夜里不处理眼睛; 换成别的视频时要加上")
    p.add_argument("--speed-test", action="store_true", help="生成测速表盘, 显示手环每秒实际能播几帧")
    o = p.parse_args()
    if not o.video.is_file():
        p.error(f"找不到视频: {o.video}")
    if not re.fullmatch(r"9798\d{8}", o.id):
        p.error("--id 必须是 9798 开头的 12 位数字")
    if o.compiler and not (o.compiler / "Compiler.exe").is_file():
        p.error(f"{o.compiler} 里没有 Compiler.exe")
    if o.speed_test and not o.compiler:
        p.error("测速表盘只能在手环上用, 需要 --compiler")
    return o


def main():
    o = options()
    test, eyes = o.speed_test, not o.no_eyes
    name, title, fid = (NAME + "_speed_test", TITLE + " Speed Test", o.id[:-2] + "99") if test else (NAME, TITLE, o.id)
    if b.MODEL != "band10pro":  # 10 Pro 沿用原来的名字
        name += "_" + b.MODEL
    folder, done = b.OUT / "project" / name, b.OUT / name
    done.mkdir(parents=True, exist_ok=True)
    if folder.exists():
        shutil.rmtree(folder)
    raw = loop_raw(o.video)
    still, fr = frames(raw)
    if test:
        fr = [dn.test_mark(f, i) for i, f in enumerate(fr)]
    proj = make(assets(), still, fr, night_layer(o.video, raw, still, eyes), folder, name, title, test, eyes)
    with ThreadPoolExecutor() as pool:  # 编译和预览互不依赖, 同时进行
        face = o.compiler and pool.submit(compile_face, o.compiler.resolve(), proj, name, fid)
        if not test:
            preview(proj, done)
    if face:
        save_face(face.result(), fr, folder, done / f"{name}.face")
    if not test:
        shots = [draw(proj, 3000, DAY), draw(proj, 3000, DUSK), draw(proj, 1200), draw(proj, 1700, EXTREME), draw(proj, -1)]
        sheet = Image.new("RGB", ((W + 40) * len(shots), H + 40))
        for i, im in enumerate(shots):
            sheet.paste(b.on_device(im), ((W + 40) * i, 0))
        sheet.save(done / "效果图.png")
    print("输出在", done)


def save_face(data, fr, folder, path):
    """压缩背景动画后写出表盘, 并核对其余图片和脚本是否原样写入。"""
    data = pack_background(data, fr)
    path.write_bytes(data)
    # 10 Pro 的图片原样存放; 其他型号由编译器压缩过, 解开再比
    packed = b.MODEL != "band10pro" and {unrle(data, m.start()) for m in re.finditer(rb"\xe0\x21\xa5\x5a", data)}
    ims = [f for p in (folder, folder / "AOD") for f in sorted((p / "images").glob("*.png")) if f.stem != "preview" and not re.fullmatch(r"anim_0_\d+_\d+", f.stem)]
    hit = 0
    for f in ims:
        red, green, blue, alpha = Image.open(f).convert("RGBA").split()
        raw = Image.merge("RGBA", (blue, green, red, alpha)).tobytes()
        hit += raw in (packed or data)
    lua = sorted((folder / "app" / "lua").iterdir())
    print(f"{path.name}: {len(fr)} 帧, {len(data) / 1e6:.2f} MB, 图片写入 {hit}/{len(ims)}, 脚本层写入 {sum(f.read_bytes() in data for f in lua)}/{len(lua)}")


if __name__ == "__main__":
    main()
