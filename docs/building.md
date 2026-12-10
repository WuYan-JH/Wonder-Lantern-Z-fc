# 源码构建

使用 Windows 和 Python 3.13 验证。运行以下命令生成第 8 标签页的 24 项功能集成版。

准备 Nikon Z fc C 1.81 官方固件 `Z_fc_0181.bin`。文件 SHA-256 为 `e4cd838a215c113659416983b31dbdba8896591caacf7309170d4cc3c60bd1b6`。[Nikon 下载中心](https://downloadcenter.nikonimglib.com/en/download/fw/593.html)

将 zfc-patchkit 的 `tools/tables.json` 复制到本项目的 `src/zfc_extensions/platform/tables.json`。该文件用于本地解码，已由 `.gitignore` 排除。文件 SHA-256 为 `c14bde9fed809d5c90118866fbad8946399d64c45023f5916b582b945d910b1c`。[zfc-patchkit 来源台账](https://github.com/PuzzleFF/zfc-patchkit/blob/main/docs/V2-PROVENANCE.md)

在项目根目录执行以下 PowerShell 命令，按实际位置调整源文件路径。

```powershell
python -m pip install -r requirements.txt
Copy-Item -LiteralPath '..\zfc-patchkit\tools\tables.json' -Destination 'src\zfc_extensions\platform\tables.json'
python patch.py --source 'C:\path\to\Z_fc_0181.bin' --output output\zfc-full-menutab --card --menu-tab full
```

构建器校验官方固件的 SHA-256，解出 EG 模块，然后生成配对的 `EG198581.BIN`、`ZFC/WL.PATCH` 和 JSON 校验报告。安装步骤见 [README](../README.md#安装与使用)。

只需生成卡补丁时，将已有的 `EG198581.BIN` 和 `EG198581.json` 复制到新的输出目录，使用 `--card --patch-only --menu-tab full` 构建。构建器会拒绝覆盖已有的 `ZFC/WL.PATCH`。

GitHub 发布说明使用[安装模板](release-installation-template.md)，每次发布都附完整的首次安装步骤和已有加载器的更新步骤。

## 源码目录与仿真测试

| 路径 | 内容 |
|---|---|
| `src/zfc_extensions/platform/` | Z fc C 1.81 固件校验、平台地址与界面资源 |
| `src/zfc_extensions/features/` | 加载器、菜单和功能模块 |
| `modules/` | ARM C 载荷源码与链接脚本 |
| `tools/` | C 载荷编译工具 |
| `tests/` | 构建矩阵、还原检查和 Unicorn 仿真 |

将原厂固件放到仓库同级的 `firmware/Z_fc_0181.bin`，然后在仓库根目录运行 `python -B -m unittest discover -s tests -v`。

`tests/test_zfc_m4_and_matrix.py` 的部分断言仍将 `full` 计为 23 项。当前集成版包含 24 项，因此这些旧的数量断言会失败。
