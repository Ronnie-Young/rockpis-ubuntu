# ROCK Pi S V1.3 GW2 · 驱动补齐、构建适配与审查报告

> 本文保留 GW2 驱动扩展时的历史记录。rc8 沿用驱动和内核版本号，已取消代理软件和专用网关策略。文件名、验证包及联网步骤以 [README](../README.md) 和[当前网络说明](GATEWAY.md)为准。

## 0. 结论

本轮已完成 GW2 的源码级改动：保留 GW1 网关、板级 DTB、启动链和用户空间基线，新增/补齐 exFAT、WireGuard、USB 第二网口、蜂窝与 USB 串口、二层/隧道、流量控制、容器前置能力、USB 无线/蓝牙、文件系统/块层、UVC/输入/RTC/PPS 等驱动，并同步修改内核配置合并、模块校验、镜像构建、板端检查、主动测试入口和文档。

**本文记录 GW2 构建前的源码复核。** 编译、镜像校验和发布结果见对应提交的 [Actions 记录](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/workflows/build.yml) 和 [预发布页](https://github.com/Ronnie-Young/rockpis-ubuntu/releases)。实机测试仍待完成。

现有工程包含 01、02、03、04、07、09。前五项只提供内核驱动、配置、检查与文档。09 由手动选择的独立诊断任务构建，**不进入普通镜像**。详见第 8 节。

## 1. 交付物

- 已修改工程：`rockpis-v13-ubuntu/`（本文件所在工程根）。
- 仓库中保留源码、补丁清单和验证工具。对应版本的源码快照和镜像可从预发布页获取。
- 关键输入：
  - `configs/expansion.config` 包括 191 个正向项和 13 个明确关闭的选项。
  - `configs/expansion.required` 逐项检查这 191 个正向项，含 Cortex-A35 PMU。
  - `configs/expansion.modules`：249 个新增期望模块 basename。
  - `configs/gw1.config`：GW1 验证包原件，原样保存；`manifests/gw1-config.sha256` 固定其 SHA256。
  - `configs/gateway.config`：相对 GW1 仅把 `LOCALVERSION` 改为 `-rockpis-v13-gw2`。
  - `configs/diagnostics.config`、`configs/diagnostics.required`：可选 09 的独立诊断覆盖层。
  - `configs/firmware.map`：驱动/配置/固件/固件包/必要性/边界映射。
- 审计与报告：
  - [CONFIG_AUDIT.md](CONFIG_AUDIT.md)：符号选择、隐藏依赖、模块/别名/固件、默认状态、GW1→GW2 变化。
  - [DRIVER_AUDIT.md](DRIVER_AUDIT.md)：原厂 776 个模块逐行处置与汇总；`module-review.csv` 776 行闭合。
  - `docs/module-review.csv`、`docs/package-review.csv`：可审查的完整清单（776 / 104 数据行）。
  - `scripts/audit-modules.py`：清单闭合和摘要校验器。
- 构建与验证入口：`scripts/kernel.sh`、`scripts/kernel-diag.sh`、`scripts/config-audit.py`、`scripts/verify-drivers.sh`、`scripts/verify.sh`、`scripts/verify-gateway.sh`、`scripts/rockpis-driver-test`、`scripts/check-rockpis.py`。

## 2. 基线与不可回退项

- 板型仍是早期 Radxa ROCK Pi S V1.3（PCB 20190910，RK3308，四核 Cortex-A35，ARM64）；没有套用 RK3308B-S、V2.0、S0、Pi E 等配置。
- 保持 UUID、PARTUUID、`configs/boot.cmd`、两份 DTB 和三段引导的偏移、长度、哈希。GPT 中 FAT 末尾和根分区起点随新容量调整，详见[磁盘布局](BOOT_ANALYSIS.md)。`scripts/verify.sh` 检查最终镜像的 FAT 容量、两份设备树的 PMU 节点与四路中断、内核标识和文件系统。
- 内核沿用 `manifests/patches.sha256` 固定的 3 份板级补丁和 `dts/v13.dtsi`。本轮没有新增设备树节点或更改引脚复用。外设的地址、晶振和 IRQ 需按实物确认。
- 运行策略：UART0 1500000n8、调压调频、热管理、看门狗、SDMMC/SDIO、以太网、USB 控制器、RTW88_8723DS 与蓝牙 H5、GPIO、音频、原有传感器/1-Wire 全部保留。
- 保留 SSH 首次改密、独立 host key、machine-id、自动扩容、日志限制、时区、locale 和 APT 引导保护。zram 与 tmpfs 的上限见[首次启动](FIRST_BOOT.md)。
- `sudo set-leds` 八种模式与原命令兼容；`sudo set-hardware` 39 个配置/冲突检查不增加、不减少；USB/IP 与 Gadget 默认关闭。
- 单网口旁路由、`nftables` 原生透明代理、v2rayA 2.5.18、网关默认停用、DNS 备用入口和私有配置导入保持不变。`configs/gateway.config`、`gateway.required`、`gateway.modules` 的既有条目全部保留（版本号除外）。
- 默认有线连接 [rootfs/ethernet.nmconnection](../rootfs/ethernet.nmconnection) 新增 `interface-name=end0`，并在 `/etc/NetworkManager/NetworkManager.conf` 设置 `no-auto-default=*`。这样新增 USB 网卡不会继承板载 DHCP 配置，也不会被 NetworkManager 自动生成第二个 profile 而当成 WAN；原有 end0 的 DHCP、DNS、稳定 MAC 策略不变。

## 3. 必做项

### 3.1 原生 nftables 透明代理

- 保留 `configs/gateway.config` 全部 24 个正向项和 1 个负向项（仅 `LOCALVERSION` 从 `-gw1` 改为 `-gw2`）。
- 保留 `configs/gateway.required` 的 29 项和 `configs/gateway.modules` 的 39 个模块。板端 `gateway.required` 合并网关片段的 24 个配置值与 29 个派生要求，共 53 行。构建阶段另逐行核对片段中的禁用项，包括 `# CONFIG_NETFILTER_XTABLES_LEGACY is not set`。
- 继续核对 `NF_TABLES` 的 inet/IPv4/IPv6、CT、mark、connmark、NAT、masquerade、REDIRECT、FIB、limit、reject、conntrack netlink、两族 `NF_TPROXY`/`NF_SOCKET`、TUN、VETH、网络命名空间和策略路由；`NF_NAT_REDIRECT=y` 无独立模块要求。
- 保留 `NFT_COMPAT`、`NETFILTER_XTABLES` 与 `xt_*`；明确禁止 `NETFILTER_XTABLES_LEGACY`、`IP_NF_IPTABLES`、`IP6_NF_IPTABLES`，不引入第二套 legacy 规则后端。`nft_tproxy` 与 `xt_TPROXY`、`nft_socket` 与 `xt_socket` 是不同路径，均保留。
- `gateway/rockpis-gateway-test` 在私有网络命名空间测试 guard、TCP/UDP TPROXY 的原始目的地址与端口，以及 53 端口 TCP/UDP REDIRECT 请求和应答。独立的 UDP 探针只统计发往 `198.51.100.20:52346` 的 `socket transparent 1` 命中，防止其他流量使测试误通过。无私有空间时拒绝运行。
- `gateway/rockpis-gateway`、`-check`、`-test` 的精确版本保护改为 `6.18.70-rockpis-v13-gw2`；`--builder` 仍只用于 CI 宿主内核探测并明确报告“CI host kernel only”。
- **未执行**：实机上的网关 DNS/TCP/UDP、停用保护、重复启动、网线重连、备用 DNS、还原 NetworkManager 配置回归。现有 `scripts/verify.sh` 与裸机流程仍需要成功构建后执行；不能在 Mac 上冒充。

### 3.2 exFAT 与可移动存储

- `CONFIG_EXFAT_FS=m`（内核实现，模块 `exfat`，文件系统 alias `fs-exfat`）；保留 FAT/VFAT、ext4、USB_STORAGE、SCSI 磁盘、loop。
- 补 `NTFS3_FS=m`、`FUSE_FS=m`、`F2FS_FS=m`、`BTRFS_FS=m`、SquashFS 常用解压（zlib/xz/zstd/lz4/lzo）、NFSv3/v4 client、CIFS（SMB2/3，`CIFS_ALLOW_INSECURE_LEGACY=n`）、MD/RAID 0/1/10/456、device mapper、dm-crypt、dm-snapshot、dm-verity、dm-thin、NBD、iSCSI TCP、SG、USB UAS、Realtek USB 读卡器。
- 新增官方包 `exfatprogs`（1.3.2-1 arm64）：`mkfs.exfat` 创建，`fsck.exfat` 检查/修复，`mount -t exfat` 由内核 exFAT 驱动负责；`exfatlabel`、`tune.exfat`、`dump.exfat` 也随包提供。
- `sudo rockpis-driver-test --storage` 只操作新建的 16 MiB 临时文件（优先 `/dev/shm`/tmpfs）和 `losetup --find --show` 新分配的空闲 loop：校验非 `/dev/mmcblk*`、非 `/dev/sd*`、测试前未占用、backing file 必须为自己，才执行 `mkfs.exfat`、`fsck.exfat -n`、读写挂载、ASCII 与中文文件名/内容 SHA256 回读、卸载、只读重挂再回读。任何一步异常会在 `finally` 中只清理本次挂载/loop/临时目录；无 tmpfs 或空闲 loop 时 SKIP。
- **未执行**：实际 loop/exFAT 主动测试；目标板没有对应外设时的只读检查只报 SKIP/MANUAL，不记 PASS。

### 3.3 WireGuard

- `CONFIG_WIREGUARD=m`，使用 6.18.70 树内实现；`# CONFIG_WIREGUARD_DEBUG is not set`。不安装 DKMS、另一套内核、WireGuard 元包或用户态隧道替代品。
- 官方 `wireguard-tools`（1.0.20250521-1ubuntu1 arm64）提供 `wg` 和 `wg-quick`。保留软件包创建的空目录 `/etc/wireguard`，属主和组均为 root，权限 0700。镜像不写入密钥或接口配置，不启用 `wg-quick@*.service`。
- `sudo rockpis-driver-test --network` 在两个随机命名、独立 netns 中做一次性双端测试：各自 veth 传输链路、文档测试网段、`wg` 内存密钥（写入 0600 tmpfs 文件，argv 只出现临时路径；不打印/不回传），检查 latest-handshakes、收发字节增量和隧道内 ping；测试前后比较 IPv4/IPv6 默认路由，结束时只删除本次创建的 netns/接口。无法创建 netns 或缺少能力时 SKIP，不降级到默认网络空间。
- **未执行**：真实 WireGuard 双端/性能；不推断小板满速。

## 4. 原厂功能恢复

逐族细节、完整符号/firmware/test ID 以 [DRIVER_AUDIT.md](DRIVER_AUDIT.md) 和 [CONFIG_AUDIT.md](CONFIG_AUDIT.md) 为准。本轮相对 GW1 新增 365 个 `CONFIG_*` 键并移除 12 个编译器元数据键；新增项含 357 个 y/m 开关（247 个 m、110 个 y，其中 9 个是编译器/工具链元数据位）。`=m` 由 164 增至 411，期望模块数 156 → 405（新增 249）。没有 GW1 语义 y/m 被降级。

| 分组 | 本轮落实 |
|---|---|
| USB 第二网口 | `USB_USBNET`、`USB_RTL8150/8152`、`USB_LAN78XX`、`USB_NET_AX8817X`、`AX88179_178A`、`SMSC75XX/95XX`、`CDCETHER/NCM/EEM`、`RNDIS_HOST`、`DM9601`、`SR9700/9800`；USB host 与板端 Gadget 仍是两个方向，Gadget 不改。 |
| 蜂窝与 USB 串口 | `USB_NET_CDC_MBIM`、`QMI_WWAN`、`USB_WDM`、`HUAWEI_CDC_NCM`、`USB_SERIAL_OPTION/QUALCOMM/SIERRAWIRELESS/SIMPLE`；保留 CDC ACM、CP210x、CH34x、FTDI、PL2303。没有 ModemManager、拨号器或默认 APN。 |
| 二层/路由 | `VLAN_8021Q`、`BRIDGE`+VLAN filtering+IGMP snooping、`BRIDGE_NETFILTER`、`NF_TABLES_BRIDGE`、`NF_TABLES_NETDEV/ARP`、`MACVLAN`、`IPVLAN`、`BONDING`、`NET_TEAM`、`DUMMY`、`VXLAN`、PPP/PPPoE/异步、GRE/IPIP/IPv6 隧道、XFRM/ESP/AH、组播路由、IPVS。没有默认创建任何网桥/VLAN/隧道。 |
| 流量与容器 | `IP_SET` 常用 hash/bitmap/list、IPVS 调度器、`NF_CONNTRACK_EVENTS`、日志/队列/计数/限额、`HTB`、`u32`、`FQ-CoDel`/`FQ`、`CFS_BANDWIDTH`；容器所需 namespaces/seccomp/overlayfs/veth/NAT/AppArmor 保留，不添加 Docker/containerd/Kubernetes 或额外防火墙服务。 |
| 无线与蓝牙 | 保留 SDIO `RTW88_8723DS`、UART RTL 蓝牙 H5。新增 `RTL8XXXU`（不启用 `UNTESTED`）、`RTL8192CU`、`RT2800USB`（含 RT33xx/35xx/3573/53xx/55xx）、`MT7601U`、`ATH9K_HTC`；`RFCOMM`、`HIDP`、`BT_HCIBTUSB`。重复匹配通过 `RTL8XXXU_UNTESTED=n` 和源码 device table 处理；不加入厂商外置驱动。 |
| 文件系统/块层 | 3.2 的存储列表；Btrfs/F2FS/FUSE/NFS/CIFS/SquashFS/MD/DM/NBD/iSCSI/UAS。NFSD、NFSv2 和 SMB1 明确不启用；NFS/CIFS/RAID/LUKS/iSCSI 只提供内核能力，未额外安装用户态服务。 |
| 音视频/输入/授时 | `MEDIA_SUPPORT`/`VIDEO_DEV`/`USB_VIDEO_CLASS`（主机 UVC 输入，不含 Gadget UVC 输出）、`INPUT_EVDEV`、`KEYBOARD_GPIO`、`INPUT_GPIO_ROTARY_ENCODER`、`HID_MULTITOUCH`、`SND_SEQUENCER`、`USB_MON`、`RTC_DRV_PCF8563/HYM8563`、`PPS_CLIENT_GPIO`。没有自动抓帧、录音或默认时钟源。 |
| 明确不做/不适配 | 其他 SoC、无总线的 PCIe/显示管线、旧 vendor 无线/MTD/DVB 私有补丁、legacy ip_tables/ebtables 后端、NFSD、ModemManager、桌面、开发工具链、btop、额外 swap。776 行逐项理由见 `docs/module-review.csv`（415 明确暂缓、130 本轮新增、75 不适配、67 保留、41 改名/合并、29 移除且无替代、19 已内建）。 |

## 5. 配置、构建与验证改动

### 5.1 配置基线

- `configs/kernel.conf` 与 `configs/required` 的 rc3 原始 96 项未改。
- `configs/gw1.config` 精确保存 GW1 验证包原文（SHA256 `cb32985a65b48293f5de34711439192c8feb1a1fe6d6c277027fb55e62add95a`）；`configs/gateway.config` 只改版本号。
- `configs/expansion.config` 在同样输入、同一编译器基线下叠加。`scripts/config-audit.py assert` 要求每个非注释片段行（含负向）在最终 `.config` 中精确保留，并检查 `gateway.required`、`expansion.required`、`configs/required`。
- 新增 `BRIDGE_NETFILTER=m`、`NF_TABLES_BRIDGE=m` 等后，审计已更新为模块 405 / 新增 249、`=m` 411；没有将 bridge netfilter 列为未补缺口。

### 5.2 `scripts/kernel.sh` 流程

1. 校验 Linux 6.18.70 tar 的固定 SHA256、三份 Armbian 补丁的 SHA256、`configs/gw1.config` 的 SHA256；保留 `--strip-components=1`、Makefile/`merge_config.sh` 存在性检查。
2. rc3：`configs/kernel.conf` → `olddefconfig`，精确要求 `CONFIG_LOCALVERSION="-rockpis-v13"`。
3. GW1 重建：以 rc3 配置 + 临时 `gateway.config`（只把版本改为 `-gw1`）合并 → `olddefconfig`；保存 `config.gw1.rebuilt`，并用 `config-audit.py compare --fail-on-semantic` 对比固定 `configs/gw1.config`。保留固定原件为 `config.gw1`；编译器/工具链字段单列，编译器基线字段（GCC/Clang 类型、版本、AS/LD 身份与版本）不匹配时失败。
4. GW2：从 GW1 重建结果继续合并 `gateway.config`（gw2）与 `expansion.config` → `olddefconfig`，精确要求 `-rockpis-v13-gw2`。所有输入/脚本/配置和补丁摘要进入 `.prepared`、`inputs`、`inputs.sha256` 与缓存 key。
5. 输出 `config.rc3`、`config.gw1`、`config.gw1.rebuilt`、`config`、`baseline.txt`、`config.diff`（GW1→GW2）、`config.rc3-to-gw2.diff`，并生成 `config.semantic.diff`、`config.metadata.diff`、GW1 重建对比的语义/元数据报告。
6. 构建 DTB（`DTC_FLAGS=-@`）、Image、模块；清除旧模块树后 `modules_install`/`depmod`，要求 `modules.dep(.bin)`、`modules.alias(.bin)`、`modules.builtin` 存在；对 `gateway.modules` + `expansion.modules` 每个模块检查 `modinfo` 文件名、目录、vermagic，并检查所有安装 `.ko` 的 vermagic，旧版本模块无法混入。
7. 保留 System.map、DTB、USB/IP 用户空间源码、COPYING/LICENSES、三份补丁原件、编译器和 `files.sha256`/`kernel.tar`。

### 5.3 工作流与产物（GW2 初版）

以下为历史构建记录。当前入口和产物名称见[手动构建](BUILD.md#手动构建)。

- 只有 `workflow_dispatch`；无 push/schedule/PR 触发，无默认发布。`kernel_only=false`、`sdnand=false`、`led_mode=io`、`release_tag` 留空是完整 TF 构建参数。
- x86_64 `kernel` 任务与 `ubuntu-24.04-arm` `image` 任务仍分离；ARM 任务只依赖校验过的 `output/kernel.tar`（输入/文件 SHA256、补丁、GW1 原件、release、语义 diff 都为 0）。
- 新缓存前缀 `arm64-cross-gw2-v1-…`；旧 rc3 缓存仅用于对照 `rc3.dtb`，不当作 GW2 产物。内核任务还会运行：
  - `tests/test_board_check.py`、`tests/test_gateway.py`、`tests/test_config_audit.py`、`tests/test_gw2_manifest.py`、`tests/test_driver_test.py`；
  - `bash -n` 与 `actionlint` 可在本地使用；构建中运行 `bash -n`。
- 镜像：`rockpis-v13-ubuntu-26.04.1-arm64-gateway-gw2.img.xz`；验证包 `gateway-gw2-verification`；单文件上传 `archive: false`；`release` 任务才申请 `contents: write`，仍拒绝同名 tag/Release，并以单个 XZ 附件和 SHA256 核对上传结果。
- 新增 `diagnostic_kernel` 手动输入（默认 false）和独立 `kernel-diag` 任务：独立源码树/输出/缓存 key/产物 `linux-arm64-gw2-diag`，不参与 `image`/`release`，诊断配置含 ftrace/debugfs/function(function_graph)/syscall tracing/kprobe events，`DEBUG_INFO_NONE=y`，禁止 BTF、PSTORE/FTRACE persistent/boot-time tracing。普通 `configs/expansion.config` 不包含任何诊断选项。
- 新增 `scripts/verify-drivers.sh`（由 `verify.sh` 调用）检查：配置片段逐行、249 个模块的 rootfs/ext4 存在/vermagic/依赖/ARM64 ELF、alias、固件映射、工具、包架构/大小、无 WireGuard key/服务/自动 qdisc/接口配置、无 ModemManager、`modules-load.d` 只有原有 `i2c-dev`。

### 5.4 用户空间与默认行为

- `rootfs/packages` 仅新增：`exfatprogs`、`wireguard-tools`、`linux-firmware-mediatek`、`firmware-ath9k-htc`。没有添加 btop、ModemManager、桌面或额外守护进程。PPPoE 拨号所需 `pppd/pppoe`、RAID/LUKS/iSCSI 的用户态工具、NFS/CIFS 客户端、蜂窝拨号器和 GNSS 时间同步程序均未安装；本轮只提供内核能力，不自动拨号或挂载。
- 固件：保留 `linux-firmware-realtek`（rtl_nic、rtlwifi、rtl_bt、rtw88）；新增 mediatek 包（`rt2870.bin.zst`、`mt7601u.bin.zst` 等）和 ath9k-htc 包（`ath9k_htc/htc_7010-1.4.0.fw`、`htc_9271-1.4.0.fw`）。BCM/Intel USB 蓝牙固件包明确未装，驱动与符号可用不等于完整支持。
- `/etc/modules-load.d` 中只允许主动加载 `i2c-dev`，发行版的空配置或注释不算加载项。新增驱动不自动创建隧道、配置密钥或挂载存储。NetworkManager 使用 `no-auto-default=*`，仅将有线 DHCP 配置绑定 `end0`，以免新插入的 USB 网卡自动接管默认路由。实机首次启动应确认 `ff4e0000.ethernet` 对应 `end0`，否则可能无法通过有线 SSH 登录。
- 板端只读入口 `sudo rockpis-check` 接受 `rc2/rc3` 基线、`-gw1`、`-gw2`；GW2 才读取 `/usr/lib/rockpis/expansion.required|modules` 并校验全部 249 个模块 vermagic（`modinfo`，不加载）。新增工具/固件/关键模块检查，缺项 FAIL，空硬件 SKIP/MANUAL。
- 主动入口 `sudo rockpis-driver-test`（默认只读；`--network`、`--storage`、`--all`）。退出码：0 全部 PASS、1 FAIL、2 有 SKIP/UNVERIFIED、3 非目标 GW2/无 root。

## 6. 实际执行的检查与未执行项

### 6.1 修订后的复核结果

- 对照 Ubuntu ARM64 软件包中的文件清单，修正 WireGuard 空目录断言。MT7601U 的 `mt7601u.bin.zst` 是相对链接。校验时分别检查链接和 `mediatek/mt7601u.bin.zst` 的实际内容。镜像读取依据见 e2fsprogs 的 [目录输出](https://github.com/tytso/e2fsprogs/blob/v1.47.2/debugfs/ls.c#L110-L113)和[短链接输出](https://github.com/tytso/e2fsprogs/blob/v1.47.2/debugfs/debugfs.c#L910-L912)。
- 对照 GW1 固定配置、Linux 6.18.70 构建规则和原交付中的 Kconfig 静态结果，249 个预期新增模块均有构建规则。修复验证脚本只从 ext4 抽查 11 个文件的问题。云端生成镜像后，每个新增模块都要通过 ARM64、版本、依赖和 ext4 字节比较。
- 补回网关运行时配置检查。新增 UDP 原目标和回包断言，VLAN 测试跨两个命名空间发送。临时资源清理时核对命名空间标识、挂载来源和 loop 后端，拒绝操作被替换的资源。可重复的模拟用例已加入测试文件。
- 工作流逐个检查 Shell 脚本语法，缺失必需的测试文件或审计清单会失败。复核使用 `actionlint -no-color .github/workflows/build.yml`（1.7.12）、`shellcheck -x`（0.11.0，两个内核脚本、根文件系统构建与配置、三个验证脚本）、Pyflakes 3.0.1（12 个 Python 程序和测试文件）和 `git diff --check`，未报告错误。没有在 Mac 运行工程脚本或编译内核。
- 修订后的单元测试、GCC 编译、镜像回读和实物外设测试均待执行。下表记录原交付时的检查，不能用作修订版通过测试的依据。

### 6.2 DeepSeek 原始交付记录（修订前）

| 检查 | 结果 |
|---|---|
| `python3 -B tests/test_board_check.py` | 20 tests OK（macOS mock；无根/无真实设备） |
| `python3 -B tests/test_driver_test.py` | 22 tests OK（新加 I2C_MUX_PCA954x 大小写解析用例后） |
| `python3 -B tests/test_gateway.py` | OK |
| `python3 -B tests/test_gw2_manifest.py` | 9 tests OK（含 776/104 行闭合、空值、决策枚举） |
| `python3 -B tests/test_config_audit.py` | 9 tests OK |
| `python3 -B scripts/audit-modules.py` | OK（776/104 行闭合，决定分布已记录） |
| `bash -n`（改动/新增 shell）、`shellcheck -x`、`actionlint`、`git diff --check` | clean（本机 macOS；Linux 隔离环境复跑待 CI） |
| 6.18.70 Kconfig 静态评估（Kconfiglib + 本地源码） | expansion 187 项与最终语义值一致；最终 1840 个 `CONFIG_*`、`=m` 411、`=y` 1332；`bridge_netfilter=m` 已含。**不是 `make olddefconfig` 的 GCC 构建结果** |
| 诊断 Kconfig 静态评估 | 诊断覆盖层得到 `FTRACE/DEBUG_FS/FUNCTION_TRACER/...`，无 BTF/PSTORE/BOOTTIME_TRACING，release 后缀 `-gw2-diag` |
| config-audit 语义/基线检查 | GW1 固定配置对本地 Clang 生成的重建结果：0 语义差、28 个编译器元数据差；基线字段按 Clang/Apple 环境预期 FAIL，**所以不能用本机结果代替 CI 的 GCC 13.3 基线** |
| 原始网关和网卡检查范围 | 见交付时测试文件。修订后新增的资源归属、UDP 及网关清单用例仍需在 CI 中执行。 |
| `git diff --check`、Python `py_compile` | clean |

### 6.3 源码复核时尚未执行的项目

- **没有运行任何内核编译、modules_install、`make olddefconfig` 的 GCC 交叉构建或 GitHub Actions 工作流**。因此没有 `Image`/DTB/模块二进制、没有新的 `.img.xz`、没有 CI 构建链接、没有可核验的最终 SHA256；也不能声称 249 个模块/新固件已进入成品镜像。
- **没有在 ROCK Pi S 实物上启动或验收**：四核/内存/zram、温度、TF 扩容、LED 蓝写绿读、空闲灭灯、SSH 首次改密、DHCP/DNS、板载 Wi-Fi 随机 MAC、蓝牙配对、冷启动 3 次/重启 5 次/24 小时稳定性均未由本轮重新验证；rc3 的旧实机记录只适用于旧版本。
- **主动测试待执行**。`rockpis-driver-test --network`、`--storage`、`--all` 需要目标板和 root 权限。WireGuard 握手、netns、CAKE、vcan/CAN 和 exFAT loop 均待验证。
- **没有运行完整外设测试**：`tests/hardware.py`、`tests/personalize.py`、`tests/grow.sh`、`tests/led-modes.sh`、`tests/gateway-https.sh` 依赖装配后的 `work/root`/DTB/镜像或 Linux 工具，未在本轮执行；`verify.sh` 在构建后仍会运行相应检查（其中 gateways HTTPS 只做语法/core 检查或按既有流程）。
- **没有做真实硬件验证**：USB 网卡/读卡器/UVC/摄像头/串口/蜂窝/CAN/SPI/I²C 扩展/OLED/GNSS/PPS/RTC 的插拔、固件加载、设备 ID 和性能均待用户按第 7 节上板。
- **Linux 隔离环境检查待执行**。CI 需要复跑修订后的静态检查与单元测试。
- 原始补丁和源码包的检查仅适用于修订前快照。对当前工作树不要重复应用 `rockpis-gw2.patch`。

## 7. 交给用户的命令表

| 命令 | 运行位置 | 加载模块 | 写临时文件 | 需要外设 | 改变网络 | 退出码/清理 |
|---|---|---|---|---|---|---|
| `sudo rockpis-check` | 目标板（GW2） | 否（`modinfo` 只读） | 否（默认只读；`--full` 另见下） | 否（无硬件部分 SKIP/MANUAL） | 否 | 0 无 FAIL/WARN；1 FAIL；2 WARN；3 非目标环境。不改灯/服务 |
| `sudo rockpis-check --full` | 目标板 | 否 | 1 MiB 匿名临时文件（直接 I/O，自动释放） | 否 | 访问 Ubuntu 归档校验签名；不改规则 | 同上；`/var/tmp` 空间不足 SKIP |
| `sudo rockpis-gateway-check --expect stopped` | 目标板 | 否 | 否 | 否 | 只读查询 | 0 通过；1 发现不符；不在默认网络写规则 |
| `sudo rockpis-gateway-test` | 目标板（私有 netns） | 自动加载所需 nft/内核模块 | 仅私有 netns 资源 | 否 | 不污染 SSH 所在命名空间；拒绝无私有 ns/无 root | 0 成功；1 失败（消息以 stderr 为准）；netns 子进程退出即销毁，不 flush 全规则集 |
| `sudo rockpis-driver-test` | 目标板 | 否（只 `modinfo`） | 否 | 否 | 否 | 0 静态全 PASS；1 FAIL；2 SKIP；3 非 GW2/非 root |
| `sudo rockpis-driver-test --network` | 目标板（2 个私有 netns） | 自动加载 veth/bridge/8021q/wireguard/sch_cake/ifb/vcan/CAN 等 | 临时 tmpfs WireGuard key 文件与临时 netns（消失） | 否（虚拟测试） | 不触碰默认 ns；需 CAP_NET_ADMIN/SYS_ADMIN | 0/1/2；`finally` 只删本次命名空间、接口、key 文件 |
| `sudo rockpis-driver-test --storage` | 目标板 | 自动加载 exfat/loop；只读其他模块 | 16 MiB tmpfs 文件 + 新空闲 loop + 临时挂载点 | 否（安全 loop 环境） | 否 | 0/1/2；`finally` 只卸载/解绑/删除本次资源；无 loop 或空间 SKIP |
| `sudo rockpis-driver-test --all` | 目标板 | 同上（只读静态 + 主动） | 同上 | 否 | 同上 | 0/1/2；任何 SKIP 会返回 2 |
| `python3 -B tests/test_*.py`（本地/macOS） | 开发者主机 | 否 | 临时目录/mock | 否 | 否 | 仅单元回归，不等同板端/CI |
| `workflow_dispatch` 完整构建 | GitHub Actions | 云端构建 | 云端产物 | 否 | 无生产网络 | 参数见第 5.3 节；未经授权不触发 |

板端验收建议顺序（第 7.2 节要求）：先在**备用 TF** 烧录、改 rock 初始密码、核对默认 DHCP/SSH/四核/内存/温度/TF 扩容/自启/LED 蓝写绿读和空闲灭灯；再执行 `rockpis-driver-test --network`、`--storage`、`rockpis-gateway-test`（私有 netns）和实际网关客户端；按有无硬件逐一验证 USB 网卡、UVC、串口、CAN、I²C/SPI 扩展、OLED 等热插拔；最后做冷启 3 次、重启 5 次、24 小时内存/温度/日志记录。任何未做的项留空，不要打勾。

## 8. 已纳入的扩展功能（01、02、03、04、07、09）

- **01 智能排队**：已启用 `NET_SCH_HTB/FQ_CODEL/FQ/CAKE`、`NET_CLS_U32/FW/ACT`、`NET_SCH_INGRESS`、`NET_CLS_MATCHALL`、`NET_ACT_MIRRED/GACT`、`IFB`。`rockpis-driver-test --network` 在私有 ns 里创建/确认/撤销 CAKE 与 IFB/ingress/u32/mirred；默认不设置任何 qdisc，不改默认路由。未实测同口进出/代理路径的 CPU、温度、双向延迟和丢包；不得在未确认路径前套用整形。
- **02 GNSS/PPS/RTC**：`GNSS=m`、`GNSS_MTK_SERIAL=m`、`GNSS_UBX_SERIAL=m`、`PPS_CLIENT_GPIO=m`、`PPS_CLIENT_LDISC=m`、`RTC_DRV_DS1307=m`（DS3231 由 rtc-ds1307 支持）；`NTP_PPS` 在 `NO_HZ_COMMON=y` 下不可选。未自动更换 timesyncd、未启用服务；断电保持时间/串口 PPS/GNSS 需实物验证。
- **03 USB-CAN**：`CAN=m`、`CAN_DEV=m`、`CAN_RAW=m`、`CAN_BCM=m`、`CAN_GW=m`、`CAN_VCAN=m`、`CAN_GS_USB=m`；`--network` 创建唯一 vcan 并在子进程中用 `AF_CAN/CAN_RAW` 发送/接收 8 字节帧，验证 ID/长度/载荷。没有物理 CAN 台架测试，不猜测 MCP2515 引脚/晶振/中断。
- **04 传感器/PWM/GPIO 扩展**：`I2C_MUX_PCA954x=m`、`GPIO_PCA953X/PCF857X=m`、`PWM_PCA9685=m`、`EEPROM_AT24=m`（`I2C_MUX` 已在基线）。未生成任何猜测 DT 节点，不占用外部负载 GPIO；地址/电平/供电/冲突需用户按实物确认。
- **07 OLED/SPI 小屏**：`DRM=m`、`DRM_SSD130X=m`、`DRM_SSD130X_I2C=m`、`DRM_SSD130X_SPI=m`，覆盖 SSD1306/SH110x 的 I²C/SPI tiny DRM 接口；没有引入桌面、framebuffer console、图形登录或显示服务。也可继续用已有 I²C + 用户态驱动，但本轮没有附带“网速/温度/IP”显示程序，也没有猜测面板地址/引脚；需按实物确定后接入。
- **09 独立诊断内核**：新增 `configs/diagnostics.*`、`scripts/kernel-diag.sh`、workflow `diagnostic_kernel` 手动输入及独立 `kernel-diag` 任务。诊断 release `6.18.70-rockpis-v13-gw2-diag`，默认 false，不进入 `output/kernel`、普通 `configs/expansion.config` 或镜像；使能 ftrace/function/function_graph/syscall/kprobe/tracepoints/debugfs，禁用 BTF/PSTORE/boot-time tracing。工具链/体积/常驻内存的具体数字要等一次获批 CI 诊断构建才有实测值，本轮没有编造。

## 9. 发布和回滚

- GW2 的首个预发布候选为 `v26.04-rc4`，使用 TF 卡启动、`sdnand=false`、`led_mode=io` 和 `diagnostic_kernel=false`。
- 在 `main` 手动运行完整工作流，`release_tag` 留空时仅构建。填写新标签时，发布任务会回读同一构建的镜像，复核提交、SHA256 和 XZ 完整性，再附加单个 `.img.xz`。
- 保留旧标签和预发布。配置差异、软件包版本和验证结果随对应 Actions 运行的 `gateway-gw2-verification` 工件提供。
- 回滚首选**新 TF 完整烧录旧镜像**；旧卡离线保留，与同 UUID 副本分开。先恢复测试客户端原网关/DNS，再按 `rockpis-gateway rollback` 的既有流程恢复网关、恢复原 DHCP；不原地覆盖正在使用的卡。不要只替换内核/模块目录：GW1/rc3 用户态套件、initramfs、两份 DTB、boot.scr、boot.sha256、固件、额外 DTB、验证脚本和 gateway/check 版本互相耦合；没有可靠回退入口时只用备用卡。备份/私钥/配置不得进入源码或 Actions。

## 10. 待验证项和适配边界

1. 在实机确认板载 `end0` 的 DHCP 和 SSH，插入 USB 网卡后检查默认路由。
2. 用备用 TF 卡逐项完成 [实机验收](TEST_REPORT.md)，重点核对冷启动、TF 扩容和网关停用后的网络恢复。
3. 固件缺口：BCM/Intel USB 蓝牙未装；`rtl8723bu_bt.bin` 不在 Ubuntu realtek 分拆包（`rtl8xxxu` 的 BT coexistence 标 unknown）；板载 RTL8723DS 文件由工程已有固定 manifest 提供。是否接受这些边界或另加官方/上游固件待定。
4. `RTL8XXXU`/`RTL8192CU` 的重复 ID 通过 `RTL8XXXU_UNTESTED=n` 处理；若实际 USB WiFi 出现 ID 不匹配，需用设备 `lsusb`/`modinfo` 证据调整。
5. 是否要将额外玩法从“驱动/配置+文档”扩展到用户态应用（如 01 的自动 qdisc 管理、02 的 gpsd/chrony 集成、07 的 OLED 显示程序）；本轮按任务要求没有擅自扩大范围或默认启用服务。
6. 编译器基线：固定 `configs/gw1.config` 用的是 GCC 13.3.0/AS 2.42；CI 必须继续使用同一 GCC/binutils 基线，否则 `config-audit.py` 会按设计失败并提示。若 runner 更新到新工具链，需要有意更新基线并重新记录。
7. 是否加入 PPPoE 拨号（`pppd`/`pppoe`）、RAID/LUKS/iSCSI/NFS/CIFS 用户态工具、蜂窝拨号器或 GNSS 同步程序。这些会扩大镜像/依赖或改变联网行为；当前只启用内核能力，未自动安装、启用或配置。
