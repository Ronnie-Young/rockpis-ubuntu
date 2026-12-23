# GW2 内核配置审计

**后续补充**　初版 GW2 的统计见下表。当前 `configs/expansion.required` 增至 191 项，新增 `PERF_EVENTS=y`、`ARM_PMU=y`、`HW_PERF_EVENTS=y` 和 `ARM_PMUV3=y`。内核使用 RK3308 已有的 [Cortex-A35 PMU 节点](https://github.com/gregkh/linux/blob/v6.18.70/arch/arm64/boot/dts/rockchip/rk3308.dtsi#L136-L143) 与 [ARM PMUv3 驱动](https://github.com/gregkh/linux/blob/v6.18.70/drivers/perf/arm_pmuv3.c#L1501-L1512)。未新增常驻服务、用户态采样器或 perf 权限调整。新配置的实际派生符号以对应构建的 `config.diff` 为准。

## 1. 输入、方法与总账

本审计以最终配置为准，检查新符号的语义、隐藏依赖、模块别名、固件、用户工具和默认运行状态；不把旧 `.config` 的布尔值直接搬进 GW2。

- 基线：`configs/gw1.config`（GW1 验证包原文）。
- 增量：`configs/expansion.config`（叠加在 `configs/gateway.config` 之后）、`configs/expansion.required`、`configs/expansion.modules`。
- 最终配置：本轮用 Linux 6.18.70 Kconfig 对 `configs/gw1.config` 合并 `configs/gateway.config` 与 `configs/expansion.config` 后做 `olddefconfig` 的静态结果（由 `scripts/kernel.sh` 在构建时生成最终 `config`；含 `CONFIG_BRIDGE_NETFILTER=m`）。
- 源码：Linux 6.18.70（`scripts/kernel.sh` 固定下载并校验的 tarball）的 Kconfig、Makefile、驱动、`MODULE_ALIAS*`、`MODULE_FIRMWARE`、`request_firmware`。
- 只读对照：`reference/config-delta.csv`、`focus.csv`、`radxa-4.4.config`、`gw1-6.18.70.config`、模块与固件清单。
- 这里只解释 `CONFIG_*` 语义。配置里可能含编译器探测/构建元数据（如 `CC_IS_CLANG`、`AS_IS_LLVM`、版本字符串），不把它们当功能选择。

| 项目 | GW1 | GW2 | 备注 |
|---|---:|---:|---|
| 解析出的 `CONFIG_*` 键 | 1487 | 1840 | 新增 365，移除 12 |
| `=y` | 1234 | 1332 | 新增 y 110，移除 y 12（均为编译器元数据） |
| `=m` | 164 | **411** | **新增 247** |
| 预期模块文件（`gw1.modules` / `gw2 = GW1 ∪ expansion.modules`） | 156 | **405** | **新增 249** |
| expansion 必需项 | — | **187** | 其中 186 项是新增，`I2C_MUX=m` 在 GW1 已有 |
| GW2 新增 y/m 配置项 | — | **357** | 247 m + 110 y。包含 9 个编译器/工具链元数据位 |
| 新增的非 y/m 值 | — | 8 | 如 `EXFAT_DEFAULT_IOCHARSET="utf8"`、NFS/PPS 的整数/字符串 |
| 移除的配置键 | — | 12 | 全部为编译器/工具链能力探测，无语义 y/m 回退 |

**语义变化：**365 个新 `CONFIG_*` 键中，9 个是编译器/工具链元数据位；去掉后得到 356 个语义新键，其中 348 个 y/m（247 m + 101 y）和 8 个数值/字符串值。`expansion.required` 直接覆盖 186 个新增项（另一项 `I2C_MUX=m` 原本已启用）；其余 162 个 y/m 符号是 Kconfig `select`/默认依赖或隐藏辅助项。GW1 没有任何语义 y/m 被降为 n；8 个值变化均为编译器/版本元数据或 `LOCALVERSION` 从 gw1 改为 gw2。`config-delta.csv` 的 2070 项差异只供发现候选功能，并没有被整批应用到 GW2。

模块清单从 156 增到 405（+249），而 `=m` 配置只增 247，这是正常的：有些 Kconfig `=m` 是一个组合模块或多个 `select` 的父项，模块文件数与配置 `m` 数不会一一对应。

## 2. 必做区域一：nftables 透明代理与网关

### 2.1 保留的网关契约

`configs/gateway.config` 相对 GW1 只改 `LOCALVERSION`（`-rockpis-v13-gw1` → `-rockpis-v13-gw2`）。最终配置保留：

- `NF_TABLES=m`、`NF_TABLES_INET=y`、`NF_TABLES_IPV4=y`、`NF_TABLES_IPV6=y`；
- `NF_CONNTRACK=m`、`NF_NAT=m`、`NF_NAT_REDIRECT=y`（**没有独立模块**，是 `nf_nat` 的内建子功能）；
- `NFT_TPROXY=m`、`NFT_SOCKET=m`、`NFT_REDIR=m`（GW1 已有，GW2 保留；对应 `nft_tproxy.ko`、`nft_socket.ko`、`nft_redir.ko`）；
- `NF_TPROXY_IPV4=m`、`NF_TPROXY_IPV6=m`、`NF_SOCKET_IPV4=m`、`NF_SOCKET_IPV6=m`（由上述表达式选择的地址族支持，不是新启用另一套代理）；
- `NETFILTER_XTABLES=m`、`NFT_COMPAT=m`、`NFT_COMPAT_ARP=m`、`NETFILTER_XT_MARK=m`、`NETFILTER_XT_CONNMARK=m`、`NETFILTER_XT_TARGET_TPROXY=m`、`NETFILTER_XT_TARGET_REDIRECT=m`、`NETFILTER_XT_MATCH_SOCKET=m`、`NETFILTER_XT_MATCH_ADDRTYPE=m`、`NETFILTER_XT_MATCH_CONNTRACK=m`、`NETFILTER_XT_MATCH_COMMENT=m`、`NETFILTER_XT_MATCH_MULTIPORT=m`、`NETFILTER_XT_MATCH_STRING=m`；
- `NET_NS=y`、`TUN=m`、`VETH=m`、`IP_ADVANCED_ROUTER=y`、`IP_MULTIPLE_TABLES=y`、`IPV6_MULTIPLE_TABLES=y`、`NF_CONNTRACK_MARK=y`、`IKCONFIG_PROC=y`。

GW2 在该区域**新增**（本轮的 `expansion.config`）：`NF_TABLES_ARP=y`、`NF_TABLES_NETDEV=y`、`NF_TABLES_BRIDGE=m`、`BRIDGE=m`、`BRIDGE_NETFILTER=m`（`br_netfilter.ko`）、`NFT_BRIDGE_META=m`、`NFT_BRIDGE_REJECT=m`、`NF_CONNTRACK_BRIDGE=m`、`NF_CONNTRACK_EVENTS=y`、`NFT_LOG=m`、`NFT_QUEUE=m`、`NFT_HASH=m`、`NFT_DUP_IPV4=m`、`NFT_DUP_IPV6=m`、`NFT_QUOTA=m`、`NETFILTER_NETLINK_QUEUE=m`、`NETFILTER_NETLINK_LOG=m`、`NF_LOG_SYSLOG=m`，以及 `IP_SET=m`、`IP_VS=m` 等可选网络能力。它们不改变现有 nft 规则或默认路由；`NF_FLOW_TABLE` 和 `NFT_FWD_NETDEV` 仍为 n，避免默认 flowtable/硬件转发绕过 TPROXY。

**明确排除 legacy 规则后端：** `NETFILTER_XTABLES_LEGACY` 未设置、`IP_NF_IPTABLES` 未设置、`IP6_NF_IPTABLES` 未设置。iptables-nft 只用 `NETFILTER_XTABLES=m` + `NFT_COMPAT=m` + 所需 `xt_*`（`nft_compat` 把 xt match/target 映射到 nft），不会启用第二套 ip_tables 规则后端。`BRIDGE_NF_EBTABLES*` 也未启用；桥过滤走 nft bridge（并由 `BRIDGE_NETFILTER=m` 提供 br_netfilter 的传统桥处理入口）。

**需要运行验证的边界：** 规则集可加载不等于 TPROXY 生效。`rockpis-gateway-test` 必须在私有 netns 里检查 TCP/UDP TPROXY 的原始目的地址、fwmark、`ip rule`、local 路由、DNS TCP/UDP 53 REDIRECT 的本地接收/响应以及 socket 匹配正负对照；不得全局 flush 或改生产客户端配置。本轮**没有**运行该测试。

命令/别名证据：`MODULE_ALIAS_NFT_EXPR("tproxy")`、`("socket")`、`("redir")`、`("ct")` 等生成 `nft-expr-...-<name>`；`xt_TPROXY.c` 声明 `ipt_TPROXY`/`ip6t_TPROXY`，`xt_socket.c` 声明 `ipt_socket`/`ip6t_socket`。`nft_tproxy` 与 `xt_TPROXY`、`nft_socket` 与 `xt_socket` 分别是原生 nft 表达式与 xtables 兼容路径，均保留但用途不同。最终 `modules.alias` 需由 rootfs 验证器读取。

## 3. 必做区域二：exFAT 与可移动存储

- **exFAT 内核路径**：`CONFIG_EXFAT_FS=m`（内核 exfat，不是用户态 exfat-fuse），源码 `fs/exfat/super.c` 有 `MODULE_ALIAS_FS("exfat")`，即 `fs-exfat` 自动加载 alias。Kconfig 选择 `NLS=y`、`NLS_UTF8=y`、`NLS_CODEPAGE_437=y`；默认 `NLS_DEFAULT="iso8859-1"`、`FAT_DEFAULT_IOCHARSET="iso8859-1"`，而 `EXFAT_DEFAULT_IOCHARSET="utf8"`。不依赖编译时猜的 codepage。
- **保留的块/文件系统**：`FAT_FS=y`、`VFAT_FS=y`、`EXT4_FS=y`、`USB_STORAGE=m`、`SCSI=y`、`BLK_DEV_SD=m`、`BLK_DEV_LOOP=m`、`OVERLAY_FS=m`、`NLS=y`。
- **本轮新增**：`NTFS3_FS=m`、`F2FS_FS=m`、`BTRFS_FS=m`、`FUSE_FS=m`、`SQUASHFS=m`（`SQUASHFS_ZLIB/LZ4/LZO/XZ/ZSTD=y`）、`NFS_FS=m`、`NFS_V3=m`、`NFS_V4=m`、`NFS_V4_1=y`、`NFS_V4_2=y`、`CIFS=m`、`CIFS_XATTR=y`；`USB_UAS=m`、`USB_STORAGE_REALTEK=m`；`MD=y`、`BLK_DEV_MD=m`、`MD_RAID0/1/10/456=m`、`BLK_DEV_DM=m`、`DM_CRYPT=m`、`DM_SNAPSHOT=m`、`DM_VERITY=m`、`DM_THIN_PROVISIONING=m`、`BLK_DEV_NBD=m`、`ISCSI_TCP=m`、`CHR_DEV_SG=m`。
- **隐藏依赖**：`BLK_DEV_DM` 选择 `BLK_DEV_DM_BUILTIN`、`BLOCK_HOLDER_DEPRECATED`、`BLK_MQ_STACKING`；dm-crypt 选择 `DM_BUFIO`、`DM_BIO_PRISON`、`DM_PERSISTENT_DATA`、`CRYPTO_CBC`、`CRYPTO_ESSIV`、`CRYPTO_AUTHENC` 等；MD/RAID 选择 `XOR_BLOCKS`、`ASYNC_*`、`RAID6_PQ`；NFS 选择 `LOCKD`、`LOCKD_V4`、`SUNRPC`、`GRACE_PERIOD`、`NFS_COMMON`、`PNFS_*`、`RPCSEC_GSS_KRB5`；CIFS 选择 `SMBFS`、`NLS_UCS2_UTILS`。这些符号都在最终配置中，但不是手写直项。
- **明确关闭**：`CIFS_ALLOW_INSECURE_LEGACY=n`（没有 SMB1 默认协商）、`CIFS_STATS2=n`、`CIFS_DEBUG=n`、`NFS_V2=n`、`NFSD=n`。不自动挂载、自动组 RAID、自动启动 NFS/Samba/iSCSI；不改启动盘探测。
- **用户工具**：本轮选定 `exfatprogs`（`mkfs.exfat` 用于创建，`fsck.exfat` 用于检查；`mount -t exfat` 由 util-linux mount 触发内核）。`btrfs-progs`、`nfs-common`、`cifs-utils`、`mdadm`、`cryptsetup`、`lvm2`、`open-iscsi`、`nbd-client`、`sg3-utils`、`dmsetup` 均未安装；内核能力存在不等于用户态工具存在，不能把这些功能说成开箱可用。没有新增 auto-mount 规则。
- **测试**：`sudo rockpis-driver-test --storage` 只在新建 tmpfs 小文件和**新空闲 loop** 上验证 exFAT 创建中文/ASCII 名、写入、读回、卸载、只读重挂、清理；不对 `/dev/mmcblk*`、`/dev/sd*`、已有 loop 或用户设备操作。无安全 loop 时 SKIP。NFS/CIFS/Btrfs/F2FS/NTFS3/MD/DM 没有活动测试脚本，只做静态核对；不报 PASS。

## 4. 必做区域三：WireGuard

- `CONFIG_WIREGUARD=m`（内核自带实现，`wireguard.ko`），`CONFIG_WIREGUARD_DEBUG=n`。
- Kconfig 选择：`NET_UDP_TUNNEL=m`、`DST_CACHE`、`CRYPTO_LIB_CURVE25519=m`、`CRYPTO_LIB_CHACHA20POLY1305=m`、`CRYPTO_LIB_UTILS`；另有 `CRYPTO_LIB_CHACHA_ARCH=y`、`CRYPTO_LIB_POLY1305_ARCH=y`、`CRYPTO_LIB_CURVE25519_GENERIC=y` 等架构实现。最终配置中还启用了 `CRYPTO_AUTHENC`、`CRYPTO_BLAKE2B`、`CRYPTO_MD5` 等供其他子系统使用的 crypto 模块。**没有 DKMS、没有第二套内核、没有 WireGuard 元包。**
- 别名：`drivers/net/wireguard/main.c` 的 `MODULE_ALIAS_RTNL_LINK("wireguard")`（`rtnl-link-wireguard`）与 `MODULE_ALIAS_GENL_FAMILY("wireguard")`；`ip link add ... type wireguard` 可触发模块加载。
- 用户态：选定 `wireguard-tools`（提供 `wg`、`wg-quick` 等）。不预建 `wg0`、不安装私钥、不启用 `wg-quick@` 单元。测试只在隔离 netns 使用 veth、文档测试地址与内存临时密钥，结束后删除接口/进程/命名空间；密钥不进入日志/仓库。没有在 main netns 降级测试。
- 固件：无。测试：`active:driver-test --network`；本次未在目标硬件运行。

## 5. 必做区域四：USB 第二网口、蜂窝、二层/路由、流量控制与容器、无线、存储、音视频/输入/授时

### 5.1 USB 主机网络与 USB 串口/蜂窝

- **USB 网卡新增 m**：`USB_USBNET`、`USB_RTL8150`、`USB_RTL8152`、`USB_LAN78XX`、`USB_NET_AX8817X`、`USB_NET_AX88179_178A`、`USB_NET_SMSC75XX`、`USB_NET_SMSC95XX`、`USB_NET_CDCETHER`、`USB_NET_CDC_NCM`、`USB_NET_CDC_EEM`、`USB_NET_RNDIS_HOST`、`USB_NET_DM9601`、`USB_NET_SR9700`、`USB_NET_SR9800`。隐藏选择 `USB_RTL8153_ECM=m`。明确 n：`USB_NET_CDC_SUBSET`、`USB_NET_NET1080`、`USB_NET_ZAURUS`。保留的模块包括 `usbnet.ko`、`r8152.ko`、`r8153_ecm.ko`、`asix.ko`、`ax88179_178a.ko`、`cdc_ether.ko`、`cdc_ncm.ko` 等。
- **蜂窝/串口新增 m**：`USB_WDM`、`USB_NET_CDC_MBIM`、`USB_NET_QMI_WWAN`、`USB_NET_HUAWEI_CDC_NCM`、`USB_SERIAL_OPTION`、`USB_SERIAL_QUALCOMM`、`USB_SERIAL_SIERRAWIRELESS`、`USB_SERIAL_SIMPLE`；隐藏 `USB_SERIAL_WWAN=m`。保留 `USB_ACM=m`、`USB_SERIAL_FTDI_SIO`/`CH341`/`CP210X`/`PL2303`。`USB_WDM` 对应 `cdc-wdm.ko`；没有 ModemManager、usb_modeswitch、APN 或自动拨号。
- **固件**：r8152 的 `rtl_nic/*` 为芯片变体相关（见 `configs/firmware.map`）；USB 网卡其余多数无固件。蜂窝 modem 的厂商固件/加载方式不在这些驱动源码中，未声称覆盖。
- **默认**：不将新网卡绑定 WAN，不 Bring up，不更改 `end0`/NetworkManager 配置。测试：`manual:usb-net`、`manual:usb-serial`、`static:rockpis-check`。

### 5.2 二层、路由与隧道

- **新增直接项**：`VLAN_8021Q=m`、`BRIDGE=m`、`BRIDGE_VLAN_FILTERING=y`、`BRIDGE_IGMP_SNOOPING=y`、`BRIDGE_NETFILTER=m`、`MACVLAN=m`、`IPVLAN=m`、`BONDING=m`、`NET_TEAM=m`、`DUMMY=m`、`VXLAN=m`、`PPP=m`、`PPPOE=m`、`PPP_ASYNC=m`、`PPP_SYNC_TTY=m`、`PPP_DEFLATE=m`、`PPP_BSDCOMP=m`、`PPP_MPPE=m`、`NET_IPGRE_DEMUX=m`、`NET_IPGRE=m`、`NET_IPIP=m`、`IPV6_TUNNEL=m`、`IPV6_GRE=m`、`XFRM_USER=m`、`XFRM_INTERFACE=m`、`INET_ESP=m`、`INET6_ESP=m`、`INET_AH=m`、`INET6_AH=m`、`INET6_IPCOMP=m`。
- **隐藏**：`IPVLAN_L3S=y`、`STP=m`、`LLC=m`、`NET_L3_MASTER_DEV=y`、`NET_UDP_TUNNEL=m`、`XFRM=y`、`XFRM_ALGO=m`、`XFRM_AH/ESP/IPCOMP`、`INET6_TUNNEL=m`、`INET6_XFRM_TUNNEL=m`、`NET_IPGRE` 的 `NET_UDP_TUNNEL`、`NET_IP_TUNNEL` 等。
- **组播**：`IP_MROUTE=y`、`IP_MROUTE_MULTIPLE_TABLES=y`、`IPV6_MROUTE=y`、`IPV6_MROUTE_MULTIPLE_TABLES=y`。
- **别名**：VLAN `rtnl-link-vlan`、bridge `rtnl-link-bridge`、dummy/bond/team/vxlan 各有 `MODULE_ALIAS_RTNL_LINK(...)`；xfrm interface `rtnl-link-xfrm`；CAN/PPP 等各自 netdevice alias 由源码声明。模块为 `8021q.ko`、`bridge.ko`、`br_netfilter.ko`、`bonding.ko`、`team.ko`、`dummy.ko`、`vxlan.ko`、`macvlan.ko`、`ipvlan.ko`、`ppp_generic.ko`、`pppoe.ko` 等。
- **用户工具/默认**：`bridge`/`ip` 来自已装 iproute2；`pppd` 等 PPPoE 用户态未在 GW1 包清单；不默认创建 netdev/路由。`BRIDGE_NETFILTER=m` 只保证 `br_netfilter` 可用，不改变现有默认路径。

### 5.3 流量控制与容器

- **新增直接项**：`NET_SCH_HTB=m`、`NET_SCH_FQ_CODEL=m`、`NET_SCH_FQ=m`、`NET_SCH_CAKE=m`、`NET_SCH_INGRESS=m`、`NET_CLS_U32=m`、`NET_CLS_FW=m`、`NET_CLS_MATCHALL=m`、`NET_CLS_ACT=y`、`NET_ACT_MIRRED=m`、`NET_ACT_GACT=m`、`IFB=m`、`CFS_BANDWIDTH=y`；`IP_VS=m` 及 `IP_VS_RR/WRR/LC/WLC/SH=m`、`IP_VS_PROTO_TCP=y`、`IP_VS_PROTO_UDP=y`；`IP_SET=m`（6 种常用集合类型）。
- **隐藏**：`GROUP_SCHED_BANDWIDTH=y`、`NET_REDIRECT=y`、`NET_L3_MASTER_DEV=y`、`NET_ACT_*` 的依赖、`NETFILTER_SKIP_EGRESS=y`、`BLK_CGROUP_PUNT_BIO=y` 等。`NET_CLS_ACT=y` 是开启 `act_mirred`/`act_gact` 的布尔父项。
- **保留**：`CGROUPS=y`、`MEMCG=y`、`CGROUP_PIDS=y`、`CGROUP_DEVICE=y`、`CGROUP_BPF=y`、`CPUSETS=y`、`NAMESPACES=y`、`USER_NS=y`、`PID_NS=y`、`NET_NS=y`、`UTS_NS=y`、`IPC_NS=y`、`SECCOMP=y`、`SECCOMP_FILTER=y`、`OVERLAY_FS=m`、`VETH=m`、`TUN=m`、`SECURITY_APPARMOR=y`。
- **用户工具/默认**：`tc` 来自 iproute2；**不安装** `ipset`、`ipvsadm`，不创建 qdisc/bridge，不启动 Docker/containerd/Kubernetes。CAKE/IFB 只提供内核能力；默认队列仍是系统现状。没有吞吐/延迟/温度实测数据。

### 5.4 无线与蓝牙

- **保留**：`CFG80211=m`、`MAC80211=m`、`RTW88=m`、`RTW88_CORE=m`、`RTW88_SDIO=m`、`RTW88_8723X=m`、`RTW88_8723D=m`、`RTW88_8723DS=m`、`BT=y`、`BT_HCIUART=m`、`BT_HCIUART_RTL=y`、`BT_HCIUART_3WIRE=y`、`BT_HCIUART_SERDEV=y`；模块 `rtw88*.ko`、`cfg80211.ko`、`mac80211.ko`、`bluetooth.ko`、`hci_uart.ko`、`btrtl.ko`。
- **新增**：`RTL8XXXU=m`、`RTL8192CU=m`、`RT2X00=m`、`RT2800USB=m`、`MT7601U=m`、`ATH9K_HTC=m`（以及 `ATH9K_HW/COMMON=m`、`ATH_COMMON=m`）、`BT_RFCOMM=m`、`BT_HIDP=m`、`BT_HCIBTUSB=m`；隐藏 `RTLWIFI=m`、`RTLWIFI_USB=m`、`RTL8192C_COMMON=m`、`RT2X00_LIB*`、`RT2800_LIB=m`、`BT_BCM=m`、`BT_INTEL=m`、`BT_HCIBTUSB_BCM=y`、`BT_HCIBTUSB_RTL=y`、`MAC80211_LEDS=y` 等。
- **明确**：`RTL8XXXU_UNTESTED=n`；`CONFIG_ATH9K`（PCI/PCIe）不启用，`ATH10K`、`WCN36XX` 不启用；`BT_HCIUART_H4` 不是板载路径（UART 蓝牙走 H5/3-wire）。固件映射与 8723DS 源资产见第 7 节。
- **默认**：不改变无线/蓝牙的默认启用策略，不创建 AP/热点或自动连接，不伪造 MAC。测试 `manual:usb-wlan`、`manual:bluetooth`；板载 SDIO 8723DS 未在本次硬件运行中验收。

### 5.5 文件系统、块设备、音视频/输入/授时

- 文件系统的详细值见第 3 节。新增媒体/输入/授时项如下：
  - 媒体：`MEDIA_SUPPORT=m`、`MEDIA_SUPPORT_FILTER=y`、`MEDIA_CAMERA_SUPPORT=y`、`MEDIA_USB_SUPPORT=y`、`MEDIA_CONTROLLER=y`、`VIDEO_DEV=m`、`USB_VIDEO_CLASS=m`、`USB_VIDEO_CLASS_INPUT_EVDEV=y`；隐藏 `UVC_COMMON`、`VIDEOBUF2_*`、`V4L2_ASYNC`、`V4L2_FWNODE`、`VIDEO_V4L2_I2C`、`VIDEO_V4L2_SUBDEV_API`、`MEDIA_SUBDRV_AUTOSELECT` 等。
  - 输入：`INPUT_EVDEV=y`、`INPUT_MISC=y`、`KEYBOARD_GPIO=m`、`INPUT_GPIO_ROTARY_ENCODER=m`、`HID_MULTITOUCH=m`。
  - 声音：`SND_SEQUENCER=m` 及 `SND_SEQ_DEVICE/MIDI/MIDI_EVENT`；保留 `SND_USB_AUDIO=m`、`SND_USB_AUDIO_USE_MEDIA_CONTROLLER=y`、`SND_RAWMIDI/HWDEP/PCM*`、`SND_SOC*`；`SND_SEQ_DUMMY=n`、`SND_HRTIMER=n`。
  - RTC/PPS：`RTC_DRV_PCF8563=m`、`RTC_DRV_HYM8563=m`；可选 02 另加 `RTC_DRV_DS1307=m`（DS3231 用 `rtc-ds1307` 的 compatible）、`PPS_CLIENT_GPIO=m`、`PPS_CLIENT_LDISC=m`、`GNSS=m`、`GNSS_SERIAL=m`、`GNSS_MTK_SERIAL=m`、`GNSS_UBX_SERIAL=m`。`NTP_PPS` 因 `NO_HZ_COMMON=y` 不可见，未启用内核 PPS 消费。
  - 其他：`USB_MON=m`。
- **UVC 方向**：只有 UVC **输入**（USB_VIDEO_CLASS）；`USB_CONFIGFS_F_UVC` 明确 n，**没有** UVC gadget 输出，不把两者混同。
- **保留不回退**：`W1=m`、`W1_MASTER_GPIO=m`、`W1_SLAVE_THERM=m`、`IIO=y`、`IIO_TRIGGER=y`、既有 I2C/SPI/GPIO/传感器与音频模块。没有新增 DTS pinmux，不猜 I2C 地址/中断引脚。
- **默认/工具**：无自动录音、抓帧、RTC 时钟源替换、GNSS/1-Wire 轮询或蓝牙配对；`usbmon`、`pps` 工具不在 GW1 包清单；相关验证为 `manual:usb-video`、`manual:usb-audio`、`manual:peripherals`。

## 6. 可选玩法与确切配置

| 编号 | 选择/状态 | 确切配置（最终值） | 边界与未验证 |
|---|---|---|---|
| 01 | **部分选择**：开启内核排队能力，不默认套用 | `NET_SCH_CAKE=m`、`IFB=m`、`NET_SCH_INGRESS=m`、`NET_CLS_ACT=y`、`NET_CLS_MATCHALL=m`、`NET_CLS_FW=m`、`NET_CLS_U32=m`、`NET_ACT_MIRRED=m`、`NET_ACT_GACT=m`、`NET_SCH_HTB=m`、`NET_SCH_FQ_CODEL=m`、`NET_SCH_FQ=m` | 没有安装/挂载任何 qdisc；同口进出需另行设计 IFB/ingress/mirred 拓扑；无 CPU/温度/延迟/丢包实测，不报性能数字。`tc` 已在 iproute2。 |
| 02 | **部分选择**：串口 GNSS 与 PPS 输入、外部 RTC | `GNSS=m`、`GNSS_SERIAL=m`、`GNSS_MTK_SERIAL=m`、`GNSS_UBX_SERIAL=m`、`PPS_CLIENT_LDISC=m`、`PPS_CLIENT_GPIO=m`、`RTC_DRV_DS1307=m`、`PPS=y` | `NTP_PPS` 因 `NO_HZ_COMMON=y` 不可选；没有自动改 `systemd-timesyncd`、没有 pps-tools/chrony/GNSS 用户态，不猜串口/引脚/中断。 |
| 03 | **选择内核支持，外设待用户** | `CAN=m`、`CAN_DEV=m`、`CAN_RAW=m`、`CAN_BCM=m`、`CAN_GW=m`、`CAN_VCAN=m`、`CAN_GS_USB=m`；隐藏 `CAN_NETLINK=y`、`CAN_CALC_BITTIMING=y`、`CAN_RX_OFFLOAD=y` | 只用 vcan + CAN_RAW 做隔离自测；没有 can-utils、没有自动 up、没有 MCP2515/SPI 配置或中断/晶振假设；USB-CAN 需匹配收发器与授权台架。 |
| 04 | **选择内核支持，外设待用户** | `I2C_MUX=m`、`I2C_MUX_PCA954x=m`、`GPIO_PCA953X=m`、`GPIO_PCF857X=m`、`PWM_PCA9685=m`、`EEPROM_AT24=m` | 无新 DTS 节点/地址/外部供电/电平配置；不把外部负载接 SoC GPIO；不默认实例化 I2C 设备。 |
| 07 | **选择极简 DRM 显示驱动，不进桌面** | `DRM=m`、`DRM_SSD130X=m`、`DRM_SSD130X_I2C=m`、`DRM_SSD130X_SPI=m`；隐藏 `DRM_KMS_HELPER=m`、`DRM_GEM_SHMEM_HELPER=m`、`DRM_CLIENT_SELECTION=m`、`DRM_PANEL=y`、`DRM_BRIDGE=y`、`BACKLIGHT_CLASS_DEVICE=m`、`SYNC_FILE=y` 等 | `FB=n`、`DRM_FBDEV_EMULATION=n`；无 framebuffer console、无桌面、无显示服务、无新 DTS 显示节点；面板地址/旋转/供电未验证。旧 staging `fb_ssd1306` 不启用。 |
| 09 | **不进入普通镜像**：另建手动诊断内核 | 普通 GW2：`FTRACE=n`、`DEBUG_INFO_BTF` 不可见/未启用、`KALLSYMS=y`；`configs/diagnostics.config` 是单独手动诊断配置（`FTRACE=y`、`FUNCTION_TRACER=y`、`DEBUG_FS=y`、`KPROBES` 等，`DEBUG_INFO_NONE=y`，无 BTF、无 boot-time tracing） | 普通镜像没有 ftrace/BTF/tracepoints；`scripts/kernel.sh` 不合并诊断配置，`scripts/kernel-diag.sh` 需另行手动运行。不要把诊断能力算进 GW2 正常运行能力。 |

未选择的玩法：05（UVC gadget）`USB_CONFIGFS_F_UVC=n`、`g_webcam` 未构建；06（IR）`RC_CORE=n`、`LIRC` 未启用；08（IIO 软件触发/采样触发）`IIO_SW_TRIGGER=n`，仅保留既有 IIO trigger 基础。未猜任何引脚、I2C 地址、晶振或 IRQ。

## 7. 别名、模块名、固件、用户工具与默认状态

### 7.1 自动加载别名与模块名（已从 6.18.70 源码核对）

| 类型 | 已验证的 alias/模式 | 模块/备注 |
|---|---|---|
| exFAT/NTFS3/F2FS/Btrfs/SquashFS/NFS/CIFS/overlay | `fs-exfat`、`fs-ntfs3`（ntfs3 也注册 `fs-ntfs`）、`fs-f2fs`、`fs-btrfs`、`fs-squashfs`、`fs-nfs`/`fs-nfs4`、`fs-cifs`/`fs-smb3`、`fs-overlay` | `exfat.ko`、`ntfs3.ko`、`f2fs.ko`、`btrfs.ko`、`squashfs.ko`、`nfs.ko`/`nfsv3.ko`/`nfsv4.ko`、`cifs.ko`、`overlay.ko`；由 `MODULE_ALIAS_FS()` 生成 |
| WireGuard | `rtnl-link-wireguard`、genl family `wireguard` | `wireguard.ko`；`ip link add ... type wireguard` 可按需加载 |
| L2/netdev | `rtnl-link-vlan`、`rtnl-link-bridge`、`rtnl-link-dummy`、`rtnl-link-bond`、`rtnl-link-team`、`rtnl-link-vxlan`、`rtnl-link-xfrm` | `8021q.ko`、`bridge.ko`、`dummy.ko`、`bonding.ko`、`team.ko`、`vxlan.ko`、`xfrm_interface.ko` 等 |
| nft 表达式 | `nft-expr-...-tproxy`、`-socket`、`-redir`、`-ct` 等（`MODULE_ALIAS_NFT_EXPR`） | `nft_tproxy.ko`、`nft_socket.ko`、`nft_redir.ko`、`nft_ct.ko` 等；`NF_NAT_REDIRECT=y` 无独立模块 |
| iptables-nft 兼容 xt | `ipt_TPROXY`/`ip6t_TPROXY`、`ipt_socket`/`ip6t_socket`、`ipt_mark`/`ip6t_mark`、`ipt_CONNMARK` 等 | `xt_TPROXY.ko`、`xt_socket.ko`、`xt_mark.ko`、`xt_connmark.ko` 等；只用于 iptables-nft，不启用 legacy ip_tables |
| USB/SDIO/USB-CAN 设备 | `usb:vVVVVpPPPPd*...`（由 `MODULE_DEVICE_TABLE(usb, ...)` 生成）、SDIO `sdio:c...`、`rtnl-link-can`/`rtnl-link-vcan`、`can-proto-1` | `r8152.ko`、`usbnet.ko`、`uvcvideo.ko`、`gs_usb.ko`、`vcan.ko`、`can_raw.ko` 等；未在本审计中逐 ID 列举，验证时读 `modules.alias` 和 `modinfo` |
| 文件系统/NLS | `nls_utf8`、`nls_cp437` 是内建（`NLS_UTF8=y`、`NLS_CODEPAGE_437=y`），不是必须加载的模块 | exFAT 的名称编码由这些内建 NLS 支撑 |

验证时应使用 `modinfo -b ROOT -k 6.18.70-rockpis-v13-gw2 -F alias <module>` 与 `modprobe -d ROOT -S 6.18.70-rockpis-v13-gw2 --show-depends <alias>`；绝不能在 CI 宿主加载 ARM64 `.ko`。模块清单为 405 项；`modinfo`/alias 不能证明某台 USB 设备已通过硬件测试。

### 7.2 固件

完整映射见 `configs/firmware.map`。GW2 的固件来源：

- `linux-firmware-realtek`（GW1 已装，`20260319.git217ca6e4-0ubuntu1`）：`rtl_nic/*`（r8152 变体）、`rtlwifi/*`（rtl8xxxu/rtl8192cu）、`rtw88/rtw8723d_fw.bin`（板载 8723DS）、`rtl_bt/*`（USB 蓝牙 RTL 变体）等。
- `linux-firmware-mediatek`（GW2 新）：`rt2870.bin`（rt2800usb）、`mt7601u.bin`（mt7601u），以及包内其他 MediaTek 固件；包比本板所需大，后续可按许可证和映射裁剪。
- `firmware-ath9k-htc`（GW2 新）：`ath9k_htc/htc_7010-1.4.0.fw`、`htc_9271-1.4.0.fw`。
- **板载 8723DS UART 蓝牙额外资产**：`rtl_bt/rtl8723ds_fw.bin`、`rtl_bt/rtl8723ds_config.bin` 来自固定 linux-firmware commit，由 `manifests/rtl8723ds.sha256` 和 `scripts/rootfs.sh` 安装/校验；**不能依赖 linux-firmware-realtek 包**，当前固定包不含这两个文件。
- `CONFIG_EXTRA_FIRMWARE=""`，不把固件编入 Image；最终配置启用 `FW_LOADER_COMPRESS_ZSTD=y` 与 `FW_LOADER_COMPRESS_XZ=y`，`.zst` 文件名可以满足对原始文件名的请求。
- BCM/Intel USB 蓝牙：`BT_BCM`/`BT_INTEL` 可作为 btusb 依赖，但对应 firmware 包未安装；只声明驱动/符号存在，不声明这些适配器完整可用。

### 7.3 用户态与默认运行

- 本轮选择新增的用户态包（由构建/rootfs 侧实现）：`exfatprogs`（exfatprogs 1.3.2-1，`mkfs.exfat`/`fsck.exfat`）、`wireguard-tools`（1.0.20250521-1ubuntu1，`wg`/`wg-quick`，不启用服务）、`linux-firmware-mediatek`、`firmware-ath9k-htc`。`linux-firmware-realtek` 已在 GW1。
- GW1 已装的 `iproute2`（含 `ip`/`bridge`/`tc`）、`ethtool`、`iw`、`rfkill`、`usbutils`、`nftables`、`iptables`、`conntrack`、`tcpdump`、`kmod`、`util-linux`、`e2fsprogs`、`gdisk`/`fdisk`、`cloud-guest-utils`、`openssh` 等继续服务，无需重复安装。
- **未安装**：`btop`（明确不加，连安装开关也不加）、ModemManager、usb_modeswitch、wvdial、ipset、ipvsadm、nfs-common、cifs-utils、btrfs-progs、mdadm、cryptsetup、lvm2、open-iscsi、nbd-client、sg3-utils、can-utils、pps-tools、chrony 等。需要这些功能时应另做用户态评估，而不是从内核符号推断已可用。
- **默认状态**：没有新增启用的 systemd unit，也没有自建的 udev 规则、自动 `modprobe`、默认网桥/VLAN/tunnel/qdisc、自动挂载、自动组 RAID、默认 WireGuard 接口、默认 AP/热点、容器引擎或防火墙服务。无 UVC gadget；不改变既有 ABI 和用户接口。既有网关/v2rayA/备用 DNS 默认停用策略不改；`wireguard-tools` 的包级服务不启用。模块依设备/文件系统 alias 按需加载；最终镜像必须由 rootfs/verify 侧确认实际文件和服务状态。

## 8. 对照原厂 4.4 与 GW1

- 原厂 4.4 的 776 个模块是“曾提供什么”的清单，不是要全部移植的清单；其 `IP_NF_IPTABLES`/`IP6_NF_IPTABLES`、旧 vendor 无线、legacy HID/DVB/MTD 与 6.18 的现代架构并不兼容。GW1 的 156 个模块是 GW2 的直接基线。
- GW2 只采用 `configs/expansion.config` 的 187 个直接项（其中 186 个新增）加上 Kconfig 必需的依赖，将 `=m` 从 164 提升到 411、模块从 156 提升到 405。与原厂 4.4 相比，GW2 不保留 legacy iptables 后端、不加入 vendor 私有驱动、不启用 SMB1/NFSv2/NFSD、不启用无关 SoC/PCIe/显示管线；原厂 4.4 的 NFS/CIFS/exFAT/WireGuard/USB 网卡能力逐项映射到现代主线符号。
- 没有把 GW1 的任何语义 y/m 降级；GW1 验证包中的 `nft_tproxy`/`nft_socket`/`nft_redir` 等继续存在。GW2 的新增主要集中在第二网口/蜂窝、L2/隧道、流量控制、文件系统/块层、USB 输入/音频/授时、USB 无线/蓝牙与可选玩法。
- 编译器元数据（GCC/Clang 版本、`CC_HAS_*` 等）在两次生成中不同；这只说明使用了不同的构建工具/探测，不是功能回归。`LOCALVERSION` 从 `-rockpis-v13-gw1` 变为 `-rockpis-v13-gw2` 是刻意隔离模块 ABI。

## 9. 负向符号与明确不做的事

按 `configs/` 合并输入与 Linux 6.18.70 Kconfig 评估的最终配置中已确认：

- `# CONFIG_NF_FLOW_TABLE is not set`、`# CONFIG_NFT_FWD_NETDEV is not set`（不引入默认 flowtable/硬件转发）；
- `# CONFIG_NETFILTER_XTABLES_LEGACY is not set`、`# CONFIG_IP_NF_IPTABLES is not set`、`# CONFIG_IP6_NF_IPTABLES is not set`（不做第二套 legacy iptables 后端）；
- `# CONFIG_CIFS_ALLOW_INSECURE_LEGACY is not set`（不提供 SMB1 默认协商）、`# CONFIG_CIFS_STATS2 is not set`、`# CONFIG_CIFS_DEBUG is not set`；
- `# CONFIG_NFSD is not set`、`# CONFIG_NFS_V2 is not set`（不启用 NFS 服务端/NFSv2）；
- `# CONFIG_USB_CONFIGFS_F_UVC is not set`（没有 UVC gadget）；
- `# CONFIG_RTL8XXXU_UNTESTED is not set`（RTL8192CU 仍由 `rtl8192cu` 负责其 8192C ID）；
- `# CONFIG_WIREGUARD_DEBUG is not set`；
- `# CONFIG_FB is not set`、`# CONFIG_DRM_FBDEV_EMULATION is not set`（DRM 小屏无 framebuffer 控制台）；
- `# CONFIG_IIO_SW_TRIGGER is not set`、`# CONFIG_RC_CORE is not set`、`# CONFIG_TCG_TPM is not set`；
- `# CONFIG_FTRACE is not set`（普通镜像）；`DEBUG_INFO_BTF` 不可见/未启用。`configs/diagnostics.config` 仅用于单独诊断构建；
- `# CONFIG_BT_HCIUART_H4 is not set`（板载 UART 蓝牙走 `BT_HCIUART_3WIRE=y`/H5 与 `BT_HCIUART_RTL=y`）；
- `# CONFIG_USB_NET_CDC_SUBSET is not set`、`# CONFIG_USB_NET_NET1080 is not set`、`# CONFIG_USB_NET_ZAURUS is not set`。

`CONFIG_BRIDGE_NETFILTER=m` 已补入，不再列为缺口；`NF_TABLES_BRIDGE=m` 与它职责不同（nft bridge 家族 vs br_netfilter）。

## 10. 包审计摘要（`docs/package-review.csv`）

`package-review.csv` 是原厂 104 个“GW1 无完全同名包”的初筛清单，不是 GW1 全部包。已全部填写（现代等价名称可空，仅 6 项没有现代等价），决定枚举：

- **已有现代替代** 45 项：现代包已经在 GW1 rootfs 中的 ABI/t64/后继替换，例如 `libssl1.1`→`libssl3t64`、`libasound2`→`libasound2t64`、`net-tools`→`iproute2`、`parted`→`gdisk`、`vim`/`vim-runtime`→`vim-tiny`、`ssh`→`openssh-client`+`openssh-server`、`mime-support`→`media-types`、`rtl8723ds-firmware`→`linux-firmware-realtek`。
- **不加入** 53 项：Ubuntu 26.04 仍有同名/现代包（`bc`、`binutils*`、`gpg*`、`policykit-1`→`polkitd`、`libcryptsetup12` 等）但本轮不新增；开发工具链、GnuPG 全栈、桌面音频/Polkit、旧 Heimdal/ABI 库均给出理由。
- **仅旧 BSP** 6 项：`linux-4.4-rock-pi-s-latest`、4.4 image/headers、`networkmanager-patch`、`rockchip-adbd`、`rockchip-overlay`；现代等价中没有对应 Ubuntu 包（`resize-assistant` 已用 `cloud-guest-utils`+工程脚本替代，归入已有现代替代）。
- 没有添加 `btop`；没有为本清单凭空发明包名。实际查过 Ubuntu 26.04 快照的 `main`/`universe` Packages 索引与 GW1 `packages.tsv`；新增的 `exfatprogs`/`wireguard-tools`/固件包不在这个旧清单中，单独在 7.3 记录。

## 11. 校验、未执行与剩余风险

- 本审计只对最终 `CONFIG_*` 做静态核对，**没有编译内核、没有目标板启动、没有实物热插拔/性能测试**。`rockpis-check`、`rockpis-driver-test --network/--storage`、`rockpis-gateway-test` 的实测结果由相应代理/后续 CI 负责；没有任何 PASS 被本文件冒充。
- 未验证 GUI/桌面、QEMU/chroot 的 `uname` 不能证明目标内核已启动；`configs/diagnostics.required` 也不属于普通镜像。
- 配置灰区：`NTP_PPS` 在当前 `NO_HZ_COMMON=y` 下不可选；若未来坚持内核 PPS 消费，需要评估 tick 模式与功耗，而不是强开。若干高级文件系统/网络工具（NFS、CIFS、Btrfs、mdadm、LUKS、iSCSI、IPSet/IPVS）只有内核能力，用户态未装。
- 硬件/固件灰区：RTL8XXXU 的 untested ID 边界、USB 蓝牙 BCM/Intel 固件缺失、r8152 变体固件、rtl8723bu_bt.bin 的包缺口、mt7601u/rt2800usb 变体 ID、板载 8723DS 资产来源均已按源码/包文件逐项说明；未知项不以“支持”结论覆盖。
- CSV 校验（与 DRIVER_AUDIT 相同）可在工程根执行：`module-review.csv` 776 行、五列非空、决定值合法；`package-review.csv` 104 行、决定/reason 非空并允许空 modern_equivalent。所有文件 UTF-8、标准 CSV 引号、LF。

## 附录 A：`expansion.required` 直接项完整清单

下面按区域列出最终 `expansion.config` 的 187 个直接项（`CONFIG_` 前缀按内核名显示）。第 2–7 节给出各组的语义、依赖、别名、固件、工具与边界；未列出的 162 个 y/m 符号是 Kconfig `select`/默认依赖，不是手写项。`I2C_MUX=m` 在 GW1 已存在，其余为正项新增。

### A.1 存储、文件系统与块设备

```text
CONFIG_EXFAT_FS=m
CONFIG_NTFS3_FS=m
CONFIG_F2FS_FS=m
CONFIG_BTRFS_FS=m
CONFIG_FUSE_FS=m
CONFIG_SQUASHFS=m
CONFIG_SQUASHFS_XZ=y
CONFIG_SQUASHFS_ZSTD=y
CONFIG_SQUASHFS_LZ4=y
CONFIG_SQUASHFS_LZO=y
CONFIG_NFS_FS=m
CONFIG_NFS_V3=m
CONFIG_NFS_V4=m
CONFIG_NFS_V4_1=y
CONFIG_NFS_V4_2=y
CONFIG_CIFS=m
CONFIG_CIFS_XATTR=y
CONFIG_MD=y
CONFIG_BLK_DEV_MD=m
CONFIG_MD_RAID0=m
CONFIG_MD_RAID1=m
CONFIG_MD_RAID10=m
CONFIG_MD_RAID456=m
CONFIG_BLK_DEV_DM=m
CONFIG_DM_CRYPT=m
CONFIG_DM_SNAPSHOT=m
CONFIG_DM_VERITY=m
CONFIG_DM_THIN_PROVISIONING=m
CONFIG_BLK_DEV_NBD=m
CONFIG_ISCSI_TCP=m
CONFIG_CHR_DEV_SG=m
CONFIG_USB_UAS=m
CONFIG_USB_STORAGE_REALTEK=m
```

### A.2 WireGuard

```text
CONFIG_WIREGUARD=m
```

### A.3 USB 主机网络

```text
CONFIG_USB_USBNET=m
CONFIG_USB_RTL8150=m
CONFIG_USB_RTL8152=m
CONFIG_USB_LAN78XX=m
CONFIG_USB_NET_AX8817X=m
CONFIG_USB_NET_AX88179_178A=m
CONFIG_USB_NET_SMSC75XX=m
CONFIG_USB_NET_SMSC95XX=m
CONFIG_USB_NET_CDCETHER=m
CONFIG_USB_NET_CDC_NCM=m
CONFIG_USB_NET_CDC_EEM=m
CONFIG_USB_NET_RNDIS_HOST=m
CONFIG_USB_NET_DM9601=m
CONFIG_USB_NET_SR9700=m
CONFIG_USB_NET_SR9800=m
```

### A.4 蜂窝与 USB 串口

```text
CONFIG_USB_WDM=m
CONFIG_USB_NET_CDC_MBIM=m
CONFIG_USB_NET_QMI_WWAN=m
CONFIG_USB_NET_HUAWEI_CDC_NCM=m
CONFIG_USB_SERIAL_OPTION=m
CONFIG_USB_SERIAL_QUALCOMM=m
CONFIG_USB_SERIAL_SIERRAWIRELESS=m
CONFIG_USB_SERIAL_SIMPLE=m
```

### A.5 二层、路由与隧道

```text
CONFIG_VLAN_8021Q=m
CONFIG_BRIDGE=m
CONFIG_BRIDGE_VLAN_FILTERING=y
CONFIG_BRIDGE_IGMP_SNOOPING=y
CONFIG_BRIDGE_NETFILTER=m
CONFIG_NF_TABLES_BRIDGE=m
CONFIG_NFT_BRIDGE_META=m
CONFIG_NFT_BRIDGE_REJECT=m
CONFIG_NF_CONNTRACK_BRIDGE=m
CONFIG_NF_TABLES_NETDEV=y
CONFIG_NF_TABLES_ARP=y
CONFIG_NFT_LOG=m
CONFIG_NFT_QUEUE=m
CONFIG_NFT_HASH=m
CONFIG_NFT_DUP_IPV4=m
CONFIG_NFT_DUP_IPV6=m
CONFIG_NFT_QUOTA=m
CONFIG_NF_CONNTRACK_EVENTS=y
CONFIG_NETFILTER_NETLINK_QUEUE=m
CONFIG_NETFILTER_NETLINK_LOG=m
CONFIG_NF_LOG_SYSLOG=m
CONFIG_IP_SET=m
CONFIG_IP_SET_BITMAP_IP=m
CONFIG_IP_SET_BITMAP_PORT=m
CONFIG_IP_SET_HASH_IP=m
CONFIG_IP_SET_HASH_NET=m
CONFIG_IP_SET_HASH_NETPORT=m
CONFIG_IP_SET_LIST_SET=m
CONFIG_MACVLAN=m
CONFIG_IPVLAN=m
CONFIG_BONDING=m
CONFIG_NET_TEAM=m
CONFIG_DUMMY=m
CONFIG_VXLAN=m
CONFIG_PPP=m
CONFIG_PPPOE=m
CONFIG_PPP_ASYNC=m
CONFIG_PPP_SYNC_TTY=m
CONFIG_PPP_DEFLATE=m
CONFIG_PPP_BSDCOMP=m
CONFIG_PPP_MPPE=m
CONFIG_NET_IPGRE_DEMUX=m
CONFIG_NET_IPGRE=m
CONFIG_NET_IPIP=m
CONFIG_IPV6_TUNNEL=m
CONFIG_IPV6_GRE=m
CONFIG_XFRM_USER=m
CONFIG_XFRM_INTERFACE=m
CONFIG_INET_ESP=m
CONFIG_INET6_ESP=m
CONFIG_INET_AH=m
CONFIG_INET6_AH=m
CONFIG_INET6_IPCOMP=m
CONFIG_IP_MROUTE=y
CONFIG_IP_MROUTE_MULTIPLE_TABLES=y
CONFIG_IPV6_MROUTE=y
CONFIG_IPV6_MROUTE_MULTIPLE_TABLES=y
```

### A.6 流量控制、IPSet 与 IPVS

```text
CONFIG_IP_VS=m
CONFIG_IP_VS_RR=m
CONFIG_IP_VS_WRR=m
CONFIG_IP_VS_LC=m
CONFIG_IP_VS_WLC=m
CONFIG_IP_VS_SH=m
CONFIG_IP_VS_PROTO_TCP=y
CONFIG_IP_VS_PROTO_UDP=y
CONFIG_NET_SCH_HTB=m
CONFIG_NET_SCH_FQ_CODEL=m
CONFIG_NET_SCH_FQ=m
CONFIG_NET_CLS_U32=m
CONFIG_NET_CLS_FW=m
CONFIG_NET_CLS_ACT=y
CONFIG_NET_SCH_INGRESS=m
CONFIG_NET_CLS_MATCHALL=m
CONFIG_NET_ACT_MIRRED=m
CONFIG_NET_ACT_GACT=m
CONFIG_NET_SCH_CAKE=m
CONFIG_IFB=m
CONFIG_CFS_BANDWIDTH=y
```

### A.7 无线与蓝牙

```text
CONFIG_RTL8XXXU=m
CONFIG_RTL8192CU=m
CONFIG_RT2X00=m
CONFIG_RT2800USB=m
CONFIG_MT7601U=m
CONFIG_RT2800USB_RT3573=y
CONFIG_RT2800USB_RT53XX=y
CONFIG_RT2800USB_RT55XX=y
CONFIG_ATH9K_HTC=m
CONFIG_BT_RFCOMM=m
CONFIG_BT_HIDP=m
CONFIG_BT_HCIBTUSB=m
```

### A.8 媒体、输入、声音、RTC 基础

```text
CONFIG_MEDIA_SUPPORT=m
CONFIG_MEDIA_SUPPORT_FILTER=y
CONFIG_MEDIA_CAMERA_SUPPORT=y
CONFIG_MEDIA_USB_SUPPORT=y
CONFIG_MEDIA_CONTROLLER=y
CONFIG_VIDEO_DEV=m
CONFIG_USB_VIDEO_CLASS=m
CONFIG_USB_VIDEO_CLASS_INPUT_EVDEV=y
CONFIG_INPUT_EVDEV=y
CONFIG_INPUT_MISC=y
CONFIG_KEYBOARD_GPIO=m
CONFIG_INPUT_GPIO_ROTARY_ENCODER=m
CONFIG_HID_MULTITOUCH=m
CONFIG_SND_SEQUENCER=m
CONFIG_USB_MON=m
CONFIG_RTC_DRV_PCF8563=m
CONFIG_RTC_DRV_HYM8563=m
```

### A.9 可选 02 的 GNSS/PPS/DS1307

```text
CONFIG_GNSS=m
CONFIG_GNSS_MTK_SERIAL=m
CONFIG_GNSS_UBX_SERIAL=m
CONFIG_PPS_CLIENT_LDISC=m
CONFIG_PPS_CLIENT_GPIO=m
CONFIG_RTC_DRV_DS1307=m
```

### A.10 可选 03 的 CAN

```text
CONFIG_CAN=m
CONFIG_CAN_DEV=m
CONFIG_CAN_RAW=m
CONFIG_CAN_BCM=m
CONFIG_CAN_GW=m
CONFIG_CAN_VCAN=m
CONFIG_CAN_GS_USB=m
```

### A.11 可选 04 的 I2C/GPIO/PWM/EEPROM

```text
CONFIG_I2C_MUX=m
CONFIG_I2C_MUX_PCA954x=m
CONFIG_GPIO_PCA953X=m
CONFIG_GPIO_PCF857X=m
CONFIG_PWM_PCA9685=m
CONFIG_EEPROM_AT24=m
```

### A.12 可选 07 的 DRM SSD130X

```text
CONFIG_DRM=m
CONFIG_DRM_SSD130X=m
CONFIG_DRM_SSD130X_I2C=m
CONFIG_DRM_SSD130X_SPI=m
```
