# 首次开机

根分区通过 GPT PARTUUID 选择。内核本身含卡控制器、GPT 与 ext4，initramfs 使用 Ubuntu 的 /init、udev、wait-for-root 和本地根脚本。启动完成后 FAT 默认只读，使用文件系统 UUID 挂载。

- systemd 看到空 machine-id 后建立设备身份。NetworkManager 的本机密钥不随镜像复制。不要直接克隆已经首次开机的卡。
- rockpis-provision 在 ssh.service 之前执行 ssh-keygen -A 并校验主机密钥。仅当授权文件不存在时，接受 BOOT 上 rock.pub 中一把合法的 OpenSSH 公钥，去掉注释，用原子重命名安装。空白或非法文件保持禁止密码登录，下次开机重试。成功后写入 /var/lib/rockpis/ssh-seeded。此后即使管理员撤销授权，也不会重新从 FAT 导入公钥。
- 首次连接请在可信隔离网络通过独立途径核对设备身份。普通账户 rock 属于 sudo 组。无初始密码，`/etc/sudoers.d/90-rock` 允许免密 sudo，持有对应私钥即拥有管理员能力。需要密码确认 sudo 时，先用 `sudo passwd rock` 设置独立本地密码，再用 visudo 调整对应规则并另开会话验证。SSH 仍然只接受公钥。
- `rockpis-grow` 限定实际根盘必须位于 ff480000.mmc、分区 2、LBA 262144、512 字节扇区，并检查两个 PARTUUID、根 UUID 和分区数量。运行 sgdisk -e 移动备份 GPT，growpart 只扩大末分区，确认内核更新后才用 resize2fs 在线扩展。全部成功才写 /var/lib/rockpis/grown。断电后可重试，若任一 GPT 副本损坏先在备用卡恢复，不保证写盘途中断电一定无损。扩容失败不会阻塞 SSH。
- zram 使用 MemTotal 的一半作为逻辑容量，按需占用内存，优先 LZ4。没有卡上 swap。日志用易失存储最多 8 MiB，/tmp 最大 15%。schedutil 使用主线 OPP。保留校时、udev、SSH、网络、权限检查和温控。默认 Asia/Shanghai 与 en_US.UTF-8。

用 `lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS`、`df -h /`、`swapon --show`、`systemctl --failed` 检查。若容量没有变化，查看 `sudo journalctl -b -u rockpis-grow`。系统日志重启后不保留，排错前请先另存。
