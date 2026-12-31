# 首次开机

**默认登录**　从可信隔离局域网执行 `ssh -t rock@设备IP`。第一次输入密码 `rock`，系统会强制改密。Current password 仍输入 `rock`，New password 和 Retype new password 输入自己的新密码。输入时没有回显。若会话断开，用新密码重新登录，sudo 也改用新密码。不要在完成改密之前转发 22 端口。

首次改密并登录后，执行 `sudo set-leds` 打开英文菜单。输入编号或名称并回车即可保存，直接回车可取消。默认模式为 `io`，详见 [LED 模式说明](LED_CONTROL.md)。

根分区通过 GPT PARTUUID 选择。内核本身含卡控制器、GPT 与 ext4，initramfs 使用 Ubuntu 的 /init、udev、wait-for-root 和本地根脚本。新镜像的 /boot 和 /tmp 是 ext4 根分区内的目录。旧 rc8 仍使用只读 FAT 和 tmpfs。

- systemd 看到空 machine-id 后建立设备身份。NetworkManager 的本机密钥不随镜像复制。不要直接克隆已经首次开机的卡。
- rockpis-provision 在 ssh.service 之前执行 ssh-keygen -A 并校验主机密钥。/boot/rock.pwd 接受一行 OpenSSL SHA-512 crypt 密码哈希，由 chpasswd -e 写入。rock.pub 接受一把合法的 OpenSSH 公钥，去掉注释后原子安装。两者可以同时提供。只有这两个文件都与随镜像附带的空白内容完全相同时，才为 rock 启用初始密码 rock，并通过 chage -d 0 要求首次改密。文件缺失、损坏且无有效个人凭据时不导入密码，下次开机重试。成功后写入 /var/lib/rockpis/ssh-seeded，后续不会重新导入。
- SSH 只允许 rock，端口 22，禁止 root、空密码和交互式键盘认证。请在可信网络核对主机身份。配置过密码时用 `ssh rock@实际IP` 连接，sudo 也用这个密码，登录后可执行 `passwd` 自行更改。只配置公钥时，rock 没有可用密码，保留 /etc/sudoers.d/90-rock 免密 sudo，持有私钥即有管理权限。仅用公钥的设备若后来设置了密码，请通过 visudo 调整此规则。
- 如果在制卡时注入过自选密码，个性化镜像和卡上 /boot/rock.pwd 仍含该密码的哈希，务必保密。请在安全保存凭据并确认可重复登录后更改初始密码。已成功导入的系统即使更换导入文件也不会重置本地密码。
- `rockpis-grow` 核对 TF 控制器 ff480000、p1 起点 LBA 32768、主备 GPT、根卷和分区标识。保留 p1 起点，移动备份 GPT，扩大根分区并在卡尾划出 p2。核对内核分区边界后，扩展 ext4 并初始化 swap。全部成功才写入 `/var/lib/rockpis/grown`。空间不足不会缩小根分区，发现其他存储签名也不会覆盖。扩容服务失败不阻止 SSH 继续启动。
- `/tmp` 权限 1777，临时文件占用根分区空间并可能写卡。日志仍在内存中。
- [set-memory](MEMORY.md) 默认 A。512 MiB 板用 256 MiB LZ4 ZRAM，256 MiB 板用 128 MiB，优先级均为 100。磁盘交换分区默认 256 MiB，优先级 10。通过 [systemd.swap=no](https://www.freedesktop.org/software/systemd/man/latest/systemd-gpt-auto-generator.html) 关闭 GPT 自动启用交换，防止第二次开机绕过已保存的方案。
- 日志使用易失存储，最多 8 MiB。schedutil 使用主线 OPP。保留校时、udev、SSH、网络、权限检查和温控。默认 Asia/Shanghai 与 en_US.UTF-8。

用 `lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS`、`df -h /`、`swapon --show`、`systemctl --failed` 检查。若容量没有变化，查看 `sudo journalctl -b -u rockpis-grow`。系统日志重启后不保留，排错前请先另存。

## SSH 登录摘要

新镜像保留 Ubuntu 的欢迎语、帮助链接和首次改密流程。交互式 SSH 登录后再显示一段本地状态。以下为 512 MiB 版示例，数值随当前设备变化。

```text
  ROCK Pi S V1.3   RK3308 Cortex-A35  408 MHz  34.0 C
  Uptime          1d 01:01   Load 0.11 0.22 0.33
  RAM             270/484 MiB available
  ZRAM            8.0/256 MiB used   pool 3.0 MiB   other swap 0.0/256 MiB
  Root (/)        13.7/14.4 GiB free
  end0            192.0.2.8   100 Mb/s
  Tools           set-memory status    sudo rockpis-check
```

RAM 和根分区显示剩余量与总量。ZRAM 显示已换出的逻辑页用量与交换容量，pool 是压缩池实际占用的物理内存。混合模式另列磁盘交换。部分数据暂不可用时会省略。网卡只显示本机以太网、无线网的 IPv4 和可读的链路速率。

摘要由 `/etc/profile.d/90-rockpis.sh` 在带终端的交互式 SSH 登录时调用，只读取本机状态。普通远程命令、SCP、SFTP 和串口不会触发。若已有 `~/.hushlogin` 则尊重静默设置。登录后可随时运行 `/usr/lib/rockpis/login-info` 再看一次。
