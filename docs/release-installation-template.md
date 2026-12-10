# 发布说明安装模板

每次发布都在 GitHub Release 页面放入中英文的首次安装和升级步骤。配套加载器使用可直接下载的 `EG198581.BIN` 文件。将模板中的下载链接换成配套 BIN 文件和当次发布的卡补丁链接。

## 安装与使用

### 首次安装

1. 在相机的「设定菜单 → 固件版本」确认机身为 **Nikon Z fc C 1.81**。准备充满电的电池和一张在相机中格式化过的 SD 卡。格式化前先备份卡内文件。
2. 下载配套的常驻加载器 `EG198581.BIN` 和本版的 `WL.PATCH`。先把两个文件保存到电脑，卡补丁稍后再复制。[下载配套 EG198581.BIN]({{loader_bin_url}}) · [下载本版 WL.PATCH]({{patch_url}})
3. 先只把 `EG198581.BIN` 复制到 SD 卡根目录。插卡开机，在「设定菜单 → 固件版本」按屏幕提示执行更新。等更新完成后再关机。
4. 重新开机，确认相机正常启动且固件版本显示 `+WL` 后缀。关机后将 SD 卡插回电脑，删除卡根目录的 `EG198581.BIN`。在卡根目录创建或打开 `ZFC` 文件夹，将本版的 `WL.PATCH` 复制进去，路径应为 `ZFC/WL.PATCH`。
5. 插卡开机，按 **MENU** 打开主菜单。第 8 个标签页即为扩展菜单。也可以查看 SD 卡上的 `ZFC/WL.LOG`，`S=01` 表示卡补丁加载成功。

### 已有配套加载器

关机后，将本版的 `WL.PATCH` 复制到 SD 卡的 `ZFC` 文件夹并覆盖旧文件，保留同目录下的设置文件。插卡开机即可。[下载本版 WL.PATCH]({{patch_url}})

## Installation

### First-time installation

1. In **Setup Menu → Firmware version**, confirm that your camera is a **Nikon Z fc running C 1.81**. Use a fully charged battery and an SD card formatted in the camera. Back up the card before formatting.
2. Download the matching resident loader `EG198581.BIN` and this release's `WL.PATCH`. Save both files to your computer and copy the card patch in the later step. [Download EG198581.BIN]({{loader_bin_url}}) · [Download this release's WL.PATCH]({{patch_url}})
3. Copy only `EG198581.BIN` to the root of the SD card. Insert the card, turn the camera on, and follow the update prompts under **Setup Menu → Firmware version**. Turn the camera off after the update finishes.
4. Turn the camera back on and verify that it starts normally and shows a `+WL` firmware suffix. Turn it off, return the card to your computer, and remove `EG198581.BIN` from the root. Create or open the card's `ZFC` folder and copy this release's `WL.PATCH` into it. The path should be `ZFC/WL.PATCH`.
5. Reinsert the card, turn on the camera, and press **MENU**. The extension menu is the eighth tab. In `ZFC/WL.LOG`, `S=01` confirms that the card patch loaded successfully.

### Updating an existing installation

If the matching resident loader is already installed, turn the camera off, replace `ZFC/WL.PATCH` on the card, and keep the settings files in that folder. Reinsert the card and turn on the camera. [Download this release's WL.PATCH]({{patch_url}})
