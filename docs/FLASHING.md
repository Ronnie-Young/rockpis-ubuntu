# 烧录和离线公钥注入

在 Actions 页面下载完整镜像的 ZIP 并解开。把 `.img.xz` 和 `.sha256` 放在相同目录。macOS 使用 `shasum -a 256 -c rockpis-v13-ubuntu-26.04-arm64-minimal.img.xz.sha256`，Linux 可用 `sha256sum -c`。若失败立即停止。

## 在烧录前准备密钥

只使用自己掌握私钥的 OpenSSH 公钥。如果没有，可执行 `ssh-keygen -t ed25519 -f ~/.ssh/rockpis_v13` 并设置私钥口令。不要覆盖已有密钥。在工程根目录执行，文件路径可为绝对路径。

```bash
python3 scripts/personalize.py /path/to/rockpis-v13-ubuntu-26.04-arm64-minimal.img.xz ~/.ssh/rockpis_v13.pub
```

脚本检查原件 SHA256、单行公钥和专用 FAT16 占位文件，仅向**新的**压缩文件写公钥，保留原件。输出的 `*-local.img.xz` 和 SHA256 只留本机。该步骤不需要编译器、管理员权限或挂载磁盘。若没有足够空间，使用下一种方式。

## 在烧录后准备密钥

也可直接烧录下载的原始 `.img.xz`。弹出后重新插入新卡，在可见的 FAT 卷 BOOT 根目录，用自己的一行 OpenSSH 公钥完整覆盖空白的 `rock.pub`。确保文件名没有附加 .txt。只放公钥，不能放私钥或密码。首次导入成功后再次替换此文件不会覆盖现有授权。

## balenaEtcher

1. 保留原系统卡并取下，插入另一张质量可靠的 TF 卡，建议至少 8 GB。断开不相关的外置存储。
2. Flash from file 选择准备好的 .img.xz。确认目标的容量和名称，再开始烧录并等待校验。不要选择 ZIP、kernel.tar、内核 Image 或本机磁盘。
3. 如有必要完成 FAT 公钥步骤。系统若提示格式化未知 ext4 分区，选择取消。安全弹出，断电插入 ROCK Pi S，接上网线，再用稳定电源上电。
4. 在路由器里找 rockpis。扩容和生成密钥可能需要几分钟。首次登录命令为 `ssh -i ~/.ssh/rockpis_v13 rock@设备地址`。没有配公钥时不要尝试通用密码，请断电后检查 FAT 文件。
5. 需要回退时关机断电，取出测试卡换回原卡。不要更新旧卡的引导区或环境变量。
