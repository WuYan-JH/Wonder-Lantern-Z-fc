# Wonder Lantern Z fc

[English](README.en.md)

面向 **Nikon Z fc C 1.81** 的一体化固件扩展套件。当前版本将 **24 项扩展功能**随同一个 `ZFC/WL.PATCH` 加载，扩展菜单固定在主菜单第 8 个标签页。安装配套加载器和卡补丁后，即可在机身上调整支持设置的功能。仓库提供构建这套 Z fc 集成版的源码，构建时需自行准备 Nikon 官方 `Z_fc_0181.bin`。

已完成 Z fc 电子取景器（EVF）适配。

[查看 v2.7 更新日志并下载双核补丁](https://github.com/WuYan-JH/Wonder-Lantern-Z-fc/releases/tag/v2.7)

## Nikan Zfc固件交流群

欢迎加入 QQ 群 **1018857819**，交流固件玩法、分享 LUT 和快门声，或反馈 Bug。

## 功能一览

| 功能 | 使用方式 |
|---|---|
| `custom-disp` | 自定义照片取景的四个 DISP 页面（0–3）。每页独立控制详细信息、直方图和水平仪，水平仪可选关闭、原厂样式或 Type A。 |
| `aspect-profiles` | 从扩展画幅菜单选择 4:3、5:4、2:1、2.35:1、2.39:1 或 65:24 XPAN，也可关闭回到原厂画幅。自定义档使用原厂 16:9 作为工作档位，原厂菜单可能仍显示 16:9。包含 JPEG 构图、RAW 回放适配和 NEF XMP 裁切信息。 |
| `photo-zebra` | 在照片取景中显示高亮斑马纹，通过扩展菜单独立控制。 |
| `imenu-page2` | 照片 i 菜单扩展为两页共 24 个格位，支持通过自定义设定 f1 配置第 2 页。 |
| `portrait-ui` | 竖握时重新布局照片后屏取景信息、竖版 i 菜单和相关触控区域。EVF 保留横排，功能默认关闭。 |
| `m900` | 在 M 曝光模式启用长曝光选项，最长 900 秒。 |
| `skin-soften` | 拍摄 JPEG 时应用人像柔肤。扩展菜单可选关闭、低、中、强，默认关闭。 |
| `soft-focus` | 拍摄 JPEG 时应用柔焦效果。可选白柔或黑柔风格以及低、中、强，默认关闭。 |
| `photo-lut` | 从 SD 卡读取预展开 3D LUT，用于取景预览和 JPEG 直出。拍摄套色优先使用双核。支持 16 个槽位，文件放在 `ZFC/LUT/`，命名 `LUT01.YF4` 至 `LUT16.YF4`。 |
| `film-grain` | 为 JPEG 添加 FUJI400 或 HP5 风格胶片颗粒，强度 1–6。可选把颗粒参数写入 NEF 的 XMP 数据。 |
| `date-stamp` | 在 JPEG 右下角叠加胶片风格日期，提供 5 种格式和 4 种颜色，可选光晕，并随竖拍转向。 |
| `nef-menu` | 从扩展菜单选择无损压缩、压缩或未压缩 NEF。 |
| `shutter-sound` | 在静音拍摄流程中使用 SD 卡上的自定义快门声音。菜单提供开关、选槽、预听和重新加载。 |
| `3d-tracking` | 在自动区域 AF 的人物或动物模式下，用 OK 或半按快门开始 3D 跟踪。 |
| `af-frame-colour` | 使用白色、绿色、红色分别表示普通、合焦与失焦状态，扩展菜单可关闭。 |
| `af-tracker` | 自动区域 AF-C 下尝试锁定半按时首先合焦的目标，跟踪失败时交回原厂 AF。 |
| `focus-lock` | 转动对焦环时显示距离标尺，支持按镜头序列号保存对焦近限与远限，限制自动对焦范围。 |
| 双击 Fn 切换自动 ISO | 在拍摄画面两次短按机身 Fn 键即可切换自动 ISO，两次按下的间隔上限为 1 秒。支持照片和视频 M 档。 |
| `focal-length` | 照片取景时为支持的 CPU 镜头显示当前焦距。 |
| `video-rot` | 以开始录制时的相机方向为准，写入视频方向元数据。 |
| `bitrate-slowmo-uncap` | 机内提供三档码率设置，适用于对应的 4K/1080p 高画质模式，并将慢动作录像时长上限扩展至 25 分钟。 |
| `gyro-evr` | 在支持的六轴 IMU 机身上使用陀螺仪电子防抖。启用录像电子减震后可选标准、增强、原厂裁切或关闭，并可单独启用 Gyroflow 数据。只有加速度计的机身会跳过六轴功能。 |
| `mtp-fast` | 缩短通过 MTP 查询相机媒体对象属性列表的时间。 |
| `wifi-5ghz` | 通过无线配置路径请求启用 5 GHz。实际可用频段取决于机身、地区和网络配置。 |

### 实机验证记录

2026-12-09，项目作者已基本完成本集成版 24 项功能在 Nikon Z fc C 1.81 机身上的实机测试。部分使用场景下仍可能存在尚未发现的问题。

## 安装与使用

本版适用于 **Nikon Z fc C 1.81**。首次安装请从 v2.7 发布页下载沿用的 v2.6 常驻加载器 `EG198581.BIN` 和本版的 `WL.PATCH`，然后按下面的步骤操作。已有配套加载器的用户只需下载 `WL.PATCH`。[下载配套 EG198581.BIN](https://github.com/WuYan-JH/Wonder-Lantern-Z-fc/releases/download/v2.7/EG198581.BIN) · [下载本版 WL.PATCH](https://github.com/WuYan-JH/Wonder-Lantern-Z-fc/releases/download/v2.7/WL.PATCH) · [源码构建指南](docs/building.md)

### 第一次安装

1. 在相机的「设定菜单 → 固件版本」确认机身为 **C 1.81**，准备充满电的电池和一张在相机中格式化的 SD 卡。格式化前请先备份卡内文件。
2. 先只把 `EG198581.BIN` 放到 SD 卡根目录。插卡开机，在「设定菜单 → 固件版本」中按屏幕提示执行更新，等更新结束后再关机。
3. 重新开机，确认相机正常启动且固件版本显示 `+WL` 后缀。确认后关机，将 SD 卡插回电脑，移除根目录的 `EG198581.BIN`。在卡根目录创建 `ZFC` 文件夹，将 v2.7 的 `WL.PATCH` 复制进去。
4. 插卡开机，按 **MENU** 打开主菜单，第 8 个标签页即为扩展菜单。也可以在电脑上查看卡内的 `ZFC/WL.LOG`，`S=01` 表示补丁加载成功。

### 已有配套加载器

相机关机后，在电脑上将对应的 `WL.PATCH` 复制到 SD 卡的 `ZFC` 文件夹，插卡开机即可。更新卡补丁时只替换 `WL.PATCH`，保留同目录下的设置文件。

### 放置照片 LUT

1. 关机后取出 SD 卡，在电脑上打开卡根目录的 `ZFC` 文件夹，在里面新建一个 `LUT` 文件夹。
2. 将兼容的 `.YF4` 文件复制进去，按想使用的槽位命名。例如第 1 槽用 `LUT01.YF4`，第 2 槽用 `LUT02.YF4`，最多可放到第 16 槽 `LUT16.YF4`。只使用一个 LUT 时，放入 `LUT01.YF4` 即可。
3. 插卡开机，在主菜单第 8 个标签页打开「照片 LUT」，选择与文件名对应的槽位。

```text
SD 卡根目录/
└── ZFC/
    ├── WL.PATCH
    └── LUT/
        ├── LUT01.YF4
        └── LUT02.YF4
```

如果手头的是 `.cube` 文件，需要先在电脑上转换成兼容的 `.YF4` 格式，再按槽位命名。

可下载 Z30 内置的 34 款 LUT 转换包。解压后，各款 `.YF4` 都在同一个 `LUT` 文件夹内。选出最多 16 款，将选中的文件副本按槽位重命名，再复制到卡上的 `ZFC/LUT/`。例如，想放在第 1 槽，就把所选文件命名为 `LUT01.YF4`。压缩包附有中英文风格清单和上游许可。 [下载 34 款 LUT](https://github.com/WuYan-JH/Wonder-Lantern-Z-fc/releases/download/v2.6/zfc-photo-luts-34.zip)

### 放置快门音效

把单个音效存为 SD 卡根目录下的 `SHUTTER.WAV`。如果想在机身上切换音效，可以在卡根目录新建 `SHUTTER` 文件夹，将文件命名为 `1.WAV` 至 `4.WAV`，例如 `SHUTTER/1.WAV`。

文件使用 **8 kHz、单声道、16 位 PCM WAV**，时长最多约 1.08 秒，使用标准 44 字节 WAV 文件头。插卡开机后，在第 8 标签页的快门声音设置中启用、选择或预听音效。

### 取卡后使用原厂功能

关机并取出装有 `WL.PATCH` 的 SD 卡，重新开机后，相机即可使用原厂菜单和拍摄功能。需要拍摄时，可以换上一张普通 SD 卡。

## 来源与发布

本项目参考 Wonder Lantern Z30 的扩展架构，并结合 zfc-patchkit 对 Z fc 的研究。此仓库维护的是独立的 Z fc 集成版。

- [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30)
- [PuzzleFF/zfc-patchkit](https://github.com/PuzzleFF/zfc-patchkit)

请查看 [第三方说明](THIRD_PARTY_NOTICES.md) 与 [GitHub 上传指南](docs/publishing.md)。
