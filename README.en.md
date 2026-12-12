# Wonder Lantern Z fc

[简体中文](README.md)

Wonder Lantern Z fc is a firmware extension for the **Nikon Z fc running C 1.81**. A single SD card patch loads all **24 features**. The extension menu appears as the eighth tab in the camera's main menu.

Support for the **Z fc electronic viewfinder (EVF)** is complete.

[Read the v2.7 release notes and download the dual-core patch](https://github.com/WuYan-JH/Wonder-Lantern-Z-fc/releases/tag/v2.7)

## Installation

For a first-time installation, download the matching v2.6 resident loader `EG198581.BIN` and the v2.7 card patch from the v2.7 release. If you already have the matching loader installed, download only `WL.PATCH`. [Download EG198581.BIN](https://github.com/WuYan-JH/Wonder-Lantern-Z-fc/releases/download/v2.7/EG198581.BIN) · [Download WL.PATCH](https://github.com/WuYan-JH/Wonder-Lantern-Z-fc/releases/download/v2.7/WL.PATCH)

### First-time installation

1. On the camera, open **Setup Menu → Firmware version** and confirm that it shows **C 1.81**. Use a fully charged battery and an SD card formatted in the camera. Back up the card before formatting.
2. Copy only `EG198581.BIN` to the root of the SD card for this first step. Insert the card, turn the camera on, and follow the update prompts under **Setup Menu → Firmware version**. Wait for the update to finish before turning the camera off.
3. Turn the camera back on and verify that it starts normally and that the firmware version shows a `+WL` suffix. Turn the camera off, put the card back in your computer, and remove `EG198581.BIN` from the root. Create a `ZFC` folder on the card and copy the v2.7 `WL.PATCH` into it.
4. Reinsert the card, turn on the camera, and press **MENU**. The extension menu is the eighth tab. For troubleshooting, check `ZFC/WL.LOG` on the card. `S=01` means the patch loaded successfully.

### Updating the card patch

If the camera already has the matching resident loader, turn it off and replace `ZFC/WL.PATCH` on the card. Keep the existing settings files in the same folder.

### Adding photo LUTs

**Experimental directory scan (source build, initial testing on a Z fc)**

Keep the original English filenames in `ZFC/LUT/` and restart after adding or removing files. The eighth tab and photo i-menu share the list. An empty directory shows only OFF. Replace only the card patch. If you use the short name `WL.PAT`, keep higher-priority `WL.PATCH` and `WL~1.PAT` out of the same folder.

- At startup, the patch checks the size and header signature of the first 64 visible `.YF4` candidates in directory order. It skips subdirectories. Use printable ASCII filenames up to 116 characters. Longer or non-ASCII names require an accessible 8.3 alias.
- Numbered files keep their slots. Other files fill free slots in ASCII filename order. The list uses the embedded title or the filename stem, and keeps duplicate titles as separate entries. Moving or renaming the selected file can reset the selection to OFF.
- At startup, the patch reads only file headers and skips seeking to the end of a file when the directory reports the expected size. Photos taken before the scan finishes receive no LUT. The patch checks the file size and signature again when it loads the selected LUT for capture.
- When the list is empty, the OFF row shows scan counts. D counts candidates, O counts opened files, S counts files that passed the size check, and R counts full header reads.
- Run `python -m unittest discover -s tests -p test_photo_lut_catalog.py` with the project dependencies to test the catalogue without camera firmware. The full integration test also runs the C 1.81 directory, seek and read wrappers.

**Published v2.7 patch**

Create a `LUT` folder inside `ZFC` on the SD card. Use compatible `.YF4` files and name them by slot, from `LUT01.YF4` through `LUT16.YF4`. If you have a single LUT, put it at `ZFC/LUT/LUT01.YF4`. In the eighth menu tab, open **Photo LUT** and select the matching slot. Convert `.cube` files to compatible `.YF4` files on your computer before copying them.

```text
SD card root/
└── ZFC/
    ├── WL.PATCH
    └── LUT/
        ├── LUT01.YF4
        └── LUT02.YF4
```

The download pack contains the 34 built-in Wonder Lantern Z30 looks converted to `.YF4` files in a single `LUT` folder. Pick up to 16 looks. Rename the copies for the slots you want, such as `LUT01.YF4` for slot 1, then copy them to the card's `ZFC/LUT/` folder. The pack includes a bilingual look list and upstream licenses. [Download all 34 photo LUTs](https://github.com/WuYan-JH/Wonder-Lantern-Z-fc/releases/download/v2.6/zfc-photo-luts-34.zip)

### Adding custom shutter sounds

For a single sound, put `SHUTTER.WAV` in the SD card root. To choose between sounds on the camera, create a `SHUTTER` folder in the card root and name the files `1.WAV` through `4.WAV`, for example `SHUTTER/1.WAV`.

Use **8 kHz, mono, 16-bit PCM WAV** files with a standard 44-byte WAV header and a duration of up to approximately 1.08 seconds. In the eighth menu tab, open the shutter sound settings to enable, select, or preview a sound.

### Using the standard camera menus and shooting functions

Turn the camera off, remove the SD card containing `WL.PATCH`, and turn the camera back on. To keep shooting, insert a regular SD card.

## QQ community and feedback

Join **Nikan Zfc固件交流群** on QQ (**1018857819**) to discuss the firmware, share LUTs and shutter sounds, or report bugs.

## Included features

| Feature | What it does |
|---|---|
| `custom-disp` | Customize four photo live-view DISP pages. Each page can show shooting information, a histogram, and a stock or Type A virtual horizon. |
| `aspect-profiles` | Select 4:3, 5:4, 2:1, 2.35:1, 2.39:1, or 65:24 XPAN. Includes JPEG framing, RAW playback support, and NEF XMP crop metadata. The camera's standard image-area menu may show 16:9 while a custom ratio is active. |
| `photo-zebra` | Toggle highlight zebra stripes in photo live view from the extension menu. |
| `imenu-page2` | Adds a second page to the photo i menu, for 24 slots in total. Use Custom Setting f1 to configure the second page. |
| `portrait-ui` | Rearranges photo live-view information, the i menu, and touch controls for portrait orientation on the rear screen. The EVF uses its landscape layout. Off by default. |
| `m900` | Enables exposures of up to 900 seconds in manual exposure mode. |
| `skin-soften` | Applies JPEG skin softening with Low, Medium, and Strong levels. Off by default. |
| `soft-focus` | Applies a White Mist or Black Mist JPEG effect with Low, Medium, and Strong levels. Off by default. |
| `photo-lut` | Loads a 3D LUT from the SD card for live preview and in-camera JPEGs. Capture processing uses both cores when available. The experimental source build scans up to 64 candidates. The published v2.7 patch supports 16 numbered slots. |
| `film-grain` | Adds FUJI400 or HP5-style grain to JPEGs with six strength levels. Can also write grain parameters to NEF XMP metadata. |
| `date-stamp` | Adds a film-style date stamp to JPEGs with five formats, four colors, optional glow, and portrait-aware placement. |
| `nef-menu` | Select lossless compressed, compressed, or uncompressed NEF. |
| `shutter-sound` | Uses a custom shutter sound from the SD card in silent shooting. The menu can enable, select, preview, and reload sounds. |
| `3d-tracking` | Starts 3D tracking with **OK** or a half-press in Auto-area AF (people or animals). |
| `af-frame-colour` | Shows white, green, or red focus frames for normal, in-focus, or out-of-focus states. Can be turned off in the extension menu. |
| `af-tracker` | In Auto-area AF-C, tries to track the first subject acquired on a half-press, with a fallback to the camera's standard AF. |
| `focus-lock` | Displays a focus-distance scale when the focus ring is turned. Near and far AF limits can be saved by lens serial number. |
| `iso-double-click` | On the shooting screen, press **Fn** twice within one second to toggle Auto ISO for photos and manual-exposure video. |
| `focal-length` | Displays the current focal length for supported CPU lenses in photo live view. |
| `video-rot` | Writes video orientation metadata based on the camera's position when recording starts. |
| `bitrate-slowmo-uncap` | Provides three bitrate settings for supported 4K and 1080p high-quality modes and extends slow-motion recording to 25 minutes. |
| `gyro-evr` | Adds gyro-assisted electronic stabilization on bodies with a supported six-axis IMU. Choose Standard, Enhanced, Stock Crop, or Off. Gyroflow data can be enabled separately. Cameras with only an accelerometer skip six-axis features. |
| `mtp-fast` | Speeds up MTP queries for media object properties. |
| `wifi-5ghz` | Requests 5 GHz Wi-Fi. Availability depends on the camera, region, and network configuration. |

## Camera testing

As of December 9, 2026, the project author has tested the 24-feature build on a Nikon Z fc C 1.81, with testing largely complete. Some shooting conditions may still reveal bugs.

## Source and credits

This independent Z fc port draws on the Wonder Lantern Z30 extension architecture and zfc-patchkit's Z fc research. [Wonder Lantern Z30](https://github.com/WonderLantern/wonder-lantern-z30) · [zfc-patchkit](https://github.com/PuzzleFF/zfc-patchkit)

See the [source build guide](docs/building.md) and [third-party notices](THIRD_PARTY_NOTICES.md). Both are currently in Chinese.
