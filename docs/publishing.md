# 上传到 GitHub

建议仓库名为 `wonder-lantern-zfc-port`。先建一个空的 Private 仓库供预览，完成 README 和版权来源核对后，再在 GitHub 中决定可见性。

## 上传清单

提交解压目录中的 `src/`、`modules/`、`tools/`、`tests/`、`licenses/`、`docs/`、`patch.py`、`README.md`、`README.en.md`、`THIRD_PARTY_NOTICES.md`、`requirements.txt` 及 `.gitignore`。

官方包 `Z_fc_0181.bin`、解包镜像、本地 XOR 表、`output/`、`research/`、调试日志、个人资料和密钥保留在本地。生成的 `EG198581.BIN` 和 `ZFC/WL.PATCH` 通过下方的安装 ZIP 发布。

## Windows PowerShell

在 [新建仓库](https://github.com/new) 填写名称，保留空仓库设置。将下方 URL 中的账号和仓库名替换成你创建的实际地址，然后在**解压后的仓库目录**运行。

```powershell
git init -b main
git add .gitignore README.md README.en.md THIRD_PARTY_NOTICES.md requirements.txt patch.py src modules tests tools docs licenses
git diff --cached --stat
git status --short
git commit -m "Import Nikon Z fc C 1.81 firmware extension port"
git remote add origin https://github.com/YOUR-ACCOUNT/wonder-lantern-zfc-port.git
git push -u origin main
```

推送前查看暂存列表，确认上传的都是清单内文件。如果 Git 首次要求作者身份，设置你希望显示的 Git 用户名和邮箱，然后重新提交。推送成功后打开仓库主页，核对 README、目录和许可证说明。

## 发布安装 ZIP

确认两份产物可以公开分发后，在 GitHub 仓库的 **Releases → Draft a new release** 创建版本，选择与这套产物对应的源码提交并创建版本标签。将 `wonder-lantern-zfc-c181-install.zip` 上传为附件。该 ZIP 顶层包含 `EG198581.BIN` 和 `ZFC/` 文件夹。

发布说明写明适用机型为 **Nikon Z fc C 1.81**，扩展菜单位于第 8 个标签页，卡补丁包含 24 项功能。首次安装按 [README 的两步安装说明](../README.md#第一次安装)操作。已有配套加载器的用户只需复制 `ZFC/WL.PATCH`。首发可标记为 **pre-release**。

[GitHub 官方导入指南](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)
