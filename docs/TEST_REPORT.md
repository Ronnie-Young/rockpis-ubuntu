# 验证记录

## rc9 首次启动失败

[Actions #20](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/52976139192) 和 [#21（rc9）](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/53106070436) 的 473 MiB 根分区都有 418 个空闲块，低于 ext4 内部保留的 2421 个块。ARM64 虚拟机挂载 rc9 副本后可用空间为 0 KiB。写入扩容记录、生成 SSH 主机密钥均返回 `No space left on device`，sshd 报告 `no hostkeys available`。

用 #20 原文件重新打包的本地测试版根分区为 495 MiB，扩容前可用 8632 KiB。相同测试能写入扩容记录并收到 OpenSSH 响应，板主确认这份本地镜像可以启动。后续每次构建独立检查成品，结果见 `packed-root.txt`。

## rc8 通用版验证范围

本版需分别核对 XZ 内的软件清单与临时副本的局域网代理。新的 `minimal-verification` 报告内，`gateway-tests.txt` 检查无预装代理、无残留服务及配置，`manual-lan.txt` 记录另行安装后的隔离客户端测试，`runner-netns.txt` 只描述运行器内核。每次结果以对应 Actions 日志为准。实机需核对四行 CPU 型号、原版 btop 标题、TF 启动、固定地址确认后转发保持原状，以及自己安装后的面板、HTTP 和 SOCKS5。以下均为历史版本记录。

## rc6 实机反馈与后续修复

板主使用 rc6 在早期 V1.3 上完成有线 SSH 登录。`rockpis-check --full` 给出 44 PASS、0 FAIL、2 WARN、1 SKIP、3 MANUAL。引导区、GPT、ext4 扩容、TF 直接读写、Ubuntu 归档签名和有线 DHCP 通过。`/boot` 共 64 MiB，剩余 37.69 MiB。`/tmp` 共 128 MiB，zram 交换区 256 MiB。磁盘计数符合预期，灯光颜色和长期稳定性仍需观察。

驱动测试 22 项通过，含隔离的 WireGuard 和临时 exFAT 镜像读写。网关测试在网络命名空间内通过 TCP/UDP TPROXY、两种 53 端口重定向及 Socket 匹配。未接入 UVC 设备。Wi-Fi MAC 警告仍在，未验无线重连。

内核报告 Cortex-A35 PMU 已启用并提供 7 个计数器。旧版验收遗漏平台子目录导致误报。另一次单网口试配中，临时地址已经可登录，确认阶段却没有成功标记。之后板端恢复 DHCP，未写入网关配置。日志未记录首次试配失败的细节。rc7 增加地址和路由复查、失败阶段记录与 `--expect ready`。新版本的地址确认、重启持久性、真实客户端 DNS 和代理出站仍需上板验证。

## 已取得的证据

- Radxa 原件的 MD5、独立 SHA256、679 段 bmap、主备 GPT CRC、分区边界和引导区间隙均通过。DDR、miniloader 与 BL31 两段逐字节匹配，原始配置、内核、DTB、overlay、initrd 已提取。参见[启动链报告](BOOT_ANALYSIS.md)。
- 板主报告 Buster 和 Wiki 上标为 Bionic 的 Ubuntu 均可用。独立下载该页指向的 Buster 原件，核对 MD5、SHA256、681 个 bmap 范围、两份 GPT、三段引导和 9 个 FAT 文件。结果见 [buster.json](../manifests/buster.json)。
- 完整校验 Armbian 对照压缩文件的 SHA256，并从开头 17 MiB 核对引导组件和 FIT。板主保留的同名 Armbian 文件和 Focal 原始文件均经独立 SHA256 复核，与本次分析文件完全一致。没有故障卡的回读结果。
- [GitHub Actions 50705863124](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50705863124) 的 kernel 作业成功。提交 7f58c13，aarch64-linux-gnu-gcc 13.3.0，Linux 6.18.70-rockpis-v13。产物为 15816712 B ARM64 Image、37389 B DTB、76 个 .ko 和对应配置。读取回传产物确认 text_offset=0、运行大小 0xf80000、flags=0xa 和 MMC、LED、PHY、串口节点。哈希见 [kernel-7f58c13.sha256](../manifests/kernel-7f58c13.sha256)。
- [首次完整流程 50714743738](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50714743738/job/156493304922) 在 ARM64 上复核了内核缓存、Radxa 原件、固件、Ubuntu Base 和 FAT 文件。LED 模拟测试通过，dpkg-deb 已生成 arm64 包。随后在获取 Ubuntu 快照的 InRelease 时 TLS 校验失败，退出码 100。该次任务未生成整盘镜像，首次运行的 LED 包未单独上传。后续追加临时 CA 路径和失败时保留 LED 包的步骤，结果以新运行日志为准。

## 首次完整镜像

[运行 50715331164](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50715331164) 对应提交 47c31fb，默认 TF 版。两个任务成功。原始 GPT 文件大小 1744847360 B，SHA256 为 `690684d0cafc1b85ea6a44fc3dea0a295b5bfa2f9b382ca615e0656be83164cc`。压缩后重新展开与原始文件逐字节比对通过。GitHub 上含镜像、摘要和独立包的 ZIP 为 86615969 B，约 82.6 MiB。文件系统中空白空间、软件选择及压缩算法都会影响下载大小。

- 块 64、16384、24576 的引导组件哈希均与原件一致。initramfs 为 10412829 B。GPT、FAT16、ext4 和内存地址检查通过。
- 233 个 dpkg 清单项，包含 systemd 259.9、glibc 2.43、OpenSSH 10.2p1、NetworkManager 1.54.3、btop 1.4.6-2 和 LED 4.0.0。核对 Realtek 固件和 76 个内核模块。ARM64 运行器执行了 btop --version 和 nmcli --version。
- 验证了 SSH 公钥一次导入、重试、拒绝错误格式、主机密钥稳定与清理。LED 事件分类、错误设备拒绝和模拟扩容重试均通过。测试未访问开发板。
- 该版构建日志中 fsck hook 无法在隔离环境定位根 UUID，启动内存盘缺少 fsck.ext4。根文件系统含 e2fsprogs，成品 ext4 离线一致性检查已通过。此后脚本显式设置 FSTYPE=ext4，要求新的 initramfs 一并包含 fsck、fsck.ext4、e2fsck 和 logsave。以更新后的运行记录确认。

后续启用按设备设置的密码或公钥。ARM64 上在独立网络命名空间的临时根目录内启动 sshd，使用随机测试凭据分别执行两种登录。公开镜像内验证 rock 仍无可用密码，两个 FAT 占位文件为空白。参看对应运行的 ssh-tests.txt 和 sshd-effective.txt。登录测试使用内部回环，不能验证板载网络。

[运行 50718152717](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50718152717) 对应 d954713。完整镜像构建和静态检查通过。ARM64 隔离回环的密码和公钥 SSH 均登录成功，启动用 fsck、fsck.ext4、e2fsck、logsave 均已核对。该次仍需自行设置凭据。后续版本增加了通用初始密码和强制改密，查看新运行中 ssh-tests.txt 的 factory SSH password change 验证项。

[运行 50719196250](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50719196250) 对应 dab245d。完整构建和静态验证通过。ARM64 回环 SSH 验证了初始密码、三次改密提示、用新密码重连和再次执行初始化时保留新密码。已回读安装清单和启用列表，rockpis-leds 4.0.0 随镜像安装并启用。下载的 XZ 为 87304284 B，SHA256 为 `fc19bb9a215badda91c4d544916108cc4913f92782593cf7bf4d0f81210d2b47`。这版尚无预设菜单。

[运行 50722115294](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50722115294) 对应 434ecde。完整构建和静态验证通过，Actions 仅有一个 87305484 B 的 XZ，实测文件头和 SHA256 均已核对。LED 4.1.0 的八种预设、旧版中文菜单、保存和取消、空闲与并发读写模拟通过。ext4 中的 LED 单元、可执行文件、默认 io 模式和自启链接已回读。这一版使用 `sudo rockpis-leds menu`。4.1.1 起测试通过 rock 账户执行 `sudo -n set-leds`，检查英文菜单和取消行为。

[运行 50724624596](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50724624596) 对应 0e37fbb。[v26.04-rc1](https://github.com/Ronnie-Young/rockpis-ubuntu/releases/tag/v26.04-rc1) 的 kernel、image、release 均已成功。下载的 XZ 为 87303844 B，SHA256 为 `17615a8a4cf75409d28ee5136a99673fc291523488d192737347e02b2c3791ea`。解压后 SHA256 为 `e288bed452a6beafbb470f63c84ba2bf3fb8a60557c23102a3aa83516a5ed1d5`。该版本提供 LED 英文菜单，外设菜单在后续版本引入。

## 外设验证范围

[新增测试](../tests/hardware.py)对两份实际 FAT 中的基础树分别合并 39 项预设和三组组合，核对 pinctrl 引用、GPIO bank、偏移、复用、地址、控制台和存储。逐对检查 741 种组合，测试配置冲突、取消和恢复默认。设备管理脚本测试只操作临时目录。另检查 USB 默认关闭、演示存储文件、HID 描述符、USB/IP 拒绝开启、ARM64 工具执行、普通用户 sudo 菜单和 ext4 内文件。结果见对应工作流的 image 日志。

实机另需依照[外设说明](PERIPHERALS.md)，逐个确认 GPIO、UART 回环、I²C 读数、SPI CS0、PWM 波形、I²S 采放和 ADC，检查 USB 设备枚举及 USB/IP 连接与断开。启用后复测冷启、串口、网络、灯和 TF 读写。未验证硬件电气、传感器精度或长时间运行。

## 完整镜像关卡

本记录不预填尚未执行的结果。完整构建只上传 XZ，摘要记录提交对应的下载校验值。查看 image 任务中的验证输出、软件清单和服务列表。构建目录保留 output/reports，装配失败时尽量上传诊断信息。LED 4.1 的检查还包括八种预设、CLI、配置持久化、实际 ext4 中的可执行文件与启用链接。完整流程要求 SHA、FAT/ext4、GPT 双份、引导区、内核标志、地址上界、模块、两份 DTB、initramfs、主机密钥清除、公钥初始化重试、服务、SSH、DHCP、精简软件清单、蓝牙固件、LED 模拟、压缩解压比对全部通过。增长测试用临时文件和模拟 sysfs，不写物理设备。完整构建是否成功以实际运行记录为准。静态检查和 ARM64 运行器都不等于实机启动。

## v26.04-rc2

[运行 50738383271](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50738383271) 对应 e06c882。交叉编译、镜像验证和[预发布](https://github.com/Ronnie-Young/rockpis-ubuntu/releases/tag/v26.04-rc2)通过。共 125 个模块。两种基础设备树分别通过 39 项单独配置和三组组合验证。XZ 为 99087740 B，SHA256 为 `7972112b881800ca3c60d9fb7aec26977dc31396c550f88cecccfe85387f8db7`。解压后整盘 SHA256 为 `f02a73ca7d1cdba6bd8e1b6857a21490cf6335f5963e34759f0d8c1c9f811a65`。

### rc2 实机反馈

一块早期 V1.3 已从 TF 启动，四核在线，可见内存 485.4 MiB，zram 约 243 MiB。有线链路 100 Mb/s，已获取 DHCP 地址，SSH 监听 TCP 22，双灯服务监控系统盘，`apt update` 成功。尚无串口 DRAM 容量、持续负载、冷启动循环、无线配对和实体灯效的完整记录。

- 14.8 GiB TF 的根分区仍为 1.5 GiB。唯一失败单元 rockpis-grow 在分区计数时触发 [lsblk 选项冲突](https://github.com/util-linux/util-linux/blob/v2.41.3/misc-utils/lsblk.c#L2467-L2477)，尚未执行 GPT 备份表移位。后续脚本采用 `lsblk -nr -o TYPE`，并在输出不完整或分区数异常时停止。
- 蓝牙两条错误均指向同一个缺失的 RTL8723DS 固件。后续构建校验固件和必需的配置文件。Wi-Fi 已枚举，但驱动报告硬件地址无效。重启后应复测[无线连接和 MAC](NETWORK.md)。
- rc2 的 btop 实际版本是 1.4.6，旧检查程序把编译器 15.2.0 误读为软件版本。后续公开镜像移除该程序，板端验收不再调用它。
- [板端验收](BOARD_CHECK.md)兼容 rc2。自动化测试使用模拟数据和临时镜像文件。每个后续版本均需重新验证首次启动、实际扩容和蓝牙配对。

## v26.04-rc3

[构建 50792868945](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50792868945) 对应 [8c0e69b](https://github.com/Ronnie-Young/rockpis-ubuntu/commit/8c0e69b8946b0c9a0604c4e1a67031ad196e0327)。[公开预发布](https://github.com/Ronnie-Young/rockpis-ubuntu/releases/tag/v26.04-rc3) 的 XZ 为 98852776 B，SHA256 为 `b90a6a411d9073b7001bf31c622a5aae453d80a1d80ac47727cf72a5ca673a67`。成品回读确认没有预装 btop，含 RTL8723DS 固件和配置。以下为一块早期 V1.3 的首启记录。

- 主备 GPT、原厂引导和五项 FAT 启动文件均通过核对。四核在线，可见内存 485.4 MiB，zram 243 MiB。以太网协商为 100 Mb/s 全双工，DHCP 正常，SSH 监听，双灯服务运行，systemd 失败单元为 0。
- 首次扩容服务执行成功，完成标记存在。内核与 `dumpe2fs` 均报告扩容后 3856763 个 4096 字节块。根分区 30854111 个 512 字节扇区，余 3584 字节，已用满所有完整块。`df -h /` 显示总量 15G、可用 14G。
- 提交 8c0e69b 的检查程序从整卡偏移读取 ext4，误报未扩容。原输出没有记录读到的实际块数，不能直接证明是否为旧缓存。修正后的检查程序从已验证的根分区读取，并保留原来的容量门槛。脚本与镜像独立，复测脚本无需重刷。
- 蓝牙固件及配置均加载，内核报告固件版本 `0xbab807c7`。UART4 申请 DMA 失败后仍完成了固件初始化，配对和持续传输待确认。Wi-Fi 固件已加载，驱动提示 eFuse MAC 无效，连接后地址稳定性待复测。
- 本次内核提示早期随机种子缺失，KASLR 未启用。后续需核对引导链的随机种子来源。冷启动循环、长时间稳定性及其余实物项目仍需验证。

## 真实 V1.3 验收单

以下清单用于每个新版本，rc2 和 rc3 的部分实测结果见上文。记录板号、TF 型号、电源规格、镜像和个性化文件 SHA256、串口日志、运行时长和结果。请勿使用旧卡进行写入实验。

- [ ] 1. TF 冷启动三次均进入系统，包含首次初始化。
- [ ] 2. 连续重启至少五次，观察每次 UART 和 DHCP。
- [ ] 3. 对照 DRAM 日志、/proc/iomem 和 free -h 确认 256 或 512 MiB，扣除保留区。
- [ ] 4. lscpu 与 /sys/devices/system/cpu/online 显示四核。
- [ ] 5. 在新卡用户目录创建临时小文件，sync 后校验内容，无 MMC I/O 错误。
- [ ] 6. ethtool 和插拔测试确认物理链路、速率及重连。
- [ ] 7. DHCP 取得地址、重启后 MAC 稳定、DNS 可用。
- [ ] 8. 原版首次以 rock / rock 登录时强制改密，重启后新密码可用。另测自选密码或公钥登录并 sudo，错误密钥和错误密码均拒绝，SSH 主机指纹跨重启不变。
- [ ] 9. 核实 SDIO ID、无线扫描与连接，若有蓝牙核对固件初始化并测试配对。
- [ ] 10. sudo apt update 无源或签名错误。
- [ ] 11. 检查内存、网络、负载和热区读数，重启后再次对照。
- [ ] 12. 写入且 sync 时蓝灯闪，stat 第 7 列增长。
- [ ] 13. 从新卡读取未缓存数据时绿灯闪，stat 第 3 列增长。
- [ ] 14. 计数静止后两灯均灭。
- [ ] 15. 并行读写可同时触发，test 中两灯均能点亮。
- [ ] 16. 执行 sudo set-leds 打开英文菜单，切换八种预设。验证 mode off 重启后仍关灯，mode io 恢复读写分离。检查服务重启、stop、enable、掉电后自启行为与配置一致。
- [ ] 17. 检查 df、lsblk、实际 TF 盘上的 sgdisk -v，备份 GPT 正确且二次启动不重复扩容。
- [ ] 18. journalctl -b -p warning 和 systemctl --failed 无持续异常。
- [ ] 19. top 观察空闲消耗与 LED 服务唤醒，无持续日志写入。
- [ ] 20. 至少 24 小时记录 MemAvailable、zram、关键进程 RSS、温度和重连稳定性。
- [ ] 21. 先审核 apt-get -s upgrade，实际升级前后只读比较三段引导哈希，冷启复测。

## GW2（源码复核记录，实机待测）

修订后的静态复核结果见 [GW2 报告第 6 节](GW2.md#6-实际执行的检查与未执行项)。修订后各项测试结果请查看对应提交的 [Actions 日志](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/workflows/build.yml) 和 `gateway-gw2-verification` 验证包。

### DeepSeek 原交付记录（修订前，2026-12-23）

- `python3 -B tests/test_board_check.py`：20 tests OK；`tests/test_driver_test.py`：22 tests OK；`tests/test_gateway.py`：OK；`tests/test_gw2_manifest.py`：9 tests OK；`tests/test_config_audit.py`：9 tests OK。
- `python3 -B scripts/audit-modules.py`：776 行模块审计、104 行软件包审计均闭合，必填项无空值。
- `bash -n`、`shellcheck -x`、`actionlint .github/workflows/build.yml`、`git diff --check`、`python3 -B -m py_compile` 全部通过（仅静态/语法）。
- 本机用 Linux 6.18.70 Kconfig 静态评估：`configs/expansion.config` 的 187 个正向项和 13 个负向项与最终语义配置一致；最终 `CONFIG_*` 1840 个、`=m` 411、`=y` 1332；GW1 的 y/m 没有降级；诊断覆盖层的结果含 ftrace/debugfs 且无 BTF/PSTORE。该评估不是 CI 的 GCC 13.3 `make olddefconfig`，不能替代内核编译。
- `config-audit.py compare` 把编译器/工具链元数据与语义符号分开；本机 Clang 环境与固定 GW1 GCC 基线的元数据差异预期保留，CI 必须在同一 GCC/binutils 基线上通过。

### 原始交付时尚未执行的项目

- 没有运行 `scripts/kernel.sh`、`scripts/kernel-diag.sh`、`build.sh all`、GitHub Actions，或生成 `Image`、DTB、`.ko`、`.img.xz`；没有新的提交/构建链接/成品 SHA256。
- 没有运行目标板的 `rockpis-driver-test --network`、`--storage`、`--all`；没有实测 WireGuard、exFAT loop、VLAN/bridge/CAKE、vcan/CAN、USB 网卡/串口/摄像头、GNSS/PPS/RTC、I²C/SPI/PWM 扩展或 OLED。
- 没有运行依赖装配品的 `tests/hardware.py`、`tests/personalize.py`、`tests/grow.sh`、`tests/led-modes.sh`、`tests/gateway-https.sh`；这些在成功构建后的 `scripts/verify.sh` 或对应板端流程中执行。
- 没有重新做 rc3 已记录的实机验收：四核、约 485 MiB、zram、TF 扩容、LED 读写/空闲灭灯、SSH 改密、DHCP/DNS、无线连接、冷启 3 次、重启 5 次、24 小时稳定性。

### 构建后必须补做

1. 核对本次完整 TF 构建的 kernel、image 和镜像验证结果，记录提交 SHA、构建链接、XZ 大小、SHA256 和 `xz -t` 结果。发布时核对同一构建的附件摘要。
2. 备用 TF 烧录完整镜像，完成首次改密、DHCP/SSH、四核/内存/温度、扩容/自启、LED 蓝写绿读和空闲灭灯，再执行 `sudo rockpis-check`、`sudo rockpis-gateway-check --expect stopped`、`sudo rockpis-gateway-test`。
3. 按外设实际存在情况运行 `sudo rockpis-driver-test --network`、`--storage`，并逐个验证 USB 网卡、UVC、USB 串口、USB WiFi/蓝牙、CAN、I²C/GPIO/PWM 扩展、OLED、GNSS/PPS/RTC；无硬件项目保持 SKIP/MANUAL。
4. 在隔离客户端验证网关 DNS、TCP/UDP、停用保护、重复启动、网线重连、备用 DNS 和还原配置；最后完成冷启 3 次、重启 5 次、24 小时内存/温度/日志记录。
