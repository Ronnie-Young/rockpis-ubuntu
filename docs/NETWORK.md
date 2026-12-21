# 网络与升级

NetworkManager 使用 keyfile 配置，Netplan 指定 NetworkManager，systemd-networkd 与它的 socket 被屏蔽。以太网配置匹配有线设备，不依赖 eth0 名称。IPv4 使用 DHCP 并无限重试，IPv6 自动，systemd-resolved 负责 DNS。每个系统首次启动独立生成的 NetworkManager 身份和接口名共同决定 stable MAC。它可能与旧卡的 MAC 不同。首次开机后克隆会复制身份，请用干净镜像分别初始化。

```bash
nmcli device status
nmcli -f NAME,TYPE,DEVICE connection show --active
ip -br addr
ip route
resolvectl status
sudo nmcli radio wifi on
nmcli device wifi list
sudo nmcli --ask device wifi connect '网络名称'
rfkill list
sudo ss -lntp | grep ':22 '
sudo apt update
```

`--ask` 避免将 Wi-Fi 密码留在命令历史。检查 `/sys/bus/sdio/devices/*/uevent` 与 `modinfo rtw88_8723ds`，查看 `journalctl -k -b | grep -Ei 'rtw|firmware|sdio|mmc'`。无线芯片与天线装配仍需实机核实。不要直接复用 4.4 的厂商 .ko。蓝牙由 UART4、H5/RTL 和 BlueZ 提供候选路径。

APT 使用 Ubuntu 官方 main 和 universe。升级前可用 `apt-get -s upgrade` 审核。未安装 Armbian BSP、flash-kernel、发行版内核或 U-Boot 更新包，偏好规则限制引导相关包，FAT 默认只读。手工 root 写盘、其它软件源或主动升级引导仍可能绕过。内核和固件安全更新应定期检查并重新构建，在备用卡试用后替换。
