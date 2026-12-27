# 深渊圣咏 · Abyssal Hymn

《明日方舟》克莱门莎主题的小米手环动态表盘，以及它的生成器：用 Python 把一段视频做成会随日出日落切换昼夜的 `.face` 表盘。
界面上的符文、数字、天气图标和蝠鲼徽记全部由代码绘制，不依赖任何字体或图片素材。

![效果图](docs/preview.png)

| 白天 | 晚上 |
|---|---|
| ![白天](docs/day.gif) | ![晚上](docs/night.gif) |

## 功能

- **昼夜**：白天是水面下的日光，夜里四周沉到黑、只留主体发亮；按手环里的当地日出、日落时间前后各 30 分钟过渡，没有天气数据时按 6:30 和 18:30。
- **眼睛**：白天抬腕时闭眼约一秒后睁开，夜里由睁眼慢慢合上。
- **动画**：130 帧循环背景，首尾平滑衔接；右侧刻度是秒针。
- **数据**：时间、日期、星期、热量、天气、气温、达标进度、压力、睡眠时长、步数、心率、电量（20% 以下变红）。
- **息屏**：时间等信息与亮屏位置完全一致。
- **预览**：不需要手环，也不需要编译器，就能导出白天、日落、晚上的 GIF 和 MP4。

## 型号

| `--device` | 型号 | 屏幕 | 状态 |
|---|---|---|---|
| `band10pro`（默认） | 小米手环 10 Pro | 336×480 | 主要开发机型 |
| `band9pro` | 小米手环 9 Pro | 336×480 | 能编译，**未在真机上验证** |
| `watch5` | REDMI Watch 5 | 432×514 | 能编译，**未在真机上验证** |
| `watch6` | REDMI Watch 6 | 432×514 | 能编译，**未在真机上验证** |

手表的画面更宽，默认使用 `media/clementia_watch.mp4`。版式都在 `common.py` 的 `BAND` 和 `WATCH` 里。

## 快速开始

需要 Python 3.10 以上。

```
pip install -r requirements.txt
python abyss.py
```

默认使用仓库里的 `media/clementia.mp4`，预览输出到 `out/abyssal_hymn/`。

### 编译成表盘（Windows）

1. 从 [EasyFace](https://github.com/m0tral/EasyFace/releases) 下载并解压，目录里要有 `Compiler.exe` 和 `DeviceInfo.db`。本项目用 v4.51 测试，编译器不随仓库分发。
2. 运行：

```
python abyss.py --compiler D:\EasyFace
```

3. 把 `out/abyssal_hymn/abyssal_hymn.face` 传到手机，用 [AstroBox](https://astrobox.online/) 装到手环。

### 参数

| 参数 | 作用 |
|---|---|
| `--device 型号` | 见上表 |
| `--compiler 目录` | EasyFace 所在目录；不填只出预览 |
| `--id 9798xxxxxxxx` | 表盘 ID。ID 相同的表盘会互相覆盖，**发布自己的改版前请换一个** |
| `--no-eyes` | 夜里不处理眼睛。这部分是按 `media/clementia.mp4` 逐帧对位的，换别的视频都要加上 |
| `--speed-test` | 编译测速表盘，在手环上显示实际能播几帧 |

## 换成自己的视频

```
python abyss.py 你的视频.mp4 --no-eyes
```

请使用 16:9、至少 10 秒的视频，并确认你有权使用和分发它。通常要改这几处：

| 位置 | 含义 |
|---|---|
| `daynight.py` 的 `START`、`PERIOD` | 循环从第几秒开始、有多长。视频本身有重复动作时，长度取一个动作周期，接头才看不出来 |
| `abyss.py` 的 `CROP_X` | 16:9 视频的横向裁切位置，越大画面内容越靠左 |
| `daynight.py` 的 `MOVE` | 会动的区域，其余部分静止 |
| `daynight.py` 的 `FOG`、`FREE` | 白天保持通透、夜里保持明亮的主体范围 |
| `abyss.py` 的 `WORDS` | 四周的符文，26 个字形对应 A–Z |

## 手环 10 Pro 实测记录

以下来自一台手环上的测试，固件不同时可能有变化。

- 这个表盘的背景动画白天约每秒 18 帧，夜里约 15 帧。换帧间隔设成 16–41 毫秒结果都一样，设成 66 毫秒会降到 9–13 帧。所以间隔取 41 毫秒，画面按实际速度取帧。
- 睡眠时长 `0828` 是以小时为单位的小数，要用小数模式（`Digits=20`）显示，否则会被截成整数。
- 图片列表取“不大于当前值的最后一项”。
- 普通组件和 Lua 脚本层可以共存；脚本用 `dataman.subscribe` 能读到当地日出日落时间。
- 背景动画可以改存为 8 位索引色加 RLE，见 `abyss.py` 的 `pack_background`。

## 文件

| 文件 | 内容 |
|---|---|
| `abyss.py` | 主程序：版式、图标、动画、编译、预览 |
| `daynight.py` | 日光、夜景、夜里的眼睛，以及手环上运行的 Lua 脚本 |
| `common.py` | 各型号的尺寸与版式、工程文件写入 |
| `media/clementia.mp4` | 背景视频，只含表盘用到的画面范围和 12.5 秒片段，无声 |
| `media/clementia_watch.mp4` | 同一片段，画面更宽，供 432×514 的手表使用 |
| `demo_video.py` | 用代码画一段不含角色的示例视频，生成 `demo.mp4` |

## 许可与声明

- 代码以 [MIT](LICENSE) 许可发布。
- `media/` 里的视频和 `docs/` 里的画面**不在 MIT 许可范围内**，版权归视频作者（本项目作者）所有，仅供生成本表盘；用于其他用途请先征得同意。
- 这是《明日方舟》的非官方同人项目，与鹰角网络、小米、AstroBox、EasyFace 均无关联；《明日方舟》及角色克莱门莎的相关权利归鹰角网络所有。

致谢：[EasyFace](https://github.com/m0tral/EasyFace)、[Mi-Create](https://github.com/ooflet/Mi-Create)、[AstroBox](https://github.com/AstralSightStudios/AstroBox-Repo)。
