# 变更记录

## v26.04-rc10 · 首次启动与 SSH

- 修复 rc9 和 Actions #20 的 ext4 可写空间不足。打包时扣除两类保留块，再为首次扩容前的写入留出至少 8 MiB。
- ARM64 构建在未扩容的镜像副本上写入扩容记录、初始化 SSH 并检查 22 端口。失败时停止发布。

## v26.04-rc9 · 紧凑镜像（首次启动有缺陷，请用 rc10）

- 新镜像合并 `/boot`、`/tmp` 和根分区，按内容收缩 ext4。首次启动在卡尾单独划分 swap，Actions 的 `swap_mib` 默认 256 MiB。
- 移植 EAIDK-310 的 `set-memory` 菜单、预览和重启生效机制，增加压力采样。新卡默认 A，先用 ZRAM 再用 TF。新内核编入可选的 B（ZSWAP）。
- 交互式 SSH 登录显示设备、温度、可用内存、交换区、存储和本地网络摘要。
- Actions 使用 `target` 选择四种构建组合，支持关闭内核复用。仍只手动触发，发布标签默认留空。

## v26.04-rc8 · 通用镜像

- 移除预装 v2rayA、代理核心、规则库、服务覆盖、DNS 和网关专用防火墙。保留网络内核模块及固定 IP 试配。确认地址不再启用转发。
- 出厂镜像检查与可选应用的安装测试分离。Actions 使用临时副本及独立网络客户端测试端口分享，重新核对 XZ 摘要。
- 仅匹配开发板和 Cortex-A35 核心时向原生 ARM64 程序提供 CPU 名称。不预装或修改 btop。启动链、设备树、分区、zram 与蓝写绿读保持原设置。

## v26.04-rc7 · 网关试配与 PMU 验收

- 网关临时改址后复查地址和默认路由。保留 180 秒自动回退，并记录上次试配失败阶段。
- 增加 `sudo rockpis-gateway-check --expect ready`，在代理启动前核验地址持久化、防护和转发。
- `sudo rockpis-check` 改查 perf 事件源总线。保留 rc6 内核、启动链、容量、网络驱动与 LED 设置。

## GW2 · 启动卷容量与 Cortex-A35 识别

- 新镜像为 `/boot` 提供 64 MiB 数据区。根分区起点改为 81 MiB，继续自动扩容。原厂三段引导和设备树不变。旧卡无需修改。
- `/tmp` 上限为 128 MiB。512 MiB 和 256 MiB 板的 zram 分别提供 256 MiB 和 128 MiB 交换容量。
- 内核启用 ARM PMUv3。保留原版软件的 CPU 识别逻辑，镜像不预装 btop。新增[板端容量与 PMU 检查](docs/BOARD_CHECK.md)。

## v26.04-rc4 · GW2 驱动扩展

- 以 `6.18.70-rockpis-v13-gw2` 为工作版本，保留 `configs/gw1.config` 原件、rc3 基线和全部启动链/DTB/分区布局；`configs/gateway.config` 仅改 `LOCALVERSION`。内核脚本按 rc3 → GW1 → GW2 留档，逐行校验正向和负向片段，输出 `config.diff` 与 `config.rc3-to-gw2.diff`。
- 新增 [GW2 增量配置](configs/expansion.config) 与 249 个模块清单：exFAT、NTFS3、F2FS、Btrfs、FUSE、SquashFS、NFS/CIFS、MD/DM、UAS；WireGuard；USB 第二网口、蜂窝/串口、二层/路由/隧道、IPVS、CAKE/HTB/FQ-CoDel、容器前置；USB 无线/蓝牙、UVC、输入、RTC/PPS、CAN、I²C/GPIO/PWM 扩展与 SSD130X DRM。
- 新增官方包 `exfatprogs`、`wireguard-tools`、`linux-firmware-mediatek`、`firmware-ath9k-htc`；不新增 ModemManager、btop、WireGuard 服务或自动网络/挂载配置。默认 NetworkManager 有线配置现在只匹配板载 `end0`，新增 USB 网卡不会被自动当作 WAN。
- 新增 `rockpis-driver-test`（默认只读；`--network`、`--storage` 主动测试）、GW2 版本感知的 `rockpis-check`、`verify-drivers.sh`、`configs/firmware.map`、配置/驱动完整审计与 `docs/GW2.md`。CI 增加独立可选的 `diagnostic_kernel` 任务（不进入普通镜像），并更新 GW2 产物名与缓存前缀。
- 通过 [GitHub Actions](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/workflows/build.yml) 构建和验证镜像。GW2 尚待实机验证，请使用备用 TF 卡，保留原系统卡。

## GW1 候选版

- 在 rc3 硬件基线上加入 6.18.70-rockpis-v13-gw1、Netfilter、nftables 与策略路由校验。保留蓝写绿读、TF 布局和原设备树。
- 预装 v2rayA 与核心 2.5.18，出厂停用。加入单网口试配、自动回退、DNS 备用入口和隔离测试。见[网关说明](docs/GATEWAY.md)。
- 增加最终配置差异、模块清单与 SHA256 验证包。启用新镜像文件名，原卡不做原位升级。

## rc2 之后的修正

- 公开镜像不再安装 btop。构建时回读 ext4 核对软件包清单和可执行文件，板端验收不依赖监控软件。
- 修复自动扩容服务的 lsblk 选项冲突。保留 TF 控制器、分区数、起点与 UUID 校验，增加不完整设备列表和额外分区的拒绝测试。
- 加入 RTL8723DS 蓝牙专用固件、配置和许可文件的固定来源与 SHA256。板端分别提示蓝牙固件问题和 Wi-Fi 地址异常。
- 用每次打包生成的五个启动文件摘要对照 FAT 内容，验收工具仍能检查原版 rc2。

## V1.3 外设支持

- 增加英文菜单 `sudo set-hardware`，39 个可选设备树配置，检查引脚冲突及 I²C 地址。默认保留 UART0、板载网络和供电配置。
- 提供 GPIO、I²C、SPI、UART、PWM、I²S、内置编解码器、ADC、单总线、环境光、温湿度、气压、电流和惯性传感器驱动与工具。
- 增加 USB Gadget 和 USB/IP，默认均关闭。只读演示盘与系统盘隔离。仍以 TF 卡启动，外设改动可从 FAT 分区撤回。
- 为两种基础 DTB 增加合并和复用验证，检查目标用户空间的工具、内核模块和服务。详见[外设说明](docs/PERIPHERALS.md)。

## V1.3 候选镜像 v26.04-rc1

- LED v4.1.1 新增 `sudo set-leds`，无参数直接打开英文菜单，兼容旧命令及配置。镜像构建增加普通用户 sudo 菜单测试。
- 支持在手动完整构建时明确填写新标签，将唯一的镜像附件发布到 GitHub Releases 预发布区。留空只构建。

## 早期测试构建

- 固定 Radxa 20210924 引导链与检查值，拆分独立 GPT、FAT 和 ext4。
- GitHub Actions 手动交叉编译 6.18.70，单独组装 26.04.1 ARM64。默认 TF 启动，实验性 SD NAND 仅作为数据设备。
- 增加 LED v4、NetworkManager、btop、公钥首启、zram、扩容、验证脚本和中文诊断说明。
- 通过显式临时 CA 文件修复 Ubuntu Base 初始 HTTPS 请求。首个 TF 版完整构建和静态检查通过，实机未验收。
- 支持在本地设置 rock 的 SSH 密码、生成独立密码或使用公钥。新增隔离的回环登录测试，可在开机前个性化凭据。
- 默认镜像支持 rock / rock 首次 SSH 登录并强制改密。可用预设公钥或自选密码替代。增加真实回环 SSH 改密和重连测试。
- 为后续镜像显式指定 initramfs 的 ext4 检查工具，验证清单并在报告中记录成品下载摘要。
- 完整构建成功后仅上传一个可直接烧录的 `.img.xz`，在 Actions 摘要提供链接和 SHA256。保留可选的本地凭据注入及独立内核构建。
- 预装 LED v4.1.0，新增八种持久预设、中文菜单、构建选项和切换测试。回读 ext4 检查配置、管理命令和服务启用状态。
