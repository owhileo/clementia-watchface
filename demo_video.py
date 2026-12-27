"""生成一段原创示例视频 (深海里缓缓游动的蝠鲼), 不含《明日方舟》角色, 可以自由使用。

运行: python demo_video.py          -> demo.mp4
然后: python abyss.py demo.mp4 --no-eyes
"""
import functools
import math
import random
import subprocess
from concurrent.futures import ProcessPoolExecutor
from PIL import Image, ImageChops, ImageDraw, ImageFilter
import abyss
import common as b
import daynight as dn

W, H, FPS, K = 960, 540, 60, 2                  # K 为超采样倍数
COUNT = round(dn.PERIOD * FPS)                  # 一个循环的帧数, 与表盘的循环长度一致
SCALE = H / b.H                                 # 表盘坐标 -> 视频坐标
CX, CY = W * abyss.CROP_X + 150 * SCALE, 262 * SCALE


@functools.cache
def scenery():
    """静态的海水和左上方照下来的光。"""
    im = Image.linear_gradient("L").resize((W, H))
    im = Image.merge("RGB", [im.point([round(p + (q - p) * v / 255) for v in range(256)]) for p, q in ((30, 4), (92, 16), (138, 40))])
    glow = Image.new("RGB", (W, H))
    ImageDraw.Draw(glow).ellipse([CX - 190, CY - 170, CX + 190, CY + 150], fill=(24, 92, 128))
    return ImageChops.screen(im, glow.filter(ImageFilter.GaussianBlur(70)))


@functools.cache
def motes():
    r = random.Random(5)
    return [(r.uniform(0, W), r.uniform(0, H), r.uniform(1, 2.6), r.uniform(6, 22), r.random()) for _ in range(90)]


def frame(i):
    sea, dots = scenery(), motes()
    t = math.tau * i / COUNT
    layer = Image.new("RGBA", (W * K, H * K), (120, 206, 240, 0))
    d = ImageDraw.Draw(layer)
    for x, y, q, sway, p in dots:               # 漂浮的微光
        x, y = x + sway * math.sin(t + p * math.tau), y + sway * .6 * math.cos(t + p * math.tau)
        d.ellipse([(x - q) * K, (y - q) * K, (x + q) * K, (y + q) * K], fill=(150, 226, 255, round(70 + 70 * math.sin(2 * t + p * 9))))

    def bend(x, y):                             # 翼波从身体传向翼尖
        u = min(1, abs(x) / 36)
        return x * (1 - .04 * u * (1 - math.cos(t * 2))), y + 6 * u ** 1.5 * math.sin(2 * t - 1.3 * u) + 1.2 * math.sin(t)
    k = K / abyss.S                             # abyss.ray 按 S 倍坐标绘制
    abyss.ray(d, CX * k, CY * k, 158 * SCALE * k, (112, 190, 232, 255), (16, 58, 92, 255), bend)
    layer = layer.resize((W, H), Image.LANCZOS)
    im = sea.convert("RGBA")
    im.alpha_composite(layer.filter(ImageFilter.GaussianBlur(12)))
    im.alpha_composite(layer)
    return im.convert("RGB").tobytes()


def main():
    loop, out = b.ROOT / "demo_loop.mp4", b.ROOT / "demo.mp4"
    cmd = [b.FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-pix_fmt", "yuv420p", "-crf", "14", str(loop)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p, ProcessPoolExecutor(8) as pool:
        for data in pool.map(frame, range(COUNT), chunksize=8):
            p.stdin.write(data)
    assert p.returncode == 0, "视频编码失败"
    subprocess.run([b.FF, "-v", "error", "-y", "-stream_loop", "1", "-i", str(loop), "-c", "copy", str(out)], check=True)
    loop.unlink()
    print("已生成", out)


if __name__ == "__main__":
    main()
