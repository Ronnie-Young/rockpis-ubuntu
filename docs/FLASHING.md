# 烧录和首次登录

rc8、rc9 和 rc10 使用同一文件名 `rockpis-v13-ubuntu-26.04.1-arm64-minimal.img.xz`。请按 SHA256 确认版本，避开[首次启动失败的 rc9 和 Actions #20](TEST_REPORT.md)。保留旧卡，用另一张 TF 验证。请勿把旧网关版的防火墙和服务覆盖到新系统。

在 [Releases](https://github.com/Ronnie-Young/rockpis-ubuntu/releases) 的 Assets 中选择 `.img.xz`，也可从成功的 Actions 运行中获取。无需解压。macOS 执行 `shasum -a 256 rockpis-v13-ubuntu-26.04.1-arm64-minimal.img.xz`，Linux 可用 `sha256sum rockpis-v13-ubuntu-26.04.1-arm64-minimal.img.xz`。将输出与对应发布说明或构建 Summary 中的 SHA256 逐位比对，不一致就停止。LED 程序已经装在镜像内。

## 直接烧录

默认无需生成密码文件或注入公钥。使用本版公开原件，保留 `/boot` 中两个空白占位文件。**第一次登录用 rock / rock 并强制改密。** 务必只在可信隔离网络首次开机。局域网中知道初始密码的人也可以先于你登录并改密。旧运行 50715331164 仅支持公钥，50718152717 支持自选密码但没有通用密码。

如果希望在上电前自选密码或配置公钥，请使用下列任一可选方法。若没有此需求，直接跳到 [balenaEtcher](#balenaetcher)。下文命令中的 `SHA256值` 需替换为对应的 64 位镜像摘要。早期下载件若带同名 `.sha256` 可省略 `--sha256 SHA256值`。

### 在电脑上指定密码

使用 Python 3 和支持 `passwd -6` 的 OpenSSL，在工程根目录执行以下命令，将示例路径换成文件所在路径。程序会在终端隐藏输入，连续两次输入同一密码。请至少使用 12 个可打印字符，不要在命令行传入密码。

```bash
python3 scripts/personalize.py /path/to/rockpis-v13-ubuntu-26.04.1-arm64-minimal.img.xz --sha256 SHA256值 --password
```

### 让电脑生成密码

```bash
python3 scripts/personalize.py /path/to/rockpis-v13-ubuntu-26.04.1-arm64-minimal.img.xz --sha256 SHA256值 --generate-password
```

每次生成一个独立的随机密码，保存到镜像旁的 `*-local.ssh.txt`，权限为 0600。密码不会打印到终端。该文件只留在自己的电脑，勿上传、同步或复制进系统卡。请将密码保存在密码管理器中，或登录后用 `passwd` 更改，随后删除不再需要的明文文件。

### 用 SSH 公钥

```bash
python3 scripts/personalize.py /path/to/rockpis-v13-ubuntu-26.04.1-arm64-minimal.img.xz ~/.ssh/id_ed25519.pub --sha256 SHA256值
```

公钥参数可与任一种密码选项合用。仅传公钥时没有可用账户密码。不能放私钥。以上操作都会验证下载件的 SHA256，保存一份新的 `*-local.img.xz` 及独立校验文件。原件不变，已有个人文件不会被覆盖。给另一块板制作副本时请用新的目录和凭据。

### 直接烧录公开原件后设置

**新镜像没有独立的 FAT 卷。** macOS 上请在烧录前运行本仓库新版 `scripts/personalize.py`，或直接用首次改密流程。Linux 上可在首次开机前挂载 ext4 分区，在该卷的 `boot/` 目录更新两个文件并保留 0600 权限。

**仅旧版 FAT 卡**可先烧录未个性化的原件，弹出再插入新卡，在 BOOT 卷根目录覆盖空占位文件。公钥写入 `rock.pub`。密码仅以 SHA-512 crypt 格式的哈希写入 `rock.pwd`。在 macOS 上先确认正确的 BOOT 卷，再执行 `openssl passwd -6 > /Volumes/BOOT/rock.pwd` 并按提示输入两次密码。禁止写明文，文件名不要带 .txt。Linux 上替换为实际挂载路径。首次成功导入后替换文件不再生效。

## balenaEtcher

1. 取下并妥善保存正常的旧卡。插入另一张可靠的 TF 卡，建议至少 8 GB。断开不相关的外置存储。
2. 在 Flash from file 选择下载的 `.img.xz`，使用了个性化脚本时选择 `*-local.img.xz`。确认目标容量和名称，再开始烧录并等待校验。不要选 ZIP、kernel.tar、内核 Image 或本机磁盘。
3. 按需完成首次登录设置。如果系统提示格式化未知 ext4 分区，选择取消。安全弹出，断电插入 ROCK Pi S，接上网线后再上电。
4. 在路由器 DHCP 列表查找 rockpis。扩容和生成密钥可能需要几分钟。在可信网络核实主机指纹，运行 `ssh -t rock@实际IP`。使用默认凭据时先输入 rock，提示 Current password 时再输入 rock，然后输入两次自己选择的新密码。会话可能主动断开，请用新密码重新连接。终端不会显示密码字符。公钥模式可指定 `ssh -i ~/.ssh/id_ed25519 rock@实际IP`。
5. 回退时关机断电，取出测试卡换回原卡。不要更新旧卡的引导区或环境变量。
