# 网络与软件包维护

下文说明出厂设置。GW2 需手动[试配单口网关并核对回退](GATEWAY.md)。不要叠加 Netplan 静态地址或第二条有线连接。

NetworkManager 使用 keyfile 配置，Netplan 指定 NetworkManager，systemd-networkd 与它的 socket 被屏蔽。默认以太网配置只匹配板载 `end0`；`no-auto-default=*` 禁止 NetworkManager 为新增 USB 网卡自动生成有线连接，避免其被自动当作第二个 WAN。新增网卡如需使用，必须由用户显式创建并启用连接。IPv4 使用 DHCP 并无限重试，IPv6 自动，systemd-resolved 负责 DNS。每个系统首次启动独立生成的 NetworkManager 身份和接口名共同决定 stable MAC。它可能与旧卡的 MAC 不同。首次开机后克隆会复制身份，请用干净镜像分别初始化。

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

`--ask` 避免将 Wi-Fi 密码留在命令历史。检查 `/sys/bus/sdio/devices/*/uevent` 与 `modinfo rtw88_8723ds`，查看 `journalctl -k -b | grep -Ei 'rtw|firmware|sdio|mmc'`。rc2 实机的 SDIO 设备已由 rtw88_8723ds 识别，固件加载成功。该次启动报告 `efuse MAC invalid, using random`。驱动的初始地址可能改变，NetworkManager 已配置 [wifi.cloned-mac-address=stable](https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/nm-settings-nmcli.html#nm-settings-nmcli.property.802-11-wireless.cloned-mac-address)。用同一连接配置联网，重启前后分别执行 `nmcli -f GENERAL.DEVICE,GENERAL.TYPE,GENERAL.HWADDR,GENERAL.STATE device show`，在板上比较连接后的地址。不要把某块板的地址写进公共镜像。

板载蓝牙走 UART4。Linux [btrtl 的 8723DS 条目](https://github.com/torvalds/linux/blob/v6.18/drivers/bluetooth/btrtl.c#L174-L180)要求固件和配置。rc2 日志中 hci0 已枚举，随后加载 `rtl_bt/rtl8723ds_fw.bin` 返回 -2。新构建按[固件清单](../manifests/SOURCES.md)同时提供该文件和 `rtl_bt/rtl8723ds_config.bin`。请用 `sudo journalctl -k -b | grep -Ei 'bluetooth|rtl_bt'` 看初始化是否完成，再用 `bluetoothctl show` 和实际配对验证。不要用 USB 版 rtl8723d 文件改名代替。

APT 使用 Ubuntu 官方 main 和 universe。升级前可用 `apt-get -s upgrade` 审核。未安装 Armbian BSP、flash-kernel、发行版内核或 U-Boot 更新包，偏好规则限制引导相关包，旧 rc8 的 FAT 默认只读，新卡的 `/boot` 随根分区可写。手工 root 写盘、其它软件源或主动升级引导仍可能绕过。内核和固件安全更新应定期检查并重新构建，在备用卡试用后替换。
