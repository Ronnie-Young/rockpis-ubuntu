# 首次开机

**默认登录**　从可信隔离局域网执行 `ssh -t rock@设备IP`。第一次输入密码 `rock`，系统会强制改密。Current password 仍输入 `rock`，New password 和 Retype new password 输入自己的新密码。输入时没有回显。若会话断开，用新密码重新登录，sudo 也改用新密码。不要在完成改密之前转发 22 端口。

首次改密并登录后，执行 `sudo set-leds` 打开英文菜单。输入编号或名称并回车即可保存，直接回车可取消。默认模式为 `io`，详见 [LED 模式说明](LED_CONTROL.md)。

根分区通过 GPT PARTUUID 选择。内核本身含卡控制器、GPT 与 ext4，initramfs 使用 Ubuntu 的 /init、udev、wait-for-root 和本地根脚本。启动完成后 FAT 默认只读，使用文件系统 UUID 挂载。

- systemd 看到空 machine-id 后建立设备身份。NetworkManager 的本机密钥不随镜像复制。不要直接克隆已经首次开机的卡。
- rockpis-provision 在 ssh.service 之前执行 ssh-keygen -A 并校验主机密钥。BOOT 根目录的 rock.pwd 接受一行 OpenSSL SHA-512 crypt 密码哈希，由 chpasswd -e 写入。rock.pub 接受一把合法的 OpenSSH 公钥，去掉注释后原子安装。两者可以同时提供。只有这两个文件都与随镜像附带的空白内容完全相同时，才为 rock 启用初始密码 rock，并通过 chage -d 0 要求首次改密。文件缺失、损坏且无有效个人凭据时不导入密码，下次开机重试。成功后写入 /var/lib/rockpis/ssh-seeded，后续不会从 FAT 重新导入。
- SSH 只允许 rock，端口 22，禁止 root、空密码和交互式键盘认证。请在可信网络核对主机身份。配置过密码时用 `ssh rock@实际IP` 连接，sudo 也用这个密码，登录后可执行 `passwd` 自行更改。只配置公钥时，rock 没有可用密码，保留 /etc/sudoers.d/90-rock 免密 sudo，持有私钥即有管理权限。仅用公钥的设备若后来设置了密码，请通过 visudo 调整此规则。
- 如果在制卡时注入过自选密码，个性化镜像和卡上 FAT 仍含该密码的哈希，务必保密。请在安全保存凭据并确认可重复登录后更改初始密码。已成功导入的系统即使更换 FAT 文件也不会重置本地密码。
- `rockpis-grow` 限定实际根盘必须位于 ff480000.mmc、分区 2、LBA 165888、512 字节扇区，并检查 FAT 边界、两个 PARTUUID、根 UUID 和分区数量。运行 sgdisk -e 移动备份 GPT，growpart 只扩大末分区，确认内核更新后才用 resize2fs 在线扩展。全部成功才写 /var/lib/rockpis/grown。断电后可重试，若任一 GPT 副本损坏先在备用卡恢复。扩容失败不会阻塞 SSH。旧卡使用自己的扩容脚本，不要跨版本替换。
- `/tmp` 为 tmpfs，上限 128 MiB。zram 优先 LZ4，按 `MemTotal` 是否达到 384 MiB 区分两种板型。512 MiB 板提供 256 MiB 交换空间，256 MiB 板提供 128 MiB。设备额外保留一个 4 KiB 的交换区头页。两者均按需占用内存，未设置 TF 卡上的 swap。临时文件和进程会竞争同一份内存，大文件请存到根分区。
- 日志使用易失存储，最多 8 MiB。schedutil 使用主线 OPP。保留校时、udev、SSH、网络、权限检查和温控。默认 Asia/Shanghai 与 en_US.UTF-8。

用 `lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS`、`df -h /`、`swapon --show`、`systemctl --failed` 检查。若容量没有变化，查看 `sudo journalctl -b -u rockpis-grow`。系统日志重启后不保留，排错前请先另存。
