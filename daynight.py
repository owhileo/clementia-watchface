"""昼夜: 白天是水面下的日光; 夜里四周沉到黑, 只有人物发亮。按当地日出日落时间慢慢过渡。

会动的人物昼夜共用同一套画面, 日光直接画在里面。夜里由表盘脚本 main.lua 把四周盖上另外调色的夜景, 并在眼睛上贴小图:
普通组件不能按日出日落切换, 也不能按时间换动画。
"""
import functools
import math
import random
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps
import common as b

W, H, K, OX = b.W, b.H, b.K, b.OX  # 以下坐标都按手环的 336x480 书写, 见 b.px、b.py、b.box
SEA = (10, 46, 78)              # 白天文字区的底色: 海水蓝
LIFT, BEAM, SPOT = .76, .62, .60  # 日光: 提亮的伽马值, 光束强度, 焦散光斑强度
SUN = (40, -150)                # 光源在屏幕左上方外面
# 光束: 角度 (0 为正下方, 正数偏右), 半宽, 强度, 每个循环起伏几次, 相位
BEAMS = [(-9, 2.6, .5, 1, .4), (2, 3.4, .95, 1, 2.2), (12, 2.0, .55, 2, 4.0), (20, 3.8, 1.0, 1, 5.1), (30, 2.2, .6, 2, 1.1), (38, 3.4, .8, 1, 3.2), (49, 2.4, .45, 1, .2)]
# 昼夜过渡: 日出和日落前后各 RAMP 分钟; 拿不到天气数据时按 DEFAULT 的日出、日落 (分钟)
RAMP, DEFAULT = 30, (6 * 60 + 30, 18 * 60 + 30)
# 会动的只有头发、脸和花饰这一块 (左, 上, 右, 下), 其余画面不动。手环每换一帧就要重画这一块里的所有图层,
# 所以这一块尽量小, 下面不垫底图, 夜里也只盖住边缘
MOVE = b.box((26, 152, 250, 362))
MOVE = (MOVE[0], b.LAYOUT.move_top, *MOVE[2:])
# 每项为 (左, 上, 右, 下) 的方框和向外过渡的距离。FOG: 白天框内是通透的人物, 向外渐渐变成水里的雾光。
# FREE: 夜里框内完全不遮, 人物保持白天的亮度; 向外渐渐换成沉到黑的夜景
FOG = (46, 172, 250, 348), (44, 34, 90, 30)
FREE = (62, 184, 250, 334), (40, 34, 74, 30)


def column(f):
    """只随高度变化的蒙版, f(y) 取 0~1。"""
    m = Image.new("L", (1, H))
    for y in range(H):
        m.putpixel((0, y), round(255 * min(1, max(0, f(y / K)))))
    return m.resize((W, H))


def tint(m, color, k):
    return Image.merge("RGB", [m.point(lambda v, c=c: v * c * k / 255) for c in color])


@functools.cache
def noise(seed, cell):
    """两倍大小、可以无缝平铺的柔和噪声。"""
    r, nx, ny = random.Random(seed), round(W / cell / K), round(H / cell / K)
    g = Image.new("L", (nx, ny))
    g.putdata([r.randrange(256) for _ in range(nx * ny)])
    big = Image.new("L", (nx * 3, ny * 3))
    for i in range(9):
        big.paste(g, (i % 3 * nx, i // 3 * ny))
    return big.resize((W * 6, H * 6), Image.BICUBIC).crop((W * 2, H * 2, W * 4, H * 4))


@functools.cache
def beam(angle, half):
    m = Image.new("L", (W * 2, H * 2))
    ends = [math.radians(angle + s * half) for s in (-1, 1)]
    pts = [SUN] + [(SUN[0] + 900 * math.sin(a), SUN[1] + 900 * math.cos(a)) for a in ends]
    ImageDraw.Draw(m).polygon([(b.px(x) * 2, b.py(y) * 2) for x, y in pts], fill=255)
    m = m.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(5 * K))
    return ImageChops.multiply(m, column(lambda y: .3 + .7 * y / 150 if y < 150 else 1 - .75 * (y - 150) / 330))


def beams(u):
    """相位 u (0~1) 时的光束, 首尾衔接。"""
    s = Image.new("L", (W, H))
    for angle, half, k, n, p in BEAMS:
        g = k * (.7 + .3 * math.sin(math.tau * n * u + p))
        s = ImageChops.add(s, beam(angle, half).point(lambda v, g=g: v * g))
    return s


def caustic(u):
    """焦散光斑: 两层噪声相交处发亮, 时聚时散; 只落在人物一带。"""
    def drift(seed, cell, r, p):
        return ImageChops.offset(noise(seed, cell), round(2 * r * K * math.cos(math.tau * u + p)), round(2 * r * K * math.sin(math.tau * u + p)))
    line = ImageChops.difference(drift(3, 46, 15, 0), drift(8, 40, 15, 2.1)).point([round(255 * max(0, 1 - v / 75) ** 1.7) for v in range(256)])
    patch = ImageChops.add(drift(21, 64, 20, 4), drift(5, 70, 20, 1), 2).point([round(255 * min(1, max(0, (v - 95) / 80))) for v in range(256)])
    m = ImageChops.multiply(line, patch).resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.1 * K))
    return ImageChops.multiply(m, column(lambda y: (y - 150) / 50 if y < 260 else (395 - y) / 40))


def grid():
    """每个像素的 (y, x), 换算成手环坐标。"""
    return ((y / K, (x - OX) / K) for y in range(H) for x in range(W))


@functools.cache
def pillar():
    m = Image.new("L", (W, H))
    m.putdata([round(255 * max(0, min(1, (x - 45) / 3, (82 - x) / 34, (y - 258) / 24, (384 - y) / 16))) for y, x in grid()])
    return m


def even(raw):
    """抹平原画左侧水中光柱的竖直亮边 (x = 47), 夜里它会像方框的边。"""
    return ImageChops.subtract(raw, tint(pillar(), (4, 11, 18), 1))


def sunlit(im, u):
    """提亮并加上焦散; 光斑随被照物体的明暗起伏。"""
    im = im.convert("RGB").point([round(255 * (v / 255) ** LIFT) for v in range(256)] * 3)
    return ImageChops.add(im, ImageChops.multiply(im, tint(caustic(u), (255, 252, 232), SPOT)))


def sunbeams(im, u):
    return ImageChops.screen(im.convert("RGB"), tint(beams(u), (190, 236, 255), BEAM))


@functools.cache
def hollow():
    """头发左下方那片水: 原画里发灰, 夜里会显出方框, 压暗一些。"""
    m = Image.new("L", (W, H))
    ImageDraw.Draw(m).ellipse(b.box((-6, 282, 84, 386)), fill=255)
    return m.filter(ImageFilter.GaussianBlur(14 * K))


def lucid(im, u):
    """人物用的日光: 亮处同样提亮, 暗处保持深色, 光束只照亮物体、不起雾。白天通透, 夜里也有真正的黑。"""
    im = ImageEnhance.Color(im.convert("RGB")).enhance(1.12)
    im = im.point([round(v + (255 * (v / 255) ** LIFT - v) * smooth(v / 120)) for v in range(256)] * 3)
    im = ImageChops.subtract(im, tint(hollow(), (42, 54, 60), 1))
    light = ImageChops.add(tint(caustic(u), (255, 252, 232), SPOT * 1.1), tint(beams(u), (178, 230, 255), BEAM * .85))
    return ImageChops.screen(im, ImageChops.multiply(im, light)).point([round(v - 9 * smooth((v - 190) / 65)) for v in range(256)] * 3)  # 高光留一点层次


def smooth(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def outside():
    """MOVE 以外切成的小块: 图标每动一下, 手环只需重画它所在的那一块。"""
    x0, y0, x1, y1 = MOVE
    cols, mid = (0, W // 3, W * 2 // 3, W), (y0 + y1) // 2
    rows = (0, y0 // 2), (y0 // 2, y0), (y1, (y1 + H) // 2), ((y1 + H) // 2, H)
    return [(a, t, c, u) for t, u in rows for a, c in zip(cols, cols[1:])] + [(0, y0, x0, y1), (x1, y0, W, mid), (x1, mid, W, y1)]


def rims():
    """MOVE 以内、夜里要盖住的三条边。"""
    x0, y0, x1, y1 = MOVE
    a, t, c, u = b.box(FREE[0])
    assert x0 < a and y0 < t and c >= x1 and u < y1
    return [(x0, y0, x1, t), (x0, t, a, u), (x0, u, x1, y1)]


@functools.cache
def around(frame):
    """蒙版: 方框以内为 0, 向外渐变到 255。frame 为 FOG 或 FREE。"""
    (a, t, c, u), (left, up, right, down) = frame
    m = Image.new("L", (W, H))
    m.putdata([round(255 * smooth(math.hypot(max(0, (a - x) / left, (x - c + 1) / right), max(0, (t - y) / up, (y - u + 1) / down)))) for y, x in grid()])
    return m


def plankton():
    """深海里的几点微光, 避开数字。"""
    s, r = Image.new("RGB", (W * 4, H * 4)), random.Random(11)
    spots = [(r.uniform(x0, x1), r.uniform(y0, y1)) for n, x0, x1, y0, y1 in ((4, 14, 44, 58, 116), (4, 292, 324, 58, 116), (4, 28, 58, 170, 350), (6, 262, 300, 290, 358), (3, 60, 270, 364, 374)) for _ in range(n)]
    for x, y in spots:
        x, y = b.px(x), b.py(y)
        q, k = r.uniform(.5, 1.25), r.uniform(.45, 1)
        ImageDraw.Draw(s).ellipse([(x - q) * 4, (y - q) * 4, (x + q) * 4, (y + q) * 4], fill=tuple(round(c * k) for c in (150, 226, 255)))
    s = s.resize((W, H), Image.LANCZOS)
    return ImageChops.add(s, s.filter(ImageFilter.GaussianBlur(2.4)).point(lambda v: min(255, v * 4)))


def deep_sea(raw, ornaments):
    """夜景: 海水沉到黑, 被月光照到的地方仍然发亮, 边缘带一圈蓝色的微光。raw 为原画。"""
    im = ImageEnhance.Color(raw).enhance(1.2)
    im = im.point([min(255, round(255 * max(0, v - 16) / 239 * k)) for k in (.84, 1.02, 1.18) for v in range(256)])
    # 文字区: 压暗并统一成蓝色, 白色裙摆不抢数字
    a, z = (b.LAYOUT.row + 2) / K, (b.LAYOUT.panel[2] - 37) / K  # 日期行以上、底部面板以下
    text = column(lambda y: 1 - smooth((y - a) / 46) if y < 260 else smooth((y - z) / 34))
    blue = ImageOps.colorize(ImageOps.grayscale(im), (0, 0, 0), (74, 142, 206), mid=(8, 38, 84))
    im = Image.composite(blue.point(lambda v: v * .5), im, text)
    # 光从左上方照下来, 离人物越远越黑
    lit = Image.new("L", (W // 4, H // 4), 34)
    d = ImageDraw.Draw(lit)
    d.ellipse([(b.px(x) if i % 2 == 0 else b.py(x)) / 4 for i, x in enumerate((-8, 128, 268, 384))], fill=255)
    d.polygon([(b.px(x) / 4, b.py(y) / 4) for x, y in ((8, -24), (104, -24), (248, 224), (56, 264))], fill=190)
    im = ImageChops.multiply(im, Image.merge("RGB", [lit.filter(ImageFilter.GaussianBlur(9)).resize((W, H), Image.BICUBIC)] * 3))
    halo = im.point([max(0, v - 90) for v in range(256)] * 3).filter(ImageFilter.GaussianBlur(13))
    im = ImageChops.screen(im, ImageChops.multiply(halo, Image.new("RGB", (W, H), (70, 170, 255))))
    im = ImageChops.screen(im, tint(ImageChops.multiply(beam(9, 6).filter(ImageFilter.GaussianBlur(16)), column(lambda y: 1 - y / 340)), (44, 104, 190), .55))  # 一道很淡的月光
    im = ImageChops.screen(im, plankton())
    im = im.convert("RGBA")
    im.alpha_composite(ornaments)
    return im.convert("RGB")


def night_tiles(raw, day, ornaments):
    """脚本层夜里要盖上的图: [(范围, 图)]。MOVE 以外是不透明的夜景, MOVE 的边上半透明。"""
    sea = deep_sea(even(raw), ornaments)
    full, rim = Image.composite(sea, day.convert("RGB"), around(FREE)).convert("RGBA"), sea.convert("RGBA")
    rim.putalpha(around(FREE))
    return [(box, full.crop(box)) for box in outside()] + [(box, rim.crop(box)) for box in rims()]


def darkness(now, rise, down, ramp=RAMP):
    """夜色深浅 0~1: 日出、日落前后各 ramp 分钟内渐变。参数为当天的分钟数。"""
    if now < (rise + down) / 2:
        return 1 - smooth((now - rise + ramp) / (2 * ramp))
    return smooth((now - down + ramp) / (2 * ramp))


# 夜里的眼睛 ------------------------------------------------------------------
# 头部在视频里不动, 只有头发在摆, 所以每一帧背景都能找到头发位置几乎相同、眼睛状态不同的另一刻, 只借两只眼睛那一小块。
# 夜里全程贴图, 不指望背景自己的眼睛: 就算脚本和背景差了几帧, 也不会突然睁开。
# 原片的头发每 PERIOD 秒摆回同一个姿势, 循环长度必须与它一致, 否则接头处会跳
START, PERIOD = 1.3, 7.65       # 背景循环在视频里的起点和长度 (秒)
# 手环 10 Pro 用测速表盘实测: 白天每秒约 18 帧, 夜里 15 帧。间隔设成 16 到 41 毫秒都一样, 设成 66 毫秒反而掉到 9 至 13 帧。
# 所以间隔取 STEP, 让手环每画完一帧就换下一帧; 画面则按它实际的速度取帧, 动作才和原片一样快 (白天快 6%, 夜里慢 12%)
FRAMES, STEP = 130, 41          # 背景循环的帧数, 换帧间隔 (毫秒)
RATE = FRAMES / PERIOD          # 按原片速度播放时的每秒帧数
LEAD = 8                        # 亮屏后背景动画比脚本早走约 8 帧 (测速表盘上金色方块比蓝色方块领先的距离)
SOURCE = (25, 1.0, 11.2)        # 借用画面的范围: 每秒帧数, 起点, 长度 (秒)
LIDS = (60, 7.155, .3)          # 原片里眼皮落下的一小段: 每秒帧数, 起点, 长度
CLOSE, STEPS = 34, 14           # 进入后第几帧开始合眼, 用几帧合上: 第 2 秒起, 0.8 秒
EVERY = 2                       # 睁着和睡着时每几帧换一张贴图, 合眼时每帧都换
EYE_BOX = b.box((116, 216, 180, 292))
EYES = [(137, 234, 13, 8, 38), (160, 266, 9, 16, -28)]  # 贴图范围: 中心, 半径, 倾角 (度)
CORE = [(137.5, 230.5, 8.5, 4.2, 34), (160.5, 263.5, 8, 10.5, -28)]  # 其中不受头发影响的部分
# 折线: (视频 1.4 秒之后第几个 1/25 秒, 借 SOURCE 里第几帧); 由逐帧比较贴图边缘与背景的差别得出
OPEN = [[(-3, 109), (0, 112), (8, 120), (16, 129), (24, 137), (27, 140)]]
SLEEP = [[(21, 222), (29, 230), (37, 237), (45, 238), (53, 244), (61, 252), (69, 259), (77, 268), (82, 273)],
         [(83, 183), (91, 190), (99, 198), (107, 207), (115, 215), (123, 221), (131, 228), (139, 235), (147, 242), (155, 251), (158, 254)]]
OPENS = CLOSE // EVERY          # 睁眼的贴图张数


def beat(ms):
    """进入表盘后第 ms 毫秒放到第几帧。"""
    return int(ms * RATE / 1000 + .02)


def eye_index(i, first):
    """夜里背景第 i 帧贴哪张眼部图。first: 进入表盘后的第一遍。与 main.lua 的 pick 一致。"""
    if first and i < CLOSE:
        return i // EVERY              # 睁着眼进入
    if first and i < CLOSE + STEPS:
        return OPENS + i - CLOSE       # 慢慢合上
    return OPENS + STEPS + i // EVERY  # 睡着


def borrowed(n, lines):
    """循环第 n 帧该借 SOURCE 里第几帧; None 表示不用借。"""
    i = round((START - 1.4 + n / RATE) * 25)
    for pts in lines:
        for (i0, p0), (i1, p1) in zip(pts, pts[1:]):
            if i0 <= i <= i1:
                return round(p0 + (p1 - p0) * (i - i0) / (i1 - i0))


def eye_mask(eyes, blur):
    x0, y0, x1, y1 = EYE_BOX
    m = Image.new("L", ((x1 - x0) * 4, (y1 - y0) * 4))
    for cx, cy, rx, ry, turn in eyes:
        cx, cy, rx, ry = b.px(cx), b.py(cy), rx * K, ry * K
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        pts = [(rx * math.cos(q), ry * math.sin(q)) for q in (math.tau * j / 60 for j in range(60))]
        ImageDraw.Draw(m).polygon([((cx - x0 + x * c - y * s) * 4, (cy - y0 + x * s + y * c) * 4) for x, y in pts], fill=255)
    return m.resize((x1 - x0, y1 - y0), Image.LANCZOS).filter(ImageFilter.GaussianBlur(blur))


def eye_patches(raw, source, lids, dress):
    """全部眼部贴图, 序号与 eye_index 对应。raw 为背景循环的原画, source 和 lids 为 SOURCE、LIDS 范围内的原画;
    dress(原画, 相位) 加上与背景相同的光线。"""
    m, core = eye_mask(EYES, 1.8), eye_mask(CORE, 1.3)
    assert m.getbbox()[0] > 0 and m.getbbox()[1] > 0 and m.getbbox()[2] < m.width and m.getbbox()[3] < m.height, "贴图范围太小"

    def look(i, lines):  # 折线以外的时候, 背景自己的眼睛就是对的
        p = borrowed(i, lines)
        return raw[i] if p is None else source[p]

    def closing(i):  # 头发取自背景, 眼皮用原片真实的动作, 眼角从睁到闭淡过去
        k = (i - CLOSE + 1) / (STEPS + 1)
        im, a, c, lid = raw[i].copy(), *(f.crop(EYE_BOX) for f in (raw[i], look(i, SLEEP), lids[round(k * (len(lids) - 1))]))
        im.paste(Image.composite(lid, Image.blend(a, c, min(1, max(0, (k - .45) / .4))), core), EYE_BOX[:2])
        return im
    def middle(end):  # 每张贴图取它所管几帧的中间一帧
        return [min(i + EVERY // 2, end - 1) for i in range(0, end, EVERY)]
    jobs = [(i, look(i, OPEN)) for i in middle(CLOSE)] + [(i, closing(i)) for i in range(CLOSE, CLOSE + STEPS)] + [(i, look(i, SLEEP)) for i in middle(FRAMES)]
    out = []
    for i, im in jobs:
        p = dress(im, i / FRAMES).convert("RGB").crop(EYE_BOX)
        p.putalpha(m)
        out.append(p)
    return out


# 脚本层 ----------------------------------------------------------------------
LUA = r'''-- 深渊圣咏的昼夜层: 日落后四周换成深海夜景, 进入时由睁眼到闭眼; 日出后恢复。由 daynight.py 生成。
local lvgl = require("lvgl")
local dataman = require("dataman")

local DIR = SCRIPT_PATH or ""
local FRAMES = @FRAMES@ -- 与背景动画相同
local HIDDEN = lvgl.FLAG.HIDDEN

local function layer(obj) -- 不接触摸, 滑动和长按照常交给手环
    obj:clear_flag(lvgl.FLAG.SCROLLABLE)
    obj:clear_flag(lvgl.FLAG.CLICKABLE)
    obj:add_flag(lvgl.FLAG.EVENT_BUBBLE)
    return obj
end

local root = layer(lvgl.Object(nil, {
    x = 0, y = 0, w = lvgl.HOR_RES(), h = lvgl.VER_RES(),
    bg_color = 0, bg_opa = 0, border_width = 0, outline_width = 0, pad_all = 0, radius = 0,
}))
local eye = layer(root:Image { src = DIR .. "e000.png", x = @EX@, y = @EY@ })
local tiles = {} -- 夜景切成小块: 画面里哪里在动, 就只重画那里的几块
for i, p in ipairs { @TILES@ } do
    tiles[i] = layer(root:Image { src = DIR .. string.format("n%02d.png", i - 1), x = p[1], y = p[2] })
    tiles[i]:add_flag(HIDDEN)
end
eye:add_flag(HIDDEN)

local clock = { hour = 12, minute = 0, is24 = 1, pm = 0 }
local sun = { rh = 0, rm = 0, sh = 0, sm = 0 }
local dark, veil = 0, 0 -- 夜色深浅 0~1; 夜景当前的不透明度
local on, first, frame = true, true, 0
local shown -- 正贴着的眼部图, nil 为没有

-- 夜里背景第 i 帧贴哪张眼部图
local function pick(i)
    if first and i < @CLOSE@ then return i // @EVERY@ end -- 睁着眼进入
    if first and i < @SHUT@ then return i - @CLOSE@ + @OPENS@ end -- 慢慢合上
    return i // @EVERY@ + @ASLEEP@ -- 睡着
end

local function show()
    local n
    if dark >= 0.5 then n = pick(frame) end
    if n == shown then return end
    if n then
        eye:set { src = DIR .. string.format("e%03d.png", n) }
        if not shown then eye:clear_flag(HIDDEN) end
    else
        eye:add_flag(HIDDEN)
    end
    shown = n
end

local function cover()
    local v = math.floor(dark * 255 + 0.5)
    if v == veil then return end
    for _, m in ipairs(tiles) do
        if v == 0 then
            m:add_flag(HIDDEN)
        else
            pcall(function() m:set { img_opa = v } end)
            pcall(function() m:set { image_opa = v } end) -- 新固件的叫法
            if veil == 0 then m:clear_flag(HIDDEN) end
        end
    end
    veil = v
end

local function smooth(x)
    if x < 0 then x = 0 elseif x > 1 then x = 1 end
    return x * x * (3 - 2 * x)
end

-- 日出、日落前后各 @RAMP@ 分钟内渐变
local function sky()
    local h = clock.hour
    if clock.is24 == 0 then h = h % 12 + (clock.pm == 1 and 12 or 0) end
    local now = h * 60 + clock.minute
    local rise, down = sun.rh * 60 + sun.rm, sun.sh * 60 + sun.sm
    if down <= rise then rise, down = @RISE@, @DOWN@ end -- 还没同步到天气
    if now < (rise + down) / 2 then
        dark = 1 - smooth((now - rise + @RAMP@) / @SPAN@)
    else
        dark = smooth((now - down + @RAMP@) / @SPAN@)
    end
end
@TEST@
local function refresh()
    sky()
    if on then
        cover()
        show()
    end
end

local function watch(key, box, name, top)
    local function got(_, v)
        if type(v) ~= "number" or v < 0 or v >= 0x7FFF0000 then return end
        v = v // 256
        if v <= top and box[name] ~= v then
            box[name] = v
            refresh()
        end
    end
    pcall(dataman.subscribe, key, root, got)
end

-- 与背景动画用同样的间隔一帧一帧地数, 不按时间推算: 手环播得慢时两边一起慢
local function step()
    if not on then return end
    frame = frame + 1
    if frame >= FRAMES then
        frame, first = 0, false
    end
    show()
    @STEP@
end
local beat = lvgl.Timer { period = @PERIOD@, cb = step }

local function enter()
    on, first, frame = true, true, @LEAD@
    @ENTER@
    refresh()
    beat:resume()
end

local function leave() -- 先换好下次进入时的画面, 免得亮屏一瞬间闪一下
    on, first, frame = false, true, 0
    beat:pause()
    show()
end

watch("timeHour", clock, "hour", 23)
watch("timeMinute", clock, "minute", 59)
watch("miscIs24H", clock, "is24", 1)
watch("miscIsPM", clock, "pm", 1)
watch("weatherCurrentSunRiseHour", sun, "rh", 23)
watch("weatherCurrentSunRiseMinute", sun, "rm", 59)
watch("weatherCurrentSunSetHour", sun, "sh", 23)
watch("weatherCurrentSunSetMinute", sun, "sm", 59)
enter()

function pageOnResume() enter() end
function pageOnPause() leave() end
function ScreenStateChangedCB(pre, now, reason)
    if pre ~= "ON" and now == "ON" then enter() elseif pre == "ON" and now ~= "ON" then leave() end
end
'''


# 测速版: 夜里、白天各测 3 秒, 数出不同间隔的定时器每秒实际走几次; 中途灭屏就在下次抬腕时接着测没测完的那一项。
# 文字第一行是间隔 (毫秒), N 为夜里, D 为白天。金色方块画在背景动画里, 蓝色方块由脚本数帧画出, 上下对齐说明两边同速
TEST = {"TEST": """
local PERIODS = { 16, 25, 33, 41, 50, 66 }
local counts, lines, done, part, ms, from, ready = {}, { "N ...", "D ..." }, 0, 1, 0, nil, 600
local mark = layer(lvgl.Object(root, { x = 40, y = 328, w = 5, h = 5, bg_color = 0x8accf6, bg_opa = 255, border_width = 0, pad_all = 0, radius = 0 }))
local note = layer(lvgl.Label(root, { x = 24, y = 40, w = 288, h = 84, text = "...", text_color = 0xffffff, bg_color = 0, bg_opa = 230 }))
pcall(function() note:set { text_font = lvgl.Font("MiSans-Regular", 20) } end)
for i, p in ipairs(PERIODS) do
    counts[i] = 0
    lvgl.Timer { period = p, cb = function() counts[i] = counts[i] + 1 end }
end
local watch_ms = root:Anim { run = false, start_value = 0, end_value = 60000, time = 60000, duration = 60000, repeat_count = 1, path = "linear", exec_cb = function(_, v) ms = v end }
sky = function() dark = part == 1 and 1 or 0 end
local function report()
    note:set { text = "ms " .. table.concat(PERIODS, " ") .. "\\n" .. lines[1] .. "\\n" .. lines[2] }
end
local function measure()
    if part > 2 then return end
    if not from then
        if ms >= ready then
            from = ms
            for i = 1, #PERIODS do counts[i] = 0 end
        end
        return
    end
    if ms - from < 3000 then return end
    local text = part == 1 and "N" or "D"
    for i = 1, #PERIODS do text = text .. " " .. math.floor(counts[i] * 1000 / (ms - from) + 0.5) end
    lines[part], done, part, from, ready = text, part, part + 1, nil, ms + 600
    report()
    sky()
    cover()
end
""", "STEP": "mark:set { x = 40 + frame * 196 // FRAMES }; measure()",
        "ENTER": """part, ms, from, ready = done % 2 + 1, 0, nil, 600
    report()
    watch_ms:set { start_value = 0, end_value = 60000, run = true }
    pcall(function() watch_ms:start() end)"""}


def test_mark(im, i):
    """测速版在背景里画的金色方块, im 为 MOVE 那一块。"""
    x, y = 40 + i * 196 // FRAMES - MOVE[0], 322 - MOVE[1]
    ImageDraw.Draw(im).rectangle([x, y, x + 4, y + 4], fill=(255, 210, 90))
    return im


def script(test=False, eyes=True):
    """生成 main.lua。eyes=False: 夜里不贴眼睛。"""
    text = LUA if eyes else LUA.replace("    if dark >= 0.5 then n = pick(frame) end\n", "")
    for key, v in {"FRAMES": FRAMES, "PERIOD": STEP, "LEAD": LEAD, "EX": EYE_BOX[0], "EY": EYE_BOX[1], "TILES": ", ".join(f"{{ {x}, {y} }}" for x, y, *_ in outside() + rims()), "EVERY": EVERY, "CLOSE": CLOSE, "SHUT": CLOSE + STEPS, "OPENS": OPENS, "ASLEEP": OPENS + STEPS,
                   "RAMP": RAMP, "SPAN": 2 * RAMP, "RISE": DEFAULT[0], "DOWN": DEFAULT[1]}.items():
        text = text.replace(f"@{key}@", str(v))
    for key, code in TEST.items():
        text = text.replace(f"@{key}@", code) if test else "\n".join(t for t in text.split("\n") if t.strip() != f"@{key}@")
    assert "@" not in text
    return text


def layer(im, folder, ms, now, rise, down):
    """预览用: 按 main.lua 的规则把脚本层画到 im 上。now、rise、down 为当天的分钟数, ms 从进入表盘算起。"""
    k = darkness(now, rise, down)
    if k >= .5:
        f = folder / f"e{eye_index(beat(ms) % FRAMES, beat(ms) < FRAMES):03d}.png"
        if f.exists():  # --no-eyes 时没有贴图
            im.alpha_composite(Image.open(f).convert("RGBA"), EYE_BOX[:2])
    if k:
        for j, box in enumerate(outside() + rims()):
            tile = Image.open(folder / f"n{j:02d}.png").convert("RGBA").copy()
            tile.putalpha(tile.getchannel("A").point(lambda v: v * k))
            im.alpha_composite(tile, box[:2])
