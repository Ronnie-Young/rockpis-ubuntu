# UART 与逐阶段排查

先确认排针 1 方向。参照 [Radxa 快速入门](https://docs.radxa.com/en/rockpi/rockpis/getting-started/quickly-start)、[针脚表](https://docs.radxa.com/en/rockpi/rockpis/hardware/pin-gpio)及[历史串口说明](https://wiki.radxa.com/RockpiS/dev/serial-console)。仅用 **3.3 V TTL**、1500000 baud、8N1、无流控。禁止 5 V TTL、RS-232 电平和连接适配器 VCC，板子单独供电。先断电接线，只收日志时只接板 TX 和 GND。

| 26 针 Header 1 | 板 TX 到适配器 RX | 板 RX 接适配器 TX | 公共地 |
|---|---:|---:|---:|
| UART0，DDR 文件和定制 Linux 首选 | 8 | 10 | 6 |
| UART2 M0，旧 U-Boot 内置 stdout 的备选 | 19 | 21 | 20 |

第一轮在 UART0 通电前开始记录。若中途失声，断电后换 UART2 M0 再录，或用两只独立适配器分别监听。不要并接两个 TX。原厂 defconfig 的调试基址为 ff0c0000，U-Boot 内置 FDT 指向同址；早期参数也可能更改串口。Linux 使用 ff0a0000、ttyS0。单口无输出不证明 DDR 失败。可在装有 picocom 的主机上用 `picocom -b 1500000 --flow n /dev/实际串口`。

| 最后可见证据 | 优先检查 |
|---|---|
| 无字符或乱码 | 校验供电、卡、交叉接线、转接器实际速率、另一路串口。BootROM 可能无输出，不能据此定层。 |
| DDR Version、DRAM 容量或 unsupported | 记录完整字符串和内存探测，先比较 DDR 版本和板型。 |
| Boot1、miniloader 或 SPL | 查看是否找到存储、能否读到 loader2 和 trust，区分两种链。 |
| BL31、EL3、PSCI | 保存所有异常和入口地址，检查是否进入 U-Boot。 |
| U-Boot | 只读查看 printenv、mmc list、bdinfo。新镜像应从 TF 的 ext4 p1 找到 `/boot/boot.scr`，旧 rc8 从 FAT 根目录加载。核对文件加载长度和 DT 路径。不要运行 saveenv、写卡或擦除命令。 |
| Starting kernel 后静默 | 切回 UART0，核对 earlycon 与别名、内存、DTB、Image 头和保留区。 |
| DT 报错或只上线一个 CPU | 核对 DTB、PSCI、时钟及电源域，保存从复位开始的原始日志。 |
| Waiting for root、VFS、initramfs | 看 ff480000 的探测、分区 UUID 和 initramfs 的 wait-for-root，检查卡和 ext4。 |
| systemd | 观察挂载失败、内存不足与首启服务，运行 systemctl --failed。 |
| 以太网灯灭 | 查看 stmmac、MDIO、PHY 1、复位、RMII 和 ethtool 的 Link detected。 |
| 有链路但没有租约 | 查看 nmcli、DHCP 日志、稳定 MAC 与路由器记录，确认没有第二个网络管理器。 |
| 有 IP 但 SSH 不通 | 区分超时、拒绝和认证错误，查 ssh.service、rockpis-provision、TCP 22、凭据是否已导入及镜像版本。旧的 47c31fb 仅支持公钥，d954713 需要预设个人凭据。默认首次改密需要交互式终端，请用 ssh -t。 |

## 采集旧系统信息

将 [collect_rockpis_info.sh](../collect_rockpis_info.sh) 通过可信通道放入旧卡运行系统的 /dev/shm，例如从电脑用 `ssh 用户@旧地址 'cat > /dev/shm/collect.sh' < collect_rockpis_info.sh`。在板上执行 `sudo bash /dev/shm/collect.sh`。结果也位于内存文件系统，断电前传回。脚本以 root 运行时生成的包仅 root 可读，可在旧卡终端用 `sudo chown "$USER" /dev/shm/实际文件名` 调整这个临时文件再用 scp 取回。

默认不提取原始引导区。如确需验证旧卡与发行镜像的一致性，先用 findmnt、lsblk 再次确认根物理盘，才可加 `--boot-device /dev/mmcblk0` 等实际路径。脚本校验根设备父目录和主次设备号，只以 rb 模式读三段，保留散列和有限版本信息。不会写卡、修改环境、安装驱动或读取密钥和 Wi-Fi 连接文件。系统信息含硬件地址、序列号及日志，脚本过滤部分敏感字段，分享前请人工检查，勿公开上传。若启动参数中有特殊凭据，应先自行脱敏。诊断默认在 tmpfs 中写输出，普通 SSH 和 sudo 本身可能触发系统日志。
