# 兼容性与故障排序

## 三套系统

板主确认旧 Wiki 的 Debian Buster 与标为 Ubuntu Bionic 的两项均可在实机运行。原厂列来自实际链接的 Radxa 20210924 Focal 原件。板主保留的未压缩 Focal 文件的 SHA256 也与下载原件完全一致。已[对照两份原始镜像](BOOT_ANALYSIS.md)，引导三段、内核和 DTB 相同。Armbian 列针对[官网](https://armbian.com/boards/rockpi-s)当次列出的 Ubuntu Minimal 26.11.3，板主保留的同名文件与官网 SHA256 一致，尚无法从文件本身断定当时烧录失败的就是这一份。定制列描述当前工程。rc2 实机结果与后续修复见[验证记录](TEST_REPORT.md)。

| 组件 | 官方 Ubuntu 20.04 | Armbian 26.11.3 对照 | 本工程 |
|---|---|---|---|
| DDR | 589 MHz UART0 M0 v1.26 | 589 MHz UART0 M0 v2.07 | 取原厂 idbloader 内 v1.26 |
| Miniloader/SPL | 20190717 SD 支持版 | U-Boot SPL 2026.07 | 原厂 miniloader |
| U-Boot | 2017.09 gc93a0fc709，LOADER | 2026.07，Binman、FIT | 旧封装，明确 boot.scr 路径 |
| BL31 | rkbin v2.10，独立 BL3X | rkbin v2.26，FIT 的 atf-1 和 atf-2 | 原厂 trust.img |
| Kernel | 4.4.143-65-rockchip-g58431d38f8f3 | 官网及资产名 6.18.65 | 已编译 6.18.70-rockpis-v13 |
| DTB | 4.4 vendor，含 UART0 overlay | 配置为 rk3308-rock-pi-s，含 Armbian 补丁 | 6.18.70 主线同板，适配 PHY、SD、TSADC |
| Rootfs | Focal ARM64，ext4 | Resolute Minimal，单分区 ext 家族 | Ubuntu Base 26.04.1，ext4 |
| Ethernet | 厂商 MAC、RMII、A7 复位 | 源码包含 10 Mbps 修复 | 主线 DWMAC、RTL8201F，50/50 ms，DHCP |
| Wi-Fi | 厂商 rtl8723ds，装有 BT 固件 | 板级配置含稳定 MAC 规则，实际模块未提取 | rtw88_8723ds 模块和 Ubuntu Realtek 固件，rc2 实机已枚举，需复测连接后 MAC |
| 蓝牙 | 厂商加载服务 | 未核对固件文件 | UART4 H5，rc2 缺少 DS 固件，后续构建补齐 DS 固件与配置 |
| LED | 蓝心跳、绿常亮，用户另装分灯脚本 | 板级 DTS 参考主线，用户服务未核实 | 早期保留诊断，预装 C 服务，默认蓝写绿读，支持八种预设 |
| 分区 | GPT，FAT16 + ext4，16/128 MiB | MBR，首个 0x83 分区从 16 MiB 开始 | GPT，16 MiB 起为 ext4，卡尾为 swap。rc8 采用 FAT16 + ext4 |
| 控制台 | 早期与内核可能换口 | 配置 ttyS0，U-Boot UART0 | 保留旧早期固件，Linux ttyS0 |
| 加载地址 | 内置 kernel 0x680000，FDT 0x1f00000 | 二进制默认 kernel 0x2080000、FDT 0x1e00000、initrd 0x6000000，环境可改写 | 显式 0x800000、0x5000000、0x6000000 |

## Armbian 实测证据

读取[官方 SHA](https://dl.armbian.com/rockpi-s/Resolute_current_minimal.sha)，从[公开镜像站](https://mirrors.dotsrc.org/armbian-dl/rockpi-s/archive/Armbian_26.11.3_Rockpi-s_resolute_current_6.18.65_minimal.img.xz)流式校验完整压缩文件 `Armbian_26.11.3_Rockpi-s_resolute_current_6.18.65_minimal.img.xz`，SHA256 为 `057c4d1ee77088192401c270ea7f5f576ef0afd1702a56a9a0fa23d167a833f4`。只保留解压后前 17 MiB 做头部比对，未将其根分区内核、运行配置当作实测值。可用 [compare-armbian.py](../scripts/compare-armbian.py) 复核。

- 0x8800 起连续 16940 B 与 [Armbian rkbin 4c487a66](https://github.com/armbian/rkbin/tree/4c487a6693403c13d852281edd6a4b883185bebc/rk33) 的 UART0 M0 v2.07 完全一致。0xbdcb 和 0xbdfe 处明确提示该程序不支持 RK3308A、A 需要 1.xx。0xbff5 处为 DDR V2.07，0x1fed0 处为 SPL 2026.07。字符串是固件能力线索，不能证明它在这块板上已走到拒绝分支。
- 引导 FIT 从 8 MiB 开始。逐件复算 U-Boot、两个 TF-A 段、内部设备树的 SHA256，与 FIT hash 节点一致。U-Boot load 0x800000；BL31 从 0x8be200 和 0x8ca400 分别加载到 0x40000 和 0xfff82000，与 v2.26 ELF 的两个 PT_LOAD 相符。12 至 16 MiB 全零。内部 DT 描述 U-Boot，不可代替 Linux DTB。
- [指定历史提交](https://github.com/armbian/build/blob/34f492406aed63269c88a5e0063cbac6a029e6a3/config/boards/rockpi-s.conf)与[本次固定配置](https://github.com/armbian/build/blob/4af7272ebe86f27c3fb198e25fd9a3dd4285bf5d/config/boards/rockpi-s.conf)中该板文件相同。明确选择 v2026.07、binman、DDR v2.07、BL31 v2.26、ttyS0、FORCE_UBOOT_UPDATE=yes。板级设置优先于 family 内 rk3308 默认的 only-blobs。后者不是此镜像的真实引导链。[family 写入逻辑](https://github.com/armbian/build/blob/4af7272ebe86f27c3fb198e25fd9a3dd4285bf5d/config/sources/families/include/rockchip64_common.inc)把 u-boot-rockchip.bin 放在 32 KiB。未据此反推故障卡已经自动更新引导。
- 板配置有 16 MiB CMA 和把 FDT、initrd 改到 128、160 MiB 的脚本。文件中的注释讨论过较大内核覆盖 DTB 的历史问题，但该发行镜像内置默认值又有差异。未经串口 printenv 和启动分区实读，不能用注释断定实际覆盖。
- 官方默认构建即便选中 rockpi-s、current、resolute 和 Minimal，仍会走上述板级固件。工程只借用核实的补丁，不运行 Armbian 框架，也不依赖其 CLI 参数或升级钩子。没有声称其它历史版本兼容全部示例参数。

## 故障优先级

1. **先核实失败卡版本和 DDR 适用范围。** 早期芯片、官方旧卡可启、v2.07 内的 A 排除和 [Radxa 版本说明](https://wiki.radxa.com/RockpiS/hardware/revisions)共同支持优先检查此处。如果 UART 显示新固件完整通过 DDR、识别 RAM 并进入 SPL，这个假设应降级。
2. **引导组合和取 DTB 路径。** [社区案例](https://forum.radxa.com/t/pi-s-v1-3-cannot-boot-from-latest-b40-image/29926)有人换 U-Boot 后无输出，有人修正板名与 rockchip 子目录后运行 5.15.25，另有启用 UART2 后运行 6.12.67 的记录。[2022 发布](https://github.com/radxa-build/rock-pi-s/releases/tag/main-a6f9d17d)与板主下载的 22.05/5.15.35 都只是对照。用 UART 看脚本选卡、加载长度、FDT 错误后再决定是否需要重编 U-Boot。
3. **卡、电源、引导介质选择。** 相同电源和网线的旧卡对照排除了部分外部故障，没排除另一张 TF、上电边沿和触点差异。Etcher 校验只能说明写入与已选文件一致。原始文件校验及另一张合格备用卡的对照仍有必要。
4. **Linux 和网络。** 从 Starting kernel 之后依次检查 PSCI、TF 控制器、root=、systemd、PHY、DHCP 与 SSH。路由器未分配地址不能区分这些阶段。没有 UART 时绿色微亮或蓝灯静默都不能单独定位故障。

## 软件基线和维护边界

[Ubuntu ARM64 架构说明](https://ubuntu.com/project/docs/how-ubuntu-is-made/concepts/supported-architectures/)覆盖 ARMv8 AArch64，目标 Cortex-A35 使用 4 KiB 页，未启用面向新一代 CPU 的本机优化。读取原始 Resolute ARM64 libc6 2.43-2ubuntu2 的 ELF GNU ABI tag 为 Linux 3.7.0。它不能证明整套新系统可以运行在 4.4。[systemd 259 要求](https://github.com/systemd/systemd/blob/v259/README)把 5.4 作为最低基线。选择 [6.18 长期维护系列](https://www.kernel.org/releases.html)，核对 cgroup v2 所需控制器、BPF、seccomp、devtmpfs、udev、tmpfs、PSI、网络和 AppArmor 内核支持。主机 ARM64 chroot 仅能证明该运行器上执行情况，仍需在 Cortex-A35 上确认。

优先方案 A。旧 U-Boot、miniloader 和 TF-A 无自动安全更新，启动脚本和内核可被持有卡的人替换，启动顺序还包含 USB 和网络回退。仅在可信物理环境和受控网络使用，首测断开其它 USB 存储。定期检查 [U-Boot 安全公告](https://docs.u-boot.org/en/latest/develop/security.html)和 [TF-A 公告](https://trustedfirmware-a.readthedocs.io/en/latest/security_advisories/index.html)，本次没有对旧二进制做漏洞审计。旧 U-Boot 若无法正确移交，则在相同 DDR 下另行验证匹配的 SPL/BL31/U-Boot 组合。如果失败点已进内核，可先换同布局的 6.12.y、对应 DTB 和模块作单变量对照。不要把新旧 trust、SPL 与 miniloader 混用。
