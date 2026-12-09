# 第三方许可与来源

这是 Z fc 移植项目的发布准备稿。随附的许可文本保留对应上游的原始声明。项目各部分的适用条件由各自来源决定。

- **Wonder Lantern Z30** 提供菜单、画幅、加载器等实现的上游参考与移植来源。按上游标注保留版权及许可。受 Wonder Lantern Community License 约束的公开修改版本需提供同许可源码，并免费分发。其余上游原创部分的适用范围见上游说明。 [上游许可证清单](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/THIRD_PARTY_NOTICES.md) · [社区许可证](licenses/Wonder-Lantern.txt) · [Z30 MIT 文本](licenses/WonderLantern-Z30-MIT.txt)
- **zfc-patchkit** 提供 Z fc 固件结构、适配和实机行为参考。保留上游 MIT 许可声明。第三方容器解码表来自其记载的 nikon-firmware-tools，用户在本地按 README 准备。 [MIT 文本](licenses/zfc-patchkit-MIT.txt) · [来源台账](https://github.com/PuzzleFF/zfc-patchkit/blob/main/docs/V2-PROVENANCE.md)
- **Noto Sans CJK** 转换字形遵循 SIL OFL 1.1。对应数据文件为 `src/zfc_extensions/platform/zfc_181_extra_glyphs.json`。 [OFL 文本](licenses/OFL-Noto-CJK.txt)
- **Wonder Lantern Z5** 的胶片颗粒算法是 Z30 上游列明的来源。 [上游 MIT 文本](licenses/Z5-Extensions-MIT.txt)
- **Nikon** 官方固件由使用者自行获取。发布准备稿中只包含构建源码、校验信息和构建资源。
- **Python 依赖** 由使用者通过 pip 安装，遵循各自的许可证。

公开前请核对移植者自己的版权与许可声明，以及两个在当前 Z30 副本中未找到同名字节来源的图标 `imenu_icon_stamp_off.png`、`imenu_icon_stamp_on.png`。相关作者或原始生成脚本可作为来源记录。确认文件来源后，在这里补充署名和适用许可。
