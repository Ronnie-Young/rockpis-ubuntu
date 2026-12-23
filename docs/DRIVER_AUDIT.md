# GW2 驱动与模块审计（ROCK Pi S V1.3）

## 1. 结论与范围

本审计处理原厂 Ubuntu 20.04 镜像中的 **776 个 `.ko`**，并给出 GW2 的处置决定。GW1 模块清单为 156 项，GW2 的预期模块清单为 **405 项（新增 249）**；最终配置中 `=m` 从 164 增至 411。结果完整写入 `docs/module-review.csv`（776 数据行 + 1 表头）；原 CSV 的前两列（`radxa_ko`、`gw1_basename_candidates`）逐行保留，后五列均已填写。

- 轮次：GW2，目标内核 `6.18.70-rockpis-v13-gw2`，ARM64。
- 起点：`configs/gw1.config`（GW1 验证包原文），旧镜像只作“原厂曾提供什么功能”的证据，不作配置基线。
- 目标配置：本轮以 Linux 6.18.70 的 Kconfig 对 `configs/gw1.config`、`configs/gateway.config`、`configs/expansion.config` 合并结果做静态核对（已补入 `CONFIG_BRIDGE_NETFILTER=m`）；仓库交付的是可复现的 `configs/` 输入，不依赖临时文件。
- 增量输入：`configs/expansion.config`、`expansion.required`、`expansion.modules`；另外读取了 `reference/radxa-4.4.config`、`gw1-6.18.70.config`、`config-delta.csv`、`focus.csv`、`radxa.modules`、`gw1.modules`、`gw1.packages.tsv`、`radxa.packages`、`gw1.firmware.sha256`。
- 源码证据：Linux 6.18.70（`scripts/kernel.sh` 固定下载并校验的 tarball）的 Kconfig/Makefile 与驱动源码；核对了 `obj-$(CONFIG_*)`、组合对象、`MODULE_ALIAS*`、`MODULE_FIRMWARE` / `request_firmware` 调用。

**没有在 ROCK Pi S 实物上运行本审计。** 下文把“符号已配置/已编译/已装入 rootfs”和“板上有该硬件且驱动工作”严格分开。未验证的 USB/SDIO 设备 ID 不写成已验证事实。

## 2. 方法与判定枚举

1. 从旧模块路径取 basename，去掉 `.ko`；用手工维护的 6.18 Makefile 对象→`CONFIG_*` 映射确定候选符号。
2. 对候选同时核对：GW1 模块清单、GW2 expansion 模块清单、GW1 配置、GW2 最终配置。`=y` 与 `=m` 区分“内建”和“模块”；`n`/未出现的符号不当作相等。
3. 对 6.18 已经没有 line、已经改名、已经合并进父模块的模块，读取 Makefile/Kconfig/源码后逐族人工归类（详见第 4、6 节）。不因文件名或 `.ko` 数量相同就判为同功能。
4. 仅对**确实在最终配置中**的符号写 `本轮新增`；`n` 的符号写 `明确暂缓`、`不适配` 或 `移除且无替代`，并说明原因。`gw2_driver_or_module` 写实际模块名或 `built-in`、`无`，`test_id` 只引用第 3 节列出的真实入口。
5. 旧 4.4 的模块、旧 `.config` 和私有 vendor 目录都不是 6.18 的编译输入。

| 决定 | 含义 | 行数 |
|---|---|---:|
| 保留 | GW1 已有同名/同路径模块，GW2 最终仍为 `=m` | 67 |
| 已内建 | 旧为 `.ko`，GW2 最终为 `=y`（vmlinux/内建对象） | 19 |
| 已模块化 | 旧为内建、GW2 改为 `=m` 的功能 | 0 |
| 本轮新增 | GW1 没有，GW2 expansion 新增 `=m` 模块 | 130 |
| 改名或合并 | 旧模块改名，或已并入另一个模块/父模块的内建子对象 | 41 |
| 明确暂缓 | 6.18 有 Kconfig 可选项但本轮明确不启用 | 415 |
| 不适配 | 板上没有对应总线/SoC/用途，或按安全策略不启用 legacy 后端 | 75 |
| 移除且无替代 | 6.18 源码/符号已不存在；或旧格式已废弃且无兼容替代 | 29 |
| 证据不足 | 无法判断的硬件 ID；本轮无行使用（未知项写入 reason） | 0 |

`已模块化` 和 `证据不足` 是合法枚举，但输入全是旧 `.ko`，没有“旧内建→新模块”的条目；无法验证的细节写在 `reason`/`test_id` 中，不虚构行级结论。

### 按功能族的闭合表

| 功能族 | 行数 | 保留 | 已内建 | 本轮新增 | 改名或合并 | 明确暂缓 | 不适配 | 移除且无替代 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| netfilter（nft/x_tables/legacy ip_tables） | 238 | 28 | 4 | 21 | 30 | 101 | 52 | 2 |
| 人机接口：HID/input | 94 | 1 | 10 | 1 | 0 | 81 | 0 | 1 |
| 路由/L2/隧道 | 67 | 2 | 6 | 28 | 0 | 28 | 1 | 2 |
| USB 串口/蜂窝 | 50 | 5 | 0 | 5 | 0 | 40 | 0 | 0 |
| 无线（含蓝牙以外 Wi-Fi） | 42 | 0 | 0 | 13 | 4 | 13 | 4 | 8 |
| 存储：block/md/dm | 41 | 0 | 1 | 13 | 0 | 22 | 0 | 5 |
| USB 主机网络 | 35 | 0 | 0 | 18 | 0 | 17 | 0 | 0 |
| USB gadget | 32 | 14 | 0 | 0 | 0 | 18 | 0 | 0 |
| legacy framebuffer/staging | 30 | 0 | 0 | 0 | 1 | 28 | 0 | 1 |
| 媒体（V4L2/DVB/USB video） | 24 | 0 | 0 | 0 | 0 | 18 | 0 | 6 |
| USB core/storage/other | 21 | 5 | 0 | 3 | 0 | 13 | 0 | 0 |
| sound | 20 | 4 | 0 | 4 | 0 | 12 | 0 | 0 |
| 1-Wire | 17 | 3 | 0 | 0 | 0 | 12 | 0 | 2 |
| 文件系统 | 17 | 1 | 0 | 10 | 2 | 4 | 0 | 0 |
| MTD | 16 | 0 | 0 | 0 | 0 | 0 | 16 | 0 |
| PPS/SCSI/switch 等 | 9 | 0 | 0 | 5 | 0 | 2 | 0 | 2 |
| kernel libs/helpers | 9 | 3 | 2 | 3 | 0 | 1 | 0 | 0 |
| crypto/async | 8 | 0 | 0 | 6 | 0 | 2 | 0 | 0 |
| 蓝牙核心/连接器/杂项 | 4 | 1 | 0 | 0 | 0 | 3 | 0 | 0 |
| 其他 SoC/总线（BCMA/SSB） | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 |
| **合计** | **776** | **67** | **19** | **130** | **41** | **415** | **75** | **29** |

> 说明：这个族表按模块路径归族，用来展示覆盖率；`docs/module-review.csv` 的每行 reason 是单行可查的最终依据。

## 3. 测试入口与 test_id

其他代理拥有测试脚本；本审计只引用以下实际入口，不伪造 PASS：

| test_id | 入口/含义 | 行数 |
|---|---|---:|
| `static:rockpis-check` | `sudo rockpis-check`（默认只读静态核对；`--full` 才做在线/匿名 I/O） | 121 |
| `active:gateway-test` | `sudo rockpis-gateway-test`（私有 netns 的 TPROXY/REDIRECT/守卫） | 51 |
| `active:driver-test --network` | `sudo rockpis-driver-test --network`（私有 netns；WireGuard、VLAN、bridge+veth、CAKE/IFB/ingress、vcan CAN_RAW） | 10 |
| `active:driver-test --storage` | `sudo rockpis-driver-test --storage`（新 tmpfs 文件 + 新空闲 loop 的 exFAT RW/RO） | 1 |
| `manual:usb-net` | 板上实测 USB 网卡热插拔/收包（不自动改 WAN） | 18 |
| `manual:usb-wlan` | 板上实测 USB WLAN，需对应芯片与固件 | 16 |
| `manual:onboard-wlan` | 板上实测 SDIO 板载 WLAN（RTL8723DS） | 1 |
| `manual:usb-serial` | 板上实测 USB 串口/蜂窝数据路径 | 6 |
| `manual:usb-storage` | 板上实测 USB 存储/UAS/读卡器 | 2 |
| `manual:usb-audio` | 板上实测 USB 音频/MIDI | 4 |
| `manual:usb-video` | 板上实测 UVC 输入摄像头 | 0 |
| `manual:storage` | 手工挂载/组盘/加密/网络文件系统；本轮无专用活动脚本 | 27 |
| `manual:peripherals` | 1-Wire/PPS/GNSS/传感器等需要实物 | 1 |
| `manual:display` | OLED/DRM 小屏需要实物 | 1 |
| `manual:other` | 其他手动验证 | 0 |
| `none` | 未构建/不适用/已移除，无运行测试；不是 PASS | 517 |

`manual:*` 是“应有但本环境没有硬件/未执行”的标记。`static:rockpis-check` 只证明文件和配置的对象存在；不能替代加载、alias 绑定或实物 I/O 验证。

## 4. 最高优先级功能族的符号/模块/固件/工具映射

以下“模块”来自 `configs/expansion.modules` 与 `reference/gw1.modules`；“工具”指 GW1 已装或本轮选定的 Ubuntu 包，不把计划写成已安装。

### 4.1 USB 第二网口（主机方向）

- **符号（最终为 m）**：`USB_USBNET`、`USB_RTL8152`、`USB_RTL8150`、`USB_LAN78XX`、`USB_NET_AX8817X`、`USB_NET_AX88179_178A`、`USB_NET_SMSC75XX`、`USB_NET_SMSC95XX`、`USB_NET_CDCETHER`、`USB_NET_CDC_NCM`、`USB_NET_CDC_EEM`、`USB_NET_RNDIS_HOST`、`USB_NET_DM9601`、`USB_NET_SR9700`、`USB_NET_SR9800`；`USB_RTL8153_ECM=m` 由 Kconfig 选出。`USB_NET_CDC_SUBSET`、`USB_NET_NET1080`、`USB_NET_ZAURUS` 明确 n。
- **模块**：`usbnet`、`r8152`、`r8153_ecm`、`rtl8150`、`lan78xx`、`asix`、`ax88179_178a`、`smsc75xx`、`smsc95xx`、`cdc_ether`、`cdc_ncm`、`cdc_eem`、`rndis_host`、`dm9601`、`sr9700`、`sr9800` 等。
- **旧库存里未纳入的 USB 网卡**：catc、ch9200、cx82310_eth、gl620a、hso、int51x1、ipheth、kalmia、kaweth、lg-vl600、mcs7830、pegasus、plusb、sierra_net、zaurus 等，判为 `明确暂缓`（Kconfig 存在但不在本轮优先级清单），没有把它们写成已支持。
- **固件**：r8152 使用 `rtl_nic/rtl8153a-2/3/4`、`rtl8153b-2`、`rtl8153c-1`、`rtl8156a-2`、`rtl8156b-2`（具体芯片变体可选/按需）；其余上述 USB 网卡源码没有 `request_firmware`，为无固件驱动。GW1 的 `linux-firmware-realtek` 已含全部 `.zst`。
- **用户工具/默认**：`iproute2`（已装）与 `ethtool`（已装）足够；不修改 `end0`、不把新接口绑为 WAN、不自动 DHCP、不新增服务。
- **测试**：`manual:usb-net` 热插拔/收包；`static:rockpis-check` 核对模块/alias；不将“有模块”写成“有实测网速”。

### 4.2 蜂窝与 USB 串口

- **符号（m，本轮新增）**：`USB_WDM`、`USB_NET_CDC_MBIM`、`USB_NET_QMI_WWAN`、`USB_NET_HUAWEI_CDC_NCM`、`USB_SERIAL_OPTION`、`USB_SERIAL_QUALCOMM`、`USB_SERIAL_SIERRAWIRELESS`、`USB_SERIAL_SIMPLE`；隐藏选择 `USB_SERIAL_WWAN`。已有并保留：`USB_ACM`、`USB_SERIAL_CP210X`、`USB_SERIAL_CH341`、`USB_SERIAL_FTDI_SIO`、`USB_SERIAL_PL2303`。
- **模块**：`cdc-wdm`、`cdc_mbim`、`qmi_wwan`、`huawei_cdc_ncm`、`option`、`qcserial`、`sierra`、`usb-serial-simple`、`usb_wwan`，以及原有的 `cdc-acm`、`cp210x`、`ch341`、`ftdi_sio`、`pl2303`。
- **固件**：这些内核数据路径没有通用 `MODULE_FIRMWARE`；USB modem 常另有厂商固件/加载器，本镜像不枚举、不冒充覆盖。无固件文件即无服务启动。
- **用户工具/默认**：没有 ModemManager、usb_modeswitch、wvdial、libqmi/libmbim 用户态、SIM/APN 或自动拨号；不安装额外守护进程。需要拨号时应另行评估用户态与 SIM/APN 配置。
- **测试**：`manual:usb-serial`；静态用 `rockpis-check`。无硬件时不记 PASS。

### 4.3 L2、路由与隧道

- **符号（m）**：`VLAN_8021Q`、`BRIDGE`、`MACVLAN`、`IPVLAN`、`IPVLAN_L3S=y`、`BONDING`、`NET_TEAM`、`DUMMY`、`VXLAN`、`PPP`、`PPPOE`、`PPP_ASYNC`、`PPP_SYNC_TTY`、`PPP_DEFLATE`、`PPP_BSDCOMP`、`PPP_MPPE`、`NET_IPGRE_DEMUX`、`NET_IPGRE`、`NET_IPIP`、`IPV6_TUNNEL`、`IPV6_GRE`、`XFRM_USER`、`XFRM_INTERFACE`、`INET_ESP`、`INET6_ESP`、`INET_AH`、`INET6_AH`、`INET6_IPCOMP`。
- **布尔/隐藏**：`BRIDGE_VLAN_FILTERING=y`、`BRIDGE_IGMP_SNOOPING=y`、`BRIDGE_NETFILTER=m`（新补入，模块 `br_netfilter`）、`NF_TABLES_BRIDGE=m`、`NFT_BRIDGE_META=m`、`NFT_BRIDGE_REJECT=m`、`NF_CONNTRACK_BRIDGE=m`、`NF_TABLES_NETDEV=y`、`NF_TABLES_ARP=y`、`STP=m`、`LLC=m`、`NET_IPGRE*` 选择 `NET_IP_TUNNEL` 等。
- **IPv4/IPv6 组播**：`IP_MROUTE=y`、`IP_MROUTE_MULTIPLE_TABLES=y`、`IPV6_MROUTE=y`、`IPV6_MROUTE_MULTIPLE_TABLES=y`。
- **用户工具/边界**：`ip`/`bridge`/`tc`（iproute2，已装）；`pppd` 等 PPPoE 拨号用户态不在 GW1 包清单，不能只凭内核模块运行 PPPoE。不默认创建 bridge/VLAN/bond/VXLAN，不自动路由。
- **测试**：`active:driver-test --network`（VLAN、bridge+veth、WG 等隔离测试）；nft bridge 由 `active:gateway-test` 的私有 netns/规则验证覆盖其基础表达式，但**未做真实桥接路由器验收**。eBPF/iptables 风格桥过滤不启用：`BRIDGE_NETFILTER=m` 提供 `br_netfilter`，但 `ebtables` legacy 与 `BRIDGE_NF_EBTABLES` 均未启用。

### 4.4 流量控制与容器网络

- **新增符号**：`NET_SCH_HTB`、`NET_SCH_FQ_CODEL`、`NET_SCH_FQ`、`NET_SCH_CAKE`、`NET_SCH_INGRESS`、`NET_CLS_U32`、`NET_CLS_FW`、`NET_CLS_MATCHALL`、`NET_CLS_ACT=y`、`NET_ACT_MIRRED`、`NET_ACT_GACT`、`IFB`；`CONFIG_CFS_BANDWIDTH=y`。
- **NF/连接跟踪**：`NF_CONNTRACK_EVENTS=y`、`NF_CONNTRACK_BRIDGE=m`、`NETFILTER_NETLINK_QUEUE=m`、`NETFILTER_NETLINK_LOG=m`、`NF_LOG_SYSLOG=m`、`NFT_LOG`/`NFT_QUEUE`/`NFT_HASH`/`NFT_QUOTA`/`NFT_DUP_IPV4`/`NFT_DUP_IPV6` 等。`IP_SET`（bitmap_ip、bitmap_port、hash_ip、hash_net、hash_netport、list_set）与 `IP_VS`（RR/WRR/LC/WLC/SH，TCP/UDP proto）为 m/y。
- **容器基础**：GW1 已有命名空间、`CGROUPS`、`MEMCG`、`CGROUP_PIDS`、`CGROUP_DEVICE`、`CGROUP_BPF`、`OVERLAY_FS=m`、`SECCOMP=y`、`SECCOMP_FILTER=y`、`VETH=m`；本轮只补 `CFS_BANDWIDTH=y`。无 Docker/containerd/Kubernetes、无额外 firewall 服务；不默认安装 qdisc。
- **用户工具/边界**：`tc` 在 iproute2 中；`ipset`、`ipvsadm` 不在 GW1 包列表，因此 IPSet/IPVS 的配置工具需另行评估。CAKE/IFB 的 CPU、温度、吞吐、延迟没有目标板数据，不报性能结论。
- **测试**：`active:driver-test --network` 覆盖 CAKE/IFB/ingress 的创建/撤销；静态核对 IPSet/IPVS 模块和符号；`active:gateway-test` 覆盖 nft 基础路径。

### 4.5 无线与蓝牙

- **保留（GW1 已有）**：`CFG80211=m`、`MAC80211=m`、`RTW88=m`、`RTW88_CORE=m`、`RTW88_SDIO=m`、`RTW88_8723X=m`、`RTW88_8723D=m`、`RTW88_8723DS=m`、`BT=y`、`BT_HCIUART=m`、`BT_HCIUART_RTL=y`、`BT_HCIUART_3WIRE=y`（板载 H5/3-wire）、`BT_HCIUART_SERDEV=y`、`BLUETOOTH` 与 `btrtl`。
- **本轮新增（m）**：`RTL8XXXU`、`RTL8192CU`、`RT2X00`、`RT2800USB`（含 RT3573/RT53xx/RT55xx）、`MT7601U`、`ATH9K_HTC`（含 ATH9K_HW/COMMON、ATH_COMMON）、`BT_RFCOMM`、`BT_HIDP`、`BT_HCIBTUSB`（选入 BCM/Intel/RTL USB 支持）等。`RTL8XXXU_UNTESTED=n` 保持不变；`ATH9K`（PCI/PCIe）与 `ATH10K` 不启用。
- **模块**：`rtl8xxxu`、`rtl8192cu`、`rtlwifi`、`rtl_usb`、`rtl8192c-common`、`rt2800usb`、`rt2800lib`、`rt2x00lib`、`rt2x00usb`、`mt7601u`、`ath9k_htc`、`ath9k_hw`、`ath9k_common`、`ath`；蓝牙 `btusb`、`btbcm`、`btintel`、`rfcomm`、`hidp`。
- **固件**：见第 5 节和 `configs/firmware.map`。板载 SDIO Wi-Fi 用 `rtw88/rtw8723d_fw.bin`；板载 UART 蓝牙需要 `rtl_bt/rtl8723ds_fw.bin` + `rtl_bt/rtl8723ds_config.bin`（GW1/GW2 由 `manifests/rtl8723ds.sha256` 固定并装入）。USB RTL 用 `rtlwifi/*`、`rtl_bt/*`；rt2800usb 用 `rt2870.bin`；mt7601u 用 `mt7601u.bin`；ath9k_htc 用 `ath9k_htc/htc_7010-1.4.0.fw` 与 `htc_9271-1.4.0.fw`。
- **用户工具/默认**：`iw`、`rfkill`（已装）；没有 wpa_supplicant 之外的 AP 服务；不伪造公共 MAC、不替换板载 `rtw88`、不做默认无线连接。板载无线/蓝牙仍按 UART4/SDIO pinmux 与现有 DT 走，不增加新 DT 节点。
- **测试**：`manual:usb-wlan`、`manual:onboard-wlan` 与 `manual:bluetooth`；`static:rockpis-check` 核对 firmware/module。`RTL8XXXU_UNTESTED=n` 的原因见第 6 节。

### 4.6 文件系统与块设备

- **本轮新增 m**：`EXFAT_FS`、`NTFS3_FS`、`F2FS_FS`、`BTRFS_FS`、`FUSE_FS`、`SQUASHFS`、`NFS_FS`、`NFS_V3`、`NFS_V4`、`CIFS`、`MD`、`BLK_DEV_MD`、`MD_RAID0/1/10/456`、`BLK_DEV_DM`、`DM_CRYPT`、`DM_SNAPSHOT`、`DM_VERITY`、`DM_THIN_PROVISIONING`、`BLK_DEV_NBD`、`ISCSI_TCP`、`CHR_DEV_SG`、`USB_UAS`、`USB_STORAGE_REALTEK`。
- **布尔/隐藏**：`SQUASHFS_XZ/ZSTD/LZ4/LZO=y`、`NFS_V4_1=y`、`NFS_V4_2=y`、`CIFS_XATTR=y`；NFS 选择 `LOCKD=m`、`SUNRPC=m`、`GRACE_PERIOD=m`、`NFS_COMMON=y`、`PNFS_*`、`RPCSEC_GSS_KRB5=m`，CIFS 选择 `SMBFS=m`、`NLS_UCS2_UTILS=m`；MD/DM 选择 `MD_BITMAP*`、`DM_BUFIO`、`DM_BIO_PRISON`、`DM_PERSISTENT_DATA`、`RAID6_PQ`、`XOR_BLOCKS` 与 async/加密辅助模块。
- **保留**：`EXT4_FS=y`、`FAT_FS=y`、`VFAT_FS=y`、`USB_STORAGE=m`、`SCSI=y`、`BLK_DEV_SD=m`、`BLK_DEV_LOOP=m`、`OVERLAY_FS=m`；`NLS=y`、`NLS_UTF8=y`、`NLS_CODEPAGE_437=y`、`NLS_DEFAULT="iso8859-1"`、`FAT_DEFAULT_IOCHARSET="iso8859-1"`、`EXFAT_DEFAULT_IOCHARSET="utf8"`。
- **明确不启用**：`NFSD`（服务端）、`NFS_V2`、`CIFS_ALLOW_INSECURE_LEGACY`（禁止 SMB1）、`CIFS_STATS2`、`CIFS_DEBUG`。不启用 NFS/Samba/iSCSI 服务；不自动挂载或自动组盘。`NFSD`、`NFS_V2` 仍在 row 中记为 `明确暂缓`，不把“未启用”说成“已支持”。
- **用户工具**：本轮只新增 `exfatprogs`（`mkfs.exfat`、`fsck.exfat`；`mount -t exfat` 由 util-linux 的 mount 调用内核）。`btrfs-progs`、`nfs-common`、`cifs-utils`、`mdadm`、`cryptsetup`、`lvm2`、`open-iscsi`、`nbd-client`、`sg3-utils` 均未安装；本轮不把它们伪装成“已具备用户态”。若需要实际组 RAID/LUKS/NFS/CIFS/iSCSI，需另行决定用户态包。
- **测试**：`active:driver-test --storage` 只对**新建 tmpfs 中的小文件 + 新分配的裸 loop**做 exFAT 创建/读写/只读重挂/清理，绝不对 `/dev/mmcblk*`、`/dev/sd*`、已有 loop 或用户设备执行 mkfs/fsck。没有安全 loop 环境时 SKIP。NFS/CIFS/Btrfs/F2FS/NTFS3 等无专办脚本，标 `manual:storage`，未执行不记 PASS。

### 4.7 音视频、输入、授时与低速外设

- **媒体/摄像头输入**：`MEDIA_SUPPORT=m`（`MEDIA_SUPPORT_FILTER=y`、`MEDIA_CAMERA_SUPPORT=y`、`MEDIA_USB_SUPPORT=y`、`MEDIA_CONTROLLER=y`、`MEDIA_SUBDRV_AUTOSELECT=y`、`MEDIA_HIDE_ANCILLARY_SUBDRV=y`）、`VIDEO_DEV=m`、`USB_VIDEO_CLASS=m`、`USB_VIDEO_CLASS_INPUT_EVDEV=y`，隐藏选择 `UVC_COMMON`、`VIDEOBUF2_CORE/V4L2/MEMOPS/VMALLOC`、`V4L2_ASYNC`、`V4L2_FWNODE`、`VIDEO_V4L2_I2C` 等。仅 UVC 输入；**没有 UVC gadget**（`USB_CONFIGFS_F_UVC` 明确 n），不是摄像头输出。
- **人机输入**：`INPUT_EVDEV=y`、`INPUT_MISC=y`、`KEYBOARD_GPIO=m`、`INPUT_GPIO_ROTARY_ENCODER=m`、`HID_MULTITOUCH=m`。其余厂商专用 HID/鼠标/触摸屏驱动为 `明确暂缓`，没有猜测板载 i2c/spi 地址。
- **音频**：GW1 的 `SND_USB_AUDIO=m`、`SND_USB_AUDIO_USE_MEDIA_CONTROLLER=y`、`SND_RAWMIDI`、`SND_HWDEP`、`SND_PCM*`、`SND_SOC*` 保留；新增 `SND_SEQUENCER=m` 及 `snd-seq*` 模块；`SND_SEQ_DUMMY`、`SND_HRTIMER` 未启用。
- **RTC/PPS/GNSS**：`RTC_DRV_PCF8563=m`、`RTC_DRV_HYM8563=m`、`RTC_DRV_DS1307=m`（DS3231 通过 `rtc-ds1307` 的 compatible 支持）；`PPS_CLIENT_GPIO=m`、`PPS_CLIENT_LDISC=m`；`GNSS=m`、`GNSS_SERIAL=m`、`GNSS_MTK_SERIAL=m`、`GNSS_UBX_SERIAL=m`。`NTP_PPS` 因 `NO_HZ_COMMON=y` 在 Kconfig 不可见，不能把内核 PPS 消费写成已启用。
- **USB 监控**：`USB_MON=m`（`usbmon`）。
- **已有传感器/1-Wire 不回退**：GW1 的 `W1=m`、`W1_MASTER_GPIO=m`、`W1_SLAVE_THERM=m`、`IIO=y`、`IIO_TRIGGER=y`、`SND_SOC_ROCKCHIP` 等仍为 m/y。新增 `RTC_DRV_HYM8563`/`PCF8563`、`HID_MULTITOUCH`、`SND_SEQUENCER` 不修改板级 DTS pinmux。
- **默认/测试**：无自动录音、抓帧、RTC 作为时钟源、GNSS 订阅或蓝牙配对；`manual:usb-video`、`manual:usb-audio`、`manual:peripherals`。没有传感器/外设时不记 PASS。

## 5. 固件与设备 ID 证据

固件细表由 rootfs-verify 维护在 `configs/firmware.map`；以下是本审计独立核对过的要点（来源：Ubuntu 26.04 快照的 Packages 索引与实际 `.deb` 的 `data.tar` 文件列表、6.18.70 驱动源码的 `MODULE_FIRMWARE`/`request_firmware`、GW1 的 `gw1.firmware.sha256`）。

| 驱动/符号 | 源码请求路径（已核对） | Ubuntu 包 | 必要性/边界 |
|---|---|---|---|
| r8152 (`USB_RTL8152`) | `rtl_nic/rtl8153a-2/3/4.fw`, `rtl8153b-2.fw`, `rtl8153c-1.fw`, `rtl8156a-2.fw`, `rtl8156b-2.fw` | `linux-firmware-realtek`（GW1 已装） | 变体相关/可选增强；不是每个适配器都需要或都有匹配文件 |
| rtl8xxxu (`RTL8XXXU`) | `rtlwifi/rtl8723aufw_{A,B,B_NoBT}.bin`, `rtl8188eufw.bin`, `rtl8192cufw_{A,B,TMSC}.bin`, `rtl8192eu_nic.bin`, `rtl8723bu_nic.bin`, `rtl8188fufw.bin`, `rtl8710bufw_{SMIC,UMC}.bin`, `rtl8192fufw.bin` | `linux-firmware-realtek` | 对应支持设备的必需固件；`rtl8723bu_bt.bin` 被 MODULE_FIRMWARE 声明但固定 realtek 包与 GW1 列表没有，标 unknown，不另称支持 |
| rtl8192cu (`RTL8192CU`) | `rtlwifi/rtl8192cufw.bin`, `_A`, `_B`, `_TMSC` | `linux-firmware-realtek` | 对应 8192C USB 设备的必需固件；与 rtl8xxxu 共享路径，不是两个冲突模块同时绑定同一 ID（见第 6 节） |
| rtw88_8723ds (`RTW88_8723DS`) | `rtw88/rtw8723d_fw.bin` | `linux-firmware-realtek` | **板载 SDIO Wi-Fi 必需**；GW1 已装 `.zst`，GW2 延续 |
| rt2800usb (`RT2800USB`) | `rt2870.bin` | `linux-firmware-mediatek`（GW2 新） | 对应芯片必需；包内另有 rt3070/rt3290 等，不说明全部已用 |
| mt7601u (`MT7601U`) | `mt7601u.bin`（根路径；源码常量） | `linux-firmware-mediatek` | 必需；包也带 `mediatek/mt7601u.bin.zst`，驱动请求的是根路径 |
| ath9k_htc (`ATH9K_HTC`) | `ath9k_htc/htc_7010-1.4.0.fw`, `ath9k_htc/htc_9271-1.4.0.fw` | `firmware-ath9k-htc`（GW2 新） | AR7010/AR9271 对应必需；文件名/版本来自 `hif_usb.h`，不是猜测 |
| 板载 UART 蓝牙 (`BT_HCIUART_RTL`) | `rtl_bt/rtl8723ds_fw.bin`, `rtl_bt/rtl8723ds_config.bin` | 由 `manifests/rtl8723ds.sha256` 固定的 firmware 资产（GW1 已装入） | **必需**；固定 Ubuntu realtek 拆分包没有 8723ds 两个文件，不能假装由它提供；`scripts/rootfs.sh` 已按清单安装并校验 |
| USB 蓝牙 (`BT_HCIBTUSB` + RTL/BCM/Intel) | 动态 `rtl_bt/*`, `brcm/BCM*.hcd`, `intel/ibt-*` | 只有 realtek 的 `rtl_bt/*` 在 GW1；BCM/Intel firmware 包 **未安装** | RTL 变体可选/按芯片；BCM/Intel 只到“驱动可构建”，不声称完整支持 |
| 无固件的新驱动 | usbnet/asix/ax88179/lan78xx/smsc*/dm9601/sr9700/sr9800/cdc_*/qmi/mbim/option/qcserial/sierra/usb_wwan、exfat/ntfs3/f2fs/btrfs/overlay/nfs/cifs、wireguard、CAN/VCAN/GS_USB、I2C/GPIO/PWM/EEPROM、DRM ssd130x、UVC 等 | 不适用 | 源码中没有对应 `request_firmware`；不把“无固件”写成“已实测” |

内核已启用 `FW_LOADER_COMPRESS_ZSTD=y`（还有 XZ），所以 `NAME.zst` 能满足对 `NAME` 的请求；板载 `rtl8723ds` 两文件在 GW1 是未压缩原始文件。`CONFIG_EXTRA_FIRMWARE=""`，没有把固件塞进 Image。把整个 `linux-firmware` 大包塞进去不符合本审计的方案；不过 `linux-firmware-mediatek` 本身也含大量非所需 MediaTek 固件，后续若要减小镜像，应基于本表和许可证单独裁剪，而不是改变映射逻辑。

## 6. 重复匹配与冲突处理

1. **RTL8XXXU vs RTL8192CU（USB）**：两条主线路径都能匹配 Realtek 8xxx USB。本轮同时 `RTL8XXXU=m` 与 `RTL8192CU=m`，但把 **`RTL8XXXU_UNTESTED=n`**。这使 rtl8xxxu 不接管它标记为 untested 的 8192C 设备 ID；那些 ID 交给 `rtl8192cu`。`rtl8xxxu` 还覆盖 8188EU/8188FU/8723BU 等不在该隐藏门内的设备表（已核对 `core.c` 的 `#ifdef CONFIG_RTL8XXXU_UNTESTED` 边界）。这是配置层去重，**不是逐 USB ID 的绑定实测**。
2. **rtlwifi 固件共享**：`rtl8192cu` 与 `rtl8xxxu` 都引用 `rtlwifi/rtl8192cufw*.bin`；这是正常共享只读固件，并不表示两个驱动同时绑定同一设备。`linux-firmware-realtek` 只需一份。
3. **原厂 vendor 驱动替换**：`8188eu.ko`、`8188fu.ko`、`8723bu.ko` 不再作为 vendor 模块；`8188eu/fu/8723bu` 归 rtl8xxxu，`8723ds.ko` 归主线 `rtw88_8723ds`。`rtlwifi` 与 `rtw88` 是不同芯片族（8192C USB vs 8723DS SDIO），均保留不互抢板载 SDIO。原厂 `bcmdhd.ko` 面向 Broadcom SDIO，**不适配**本板 RTL8723DS，不因其文件名而保留。
4. **ath9k/ath9k_htc**：PCI/PCIe 的 `ath9k.ko` 没有可用总线；USB 的 `ath9k_htc` 本轮新增。两者不冲突。`ath10k`、`wcn36xx` 也不属本板总线，明确不启用。
5. **rt2800usb vs rt2500usb/rt73usb**：只有 rt2800usb 本轮启用；后两者仍为 Kconfig n。`rt2x00` 公共库由 rt2800usb 选择。rt2800usb 固件是 `rt2870.bin`；包里的 `rt3290.bin` 用于未启用的 PCI 驱动，不声称支持。
6. **nft 与 xtables**：`nft_tproxy`/`nft_socket`/`nft_redir` 是原生 nft 表达式，`xt_TPROXY`/`xt_socket`/`xt_REDIRECT` 是 iptables-nft 兼容路径；两者同时保留是**有意的**，不会启用 legacy ip_tables 后端。`NF_NAT_REDIRECT=y` 是 `nf_nat` 内建子功能，没有独立 `nf_nat_redirect.ko`。`NF_TABLES_BRIDGE` 的桥家族支持并入 `nf_tables.ko`；`BRIDGE_NETFILTER=m` 的 `br_netfilter` 是另一个独立对象，两个职责不同（不是重复驱动）。
7. **蓝牙方向**：板载 UART 蓝牙走 `hci_uart` + `btrtl`（H5/3-wire），USB 蓝牙走 `btusb`；设备表不同，互不替代。BCM/Intel USB 固件未装入，因而只声明驱动/符号存在，不声明这些适配器完整可用。

## 7. 不适配、已移除与暂缓的具体依据

- **不适配（75 行）**：MTD 16 行（V1.3 走 SD/eMMC，DTB 无并行 NAND/CFI 节点）；legacy ip_tables/ip6_tables/arp_tables/ebtables 共 52 行（任务明确禁止 `IP_NF_IPTABLES`、`IP6_NF_IPTABLES`、`NETFILTER_XTABLES_LEGACY`，避免第二套规则后端）；PCIe/其他 SoC：`ath9k`、`ath10k`、`wcn36xx`、`bcmdhd`、`bcma`、`ssb`；同步串行 WAN 的 `eql`。这些不是“已弃用”批量填充，每行 reason 给出具体总线/后端/上游原因。
- **移除且无替代（29 行）**：6.18 树中已无源码/符号的 `cpia2`、`stkwebcam`、`zr364xx`、旧 `videobuf`、旧 NTFS、`lib80211*`、MD multipath、DM faulty、dm-cache cleaner/mq、旧 `fbtft fb_watterott`、cryptoloop、pppolac/pppopns、ar5523/hostap/rndis_wlan/zd1201、w1_bq27000/w1_ds2760、switch_class/gpio、hid-thingm、ipt_CLUSTERIP、xt_quota2。每个都有“旧 .ko 存在、6.18 无对应”的具体说明；现代替代（如 NTFS3/dm-crypt/nft quota）不会被写成同一 ABI 的替代。
- **明确暂缓（415 行）**：Kconfig 在 6.18 仍存在但最终 n 的可选项，主要族：USB 串口厂商驱动 40、fbtft 28、USB gadget 18、额外 USB 网卡 17、IPSet/IPVS 可选策略 16、USB 存储旧桥 12、额外 W1 slaves 10、鼠标/触摸 9、旧媒体/DVB 18、旧 USB gadget 18 等。它们不被算作“已恢复”。如果以后要纳入，先按族给出 Kconfig 依赖、模块/固件/工具和体积，再单独改变 config。
- 旧 4.4 中大量 HID 厂商驱动在 6.18 是 y 或 n；y 的 9 个 HID 驱动已记为 `已内建`，n 的其余 HID 为 `明确暂缓`。没有把所有 HID 都宣称“保留”。

## 8. 未知、边界与未执行

- 没有任何 USB 网卡/串口/无线/摄像头/存储的实际热插拔记录；`manual:*` 全部未执行。`static:rockpis-check` 能确认模块/固件/符号存在，但不是硬件验收。
- 未对具体 USB 设备 ID 与固件的逐项配对做实物验证（尤其 RTL8XXXU 的 tested/untested 边界、mt7601u 与 rt2800usb 的变体、r8152 的 `rtl_nic` 变体、USB BT BCM/Intel 的固件缺口）。`gw1.firmware.sha256` 只证明 GW1 文件存在，不证明每个可能的固件请求都能满足。
- 未运行性能/温度/功耗或 24 小时稳定性测试；CAKE、WireGuard、USB 网速均无可引用数字。
- 未验证 `w1_therm` 的实物读数、RTC 断电保持、PPS 边沿、GNSS 卫星、CAN 适配器、OLED 显示与 UVC 摄像头。相关驱动只是配置/构建层审计。
- 未新增任何 udev、sysfs 或 systemd 自动加载/自动启动规则；未修改既有 DT pinmux。若目标板已有自动加载行为，应另按 `rockpis-check`/板端日志核对，而不是由本表推断。
- 本表没有把 GW1 firmware 清单当作 GW2 固件清单；GW2 新增包和板载 8723ds 资产需要由 rootfs 构建/验证器重新校验。

## 9. 复核命令与输出

在工程根目录执行（不依赖参考 ZIP，只依赖仓库内已提交的 CSV 和固定配置）：

```bash
python3 - <<'PY'
import csv
rows = list(csv.DictReader(open('docs/module-review.csv', newline='', encoding='utf-8')))
allowed = {'保留','已内建','已模块化','本轮新增','改名或合并','明确暂缓','不适配','移除且无替代','证据不足'}
assert len(rows) == 776, len(rows)
assert all(r['decision'] in allowed for r in rows)
for c in ('decision','gw2_symbols','gw2_driver_or_module','test_id','reason'):
    assert all(r[c].strip() for r in rows), c
assert all(len(r) == 7 for r in rows)
print('rows=776 header=1 decisions=closed filled=5/5')
PY
```

预期输出：

```
rows=776 header=1 decisions=closed filled=5/5
```

`gw1_basename_candidates` 为空的 709 行是原输入的真实空白（表示 4.4 模块名在 GW1 清单中没有同名候选，不是漏填）；审计只对新增的 5 列要求非空。`docs/module-review.csv` 使用 UTF-8、CSV 引号转义与 LF 行尾；`docs/package-review.csv` 同方式生成并能通过同样的 CSV/UTF-8/LF 检查（包审计摘要见 `docs/CONFIG_AUDIT.md` 第 10 节）。
