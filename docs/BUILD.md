# 构建与复现

镜像使用 [GW2 驱动配置](GW2.md) 和本仓库的 [CPU 型号补丁](../patches/rk3308-cpuinfo-model.patch)。x86_64 任务交叉编译 Linux。ARM64 任务组装通用系统、校验 ext4 和 XZ，在隔离副本中执行首启写入测试和[手动安装与局域网测试](GATEWAY.md)。副本用的安装包只下载到运行器临时目录，不进入镜像或构建缓存。单独运行 `./build.sh assemble` 只构建和校验镜像。完整云端测试和命令见 `build.yml`。

推荐在公开仓库的 [手动工作流](../.github/workflows/build.yml) 上构建。内核和镜像任务只申请 contents 读取权限，checkout 不保留凭据。两个构建任务使用 GitHub 托管的 Ubuntu 24.04 标准运行器，编译和组装各在独立主机完成。触发方法见 [GitHub 手动运行说明](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)。

### 手动构建

保留默认选项，点击 **Run workflow** 即可构建完整 TF 镜像，不发布。推送、PR 和定时任务均不会触发。

| `target` | 产物 |
|---|---|
| `image`（默认） | 可烧录的 Ubuntu 镜像和验证包 |
| `kernel` | 标准内核、模块、DTB、配置和编译信息 |
| `image+diagnostic` | 完整镜像和验证包，另附诊断内核 |
| `kernel+diagnostic` | 标准内核包和独立诊断内核包 |

- `reuse_kernel` 默认开启。匹配输入时复用内核。取消勾选后，本次标准内核使用运行 ID 和重试序号隔离缓存，诊断内核跳过缓存。x86_64 仍用 [Actions 缓存](https://github.com/actions/cache/blob/main/restore/README.md) 把本次 kernel.tar 交给 ARM64，装配前核对整包 SHA256、输入哈希和文件清单。
- `swap_mib` 仅对完整镜像生效。单位 MiB，可选 64、128、256、512、1024，默认 256。首次启动时分区，开机后的交换策略由 [set-memory](MEMORY.md) 管理。仅改此值可以复用内核。
- `sdnand` 和 `led_mode` 仅对镜像生效。默认从 TF 启动，不启用四线 SD NAND，使用 [io 灯效](LED_CONTROL.md)。启用实验性 SD NAND 只改变存储枚举，启动盘仍是 TF。
- `release_tag` 留空只构建。填写标签只允许 main 上的镜像目标，规则见下文。
- `kernel-diag` 单独生成 `linux-arm64-gw2-diag`，包含 ftrace 和 debugfs。诊断包不进入普通镜像，也不作为发布任务的依赖。
- 通过 CLI 或 API 调用时，用 `target` 代替旧的 `kernel_only` 和 `diagnostic_kernel` 两个开关。内核版本、补丁和压缩方式仍按仓库固定输入执行。

Ubuntu Base 安装 ca-certificates 之前，使用运行器临时复制到 /run 的证书集合，通过 [APT 的 CAInfo](https://manpages.ubuntu.com/manpages/resolute/man1/apt-transport-https.1.html) 显式指定，保留 TLS 主机、证书和归档签名校验。装好后清除临时文件并用目标软件包刷新信任库。脚本下载并校验 stock 及 Ubuntu Base，使用私有挂载命名空间、独立的 /dev 和临时 /run。文件系统直接在普通文件内用 mkfs.ext4 -d 和 mtools 生成，无需向磁盘设备写镜像。两个任务均成功后下载成品。失败时先看第一个失败步骤，装配阶段失败还会尽量保留 reports 供排查。

## 镜像大小

[打包脚本](../scripts/pack-root.sh) 按文件、日志和元数据的实际占用计算 ext4 大小。扣除超级块记录的保留块和 [Linux ext4 内部保留空间](https://github.com/torvalds/linux/blob/v6.18/fs/ext4/super.c#L4243-L4270) 后，给首次启动留出 8 MiB 可写空间，再向上对齐到整 MiB。这样扩容前就能保存设备身份、扩容记录和 SSH 主机密钥。原始镜像只含 16 MiB 引导区、实测 ext4 和盘尾 33 个 GPT 扇区。临时工作空间和空白 swap 都不随镜像发布。

`output/reports/layout.json` 记录根分区大小、分配量和扩容前的预计可写字节数 `rootfs.first_boot_available_bytes`。验证时从完整镜像回读超级块，可写空间不足 8 MiB 会中止构建。摘要中的最低卡容量 `minimum_card_mib` 只保证能放下镜像和 swap，软件、数据库和临时文件还需另留空间。

Actions 还会[挂载未扩容的 ext4 副本](../tests/packed-root.sh)，实测可用空间，写入并回读扩容记录，执行出厂初始化，再通过隔离回环接口检查 22 端口的 OpenSSH 响应。结果见 `minimal-verification/packed-root.txt`。临时密钥只存在于内存副本中。板上引导、TF 扩容和有线连接仍需实测。

## 外设与工具

板端检查脚本和网关工具的回归测试在交叉编译前、整盘验证时各运行一次。ext4 测试模拟真实分区读取，区分文件系统的 UUID 和 GPT 的 GUID 字节序，覆盖在线扩容后的块数、越界、短读和设备号不符。

三份 RK3308 补丁随 `kernel.tar` 放在 `kernel/patches/`。交叉编译后、ARM64 解包后以及生成验证包时分别按 `manifests/patches.sha256` 核对。ARM64 打包机无需访问编译机的下载缓存。

内核配置按 rc3 → GW1 → GW2 留档：`configs/kernel.conf` 生成 `config.rc3`；固定 `configs/gw1.config` 保存 GW1 验证包原文，同时以只把 `LOCALVERSION` 改为 `-gw1` 的 `configs/gateway.config` 重建 `config.gw1.rebuilt` 并做语义比较；最后从 GW1 重建结果合并 `configs/gateway.config`（`-gw2`）与 `configs/expansion.config`。`config.diff` 是 GW1→GW2，`config.rc3-to-gw2.diff` 是 rc3→GW2；编译器/工具链差异单列在 `config.metadata.diff`、`gw1-config-compare.txt`。所有片段（包括负向行）、`configs/required`、`gateway.required`、`expansion.required` 都逐行检查，旧 legacy 后端和诊断选项禁止进入普通镜像。

内核任务检查 [必需配置](../configs/required)、[GW2 增量](../configs/expansion.required)和 [249 个模块](../configs/expansion.modules)，用 `DTC_FLAGS=-@` 保留设备树符号，将同一校验过的 Linux 源码中的 tools/usb/usbip 交给 ARM64 任务。[装配脚本](../scripts/hardware.sh) 用运行器的 autotools、libtool 和 libudev-dev 编译 usbip 和 usbipd，目标系统保留运行库。GPIO、I²C、SPI、IIO、ALSA、传感器和设备树工具由 Ubuntu 安装。软件包清单和编译工具版本在当次工作流日志中。

[生成脚本](../scripts/overlays.py) 从同一份[配置表](../hardware/profiles.py)生成 DTBO。板端用 fdtoverlay 合并成完整 DTB，以兼容旧 U-Boot，默认不合并。每次装配由 [verify.sh](../scripts/verify.sh) 从 ext4 回读启动文件和系统工具，执行[外设测试](../tests/hardware.py)。修改内核选项、BSP 或引脚配置后要完整重跑。仅运行 kernel 任务不能覆盖打包和外设测试。

`scripts/verify-drivers.sh` 在镜像验证阶段回读 ext4：检查最终配置、249 个新增模块的 modinfo/vermagic/depmod 依赖/ARM64 ELF、驱动 alias、固件映射、新增包架构与大小、工具可执行位，以及没有 WireGuard 私钥/配置/启用单元、没有 ModemManager 或默认 qdisc。板端只读入口 `sudo rockpis-check` 在 GW2 上还会读取 `/usr/lib/rockpis/expansion.required|modules`；主动测试 `sudo rockpis-driver-test --network|--storage` 不在构建中运行，必须由用户在目标板显式选择。详见 [GW2 报告](GW2.md)。

## 产物和发布

[Actions 构件](https://docs.github.com/zh/actions/how-tos/manage-workflow-runs/download-workflow-artifacts)用于逐次构建和诊断，需要登录 GitHub 并在保留期内下载。[Releases](https://docs.github.com/zh/repositories/releasing-projects-on-github/about-releases) 面向按版本分发，需要对应 Git 标签。完整构建使用 [upload-artifact 的单文件上传](https://github.com/actions/upload-artifact#upload-an-individual-file-unzipped) 提供可烧录的 `.img.xz`。上传后比对 Actions 返回的摘要和本次构建的 SHA256，在 Summary 显示下载链接和校验值。镜像和验证包 `minimal-verification` 保留 14 天。选择 `kernel` 时只提供内核包，保留 7 天。

### 手动发布候选镜像

在 main 手动运行完整构建。`release_tag` 留空只构建。填写未使用的候选标签（格式为 `v26.04-rcN`，N 为正整数）时，验证通过后将镜像发布到 [Releases](https://github.com/Ronnie-Young/rockpis-ubuntu/releases)。SHA256 见版本说明。

只有 release 任务申请 actions 读权限和 contents 写权限。它从本次运行取回镜像，核对提交、构建号、文件名、SHA256 和 XZ 完整性，再用 [GitHub CLI](https://cli.github.com/manual/gh_release_create) 发布到已验证的提交，确认只有一个镜像附件且[摘要](https://docs.github.com/en/rest/releases/assets)一致。发现同名标签会停止，不覆盖旧版本。若发布中断，先核对草稿、标签和附件状态再操作。GitHub 自带的 Source code 链接用于查看源码。

## 隔离 Linux

需要约 15 GiB 以上可用空间，建议 4 核和 6 GiB 内存。使用一次性的 Ubuntu 24.04 虚拟机，允许创建私有挂载和网络命名空间以及 chroot。SSH 登录测试只使用根文件系统的临时副本和隔离网络中的回环接口。x86_64 主机还需要 qemu-user-static 的 aarch64 binfmt 处理器带 F 标记。使用 root 只限这台隔离机，避免在存有业务数据的主机上直接运行。工作目录不要包含设备节点、符号链接或其它挂载点。

```bash
sudo ./build.sh prepare
sudo ./build.sh fetch
sudo ./build.sh analyze-stock
sudo ./build.sh kernel
sudo ./build.sh leds
sudo ./build.sh rootfs
sudo ./build.sh image
sudo ./build.sh verify
```

`sudo ./build.sh all` 串行执行准备、内核、原厂分析和引导提取、LED、用户空间、打包及验证。如需预设蓝灯心跳和绿灯常亮，执行 `sudo env LED_MODE=classic ./build.sh all`，分步构建时 rootfs 和 verify 应使用相同的 LED_MODE。调整磁盘交换分区时，给 rootfs 和 verify 传入相同的 `SWAP_MIB`，例如 `sudo env SWAP_MIB=128 ./build.sh all`。需要实验性 SD NAND 识别时对 image 和 verify 同时传入 `sudo env SDNAND=1`。bootloader 与 analyze-stock 共用同一个有校验的提取操作。Linux x86_64 使用 aarch64-linux-gnu-gcc，AArch64 可原生编译。Dockerfile 提供依赖环境，装配需要 mount 和 unshare 权限，普通受限容器不能运行全部步骤。macOS 可以直接用 GitHub 或在独立 ARM64 Linux 虚拟机中按上述步骤运行。无需本地编译。

`cache/` 缓存上游文件并校验 SHA256，`.part` 支持续传。相同输入可复用内核构建树。失败的根目录在下次 rootfs 开始时重新创建。工作流只缓存公共下载和固定输入的 kernel.tar，不缓存已个性化系统。缓存命中时编译日志应查最初生成缓存的运行，编译器信息仍在 kernel.tar 内。若需全量复查，可删除仓库 Actions 设置中本工程的对应缓存后手动重建。

## 公开镜像的软件范围

根文件系统从 Ubuntu Base 起步，按[系统与板级依赖清单](../rootfs/packages)安装，关闭推荐包。保留网络、SSH、系统维护、存储和外设支持，不加入个人偏好的监控程序或安装入口。装配后直接从 ext4 回读 dpkg 状态与程序目录，检查公开镜像的精简要求。板载蓝牙专用的两个文件和许可证由[独立清单](../manifests/rtl8723ds.sha256)锁定，不额外安装固件管理服务。

## 边界和输出

- `output/kernel/` 包含 Image、DTB、Kconfig、System.map、内核模块、编译器信息和源输入摘要。Ubuntu 更新不会自动替换它。更新内核时同时核对 patches、required 和地址检查，重新构建整组组件。
- `output/rockpis-leds_4.1.1_arm64.deb` 由装配过程安装到镜像内。`output/*.img` 是未压缩中间文件。单独安装包留在构建目录，GW2 的 XZ 校验文件另存一份到验证包。请勿把未通过验证的中间文件当成发布版。
- `output/reports/` 记录 GPT、引导区域、文件、编译工具、用户空间包版本、固件、服务与测试证据。`output/logs/` 保存各阶段输出，Actions 页面保留任务控制台。
- 镜像采用固定 GPT 和文件系统标识，便于配置和核验。避免在同一台机器上连接两张该镜像的副本。每台机器的 SSH 身份和 machine-id 在启动时生成。
- Canonical 快照固定到 20261218T000000Z，目标系统随后切回官方在线仓库。更新快照时应刷新 `rootfs/configure`、重跑验证并比对 packages.tsv。运行器版本、宿主工具包、分区内时间戳与随机元数据会变化。复现目标是相同输入与流程，不承诺字节完全一致。
