# 软件、硬件和固件来源

## 网络内核和隔离测试依赖

Linux [v6.18.70 Netfilter](https://github.com/gregkh/linux/tree/v6.18.70/net/netfilter) 对应本仓库的 [配置增量](../configs/gateway.config)。保留原有版本、补丁及 DTS，另加[板型限定的 CPU 名称补丁](../patches/rk3308-cpuinfo-model.patch)。rc8 的镜像中不包含下述代理软件和数据。仅隔离测试使用 v2rayA [发行包](https://github.com/v2rayA/v2rayA/releases/tag/v2.5.18) 与同版本的 v2raya_core 和规则数据由 [双重摘要](v2raya.sha256) 固定。分析代码为 [479c0850](https://github.com/v2rayA/v2rayA/tree/479c0850f71323d8267d2a9ee89b671a535d98bb)，核对 [包清单](https://github.com/v2rayA/v2rayA/blob/v2.5.18/install/nfpm/v2raya.yaml)、[后端探测](https://github.com/v2rayA/v2rayA/blob/v2.5.18/service/kernel/iptables/utils.go)、[规则清理](https://github.com/v2rayA/v2rayA/blob/v2.5.18/service/kernel/v2ray/transparent.go) 和 [SQLite 状态](https://github.com/v2rayA/v2rayA/blob/v2.5.18/service/db/sqlite.go)。镜像中的 nftables、iptables 和 iputils-arping 均来自 Ubuntu 快照。

## GW2 驱动增量

GW2 沿用同一 Linux 6.18.70、同一套 Armbian 板级补丁和 [v13.dtsi](../dts/v13.dtsi)。[expansion.config](../configs/expansion.config) 的符号依据固定版本的 [Kconfig/Makefile/驱动源码](https://github.com/gregkh/linux/tree/v6.18.70) 逐项核对；[gw1.config](../configs/gw1.config) 是验证包原文，[gw1-config.sha256](gw1-config.sha256) 固定其摘要；[module-review.csv](../docs/module-review.csv) 与 [package-review.csv](../docs/package-review.csv) 给出原厂 776/104 行的现代映射和未纳入理由。`configs/firmware.map` 记录驱动、固件、Ubuntu 包和必要性边界；`docs/CONFIG_AUDIT.md` 记录符号、隐藏依赖、别名、默认状态及可选玩法 01/02/03/04/07/09。

GW2 新增的官方包版本（Ubuntu 26.04 resolute ARM64 快照；构建时由 `rootfs/configure` 和 `apt-policy.txt` 记录实际版本）：`exfatprogs` 1.3.2-1、`wireguard-tools` 1.0.20250521-1ubuntu1、`linux-firmware-mediatek` 20260319.git217ca6e4-0ubuntu1、`firmware-ath9k-htc` 1.4.0-108-gd856466+dfsg1-1.4。固件来自这些 Ubuntu 分拆包；`linux-firmware-realtek` 为 GW1 已有。没有加入 Broadcom/Intel USB 蓝牙固件包。

## 制作镜像的输入

| 组件 | 引用与锁定方式 |
|---|---|
| 早期引导 | [Radxa Focal 20210924](https://github.com/radxa/rock-pi-s-images-released/releases/tag/rock-pi-s-v20210924) 的非 v20 ARM64 镜像。通过资产 ID 下载原件、MD5 和 bmap。[stock.py](../scripts/stock.py) 固定 URL、压缩和原始哈希、组件长度与间隙。[stock.json](stock.json) 和 [stock-boot.sha256](stock-boot.sha256) 是原件实测基准。只重用三段启动区。 |
| DDR、miniloader、BL31 | [radxa/rkbin 00ea6c4a](https://github.com/radxa/rkbin/tree/00ea6c4a8ec03d28865fc525138bb6be1f2e8240/bin/rk33) 的 RK3308 UART0 M0 589 MHz v1.26、20190717 SD miniloader、v2.10 ELF。参考文件的 SHA256 固定在 stock.py 的 REFS。USB loader 只参加对照。 |
| U-Boot | [radxa/u-boot c93a0fc7](https://github.com/radxa/u-boot/blob/c93a0fc70993c12e605b1312577252ca9cdec6c8/configs/rock-pi-s-rk3308_defconfig) 对应原件内的版本串。原厂 1 MiB 封装作为输入。 |
| Linux | [kernel.org 6.18.70 tar.xz](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.70.tar.xz)，SHA256 为 `92226180b2aebb92a50e71842f84d94d032ac5bbca38adbb9fd975ddeba4c31c`。应用 [Armbian 4af7272e 的三个补丁](https://github.com/armbian/build/tree/4af7272ebe86f27c3fb198e25fd9a3dd4285bf5d/patch/kernel/archive/rockchip64-6.18)，顺序和摘要见 [patches.sha256](patches.sha256)。板级增量在 [v13.dtsi](../dts/v13.dtsi)。输出内含 COPYING、LICENSES、inputs.sha256 和 files.sha256。 |
| Ubuntu | [Ubuntu Base 26.04.1 ARM64](https://cdimage.ubuntu.com/ubuntu-base/releases/26.04/release/)，[官方 SHA256](https://cdimage.ubuntu.com/ubuntu-base/releases/26.04/release/SHA256SUMS) 为 `5a1906794ced63a71a8119c3f211ef5f0bbe0a243001b4bbd41fdf80c5b219fd`。由 [rootfs.sh](../scripts/rootfs.sh) 固定，解包前校验。 |
| ARM64 软件包 | [Canonical 快照](https://snapshot.ubuntu.com/ubuntu/20261218T000000Z/dists/resolute/InRelease) 的 resolute、updates、security，main 和 universe。APT 校验官方签名和包哈希，依赖见 [rootfs/packages](../rootfs/packages)。装机后的在线仓库采用 [Canonical 的 ARM64 主归档](https://discourse.ubuntu.com/t/ubuntu-on-arm-summer-26-update/84872)。 |
| Wi-Fi 固件 | [Ubuntu linux-firmware-realtek](https://packages.ubuntu.com/resolute/linux-firmware-realtek) 提供 rtw88/rtw8723d_fw.bin.zst。安装版本与摘要见 apt-policy.txt、packages.tsv、firmware.sha256。 |
| 蓝牙固件 | [linux-firmware 8731ca92](https://github.com/kernelorg-mirror/linux_kernel_git_firmware_linux-firmware/commit/8731ca921dd587957ab9bf262b74a45e30c119ba) 的 rtl_bt/rtl8723ds_fw.bin、rtl8723ds_config.bin 及 LICENSES/LICENCE.rtlwifi-firmware.txt，备用镜像为同一提交的 [balena-os/linux-firmware](https://github.com/balena-os/linux-firmware/tree/8731ca921dd587957ab9bf262b74a45e30c119ba)。按[三个 SHA256](rtl8723ds.sha256)校验并原样复制。许可文本位于 /usr/share/doc/rockpis-rtl8723ds/。 |
| 工具与 LED | [工作流](../.github/workflows/build.yml) 的 Actions 用完整提交固定，运行器为 Ubuntu 24.04 和 24.04 ARM64。编译器见 compiler，装配依赖见 builder.tsv。[LED v4.1.1](../packages/rockpis-leds/) 由本仓库源码生成。 |

## 外设

排针依据 [Radxa 双排编号](https://docs.radxa.com/en/rockpi/rockpis/hardware/pin-gpio) 和 V1.3 原理图。I²S0 寄存器、IRQ、DMA 参照 [58431d38 的 rk3308.dtsi](https://github.com/radxa/kernel/blob/58431d38f8f36c01b8e44da9d0d27cbfe0502cfd/arch/arm64/boot/dts/rockchip/rk3308.dtsi)。控制器绑定、时钟、复位和 pinctrl 以 Linux 6.18.70 源码为准。外设选择表、合并校验及 USB 配置见 [hardware](../hardware/)。USB/IP 工具来自同一 Linux 归档的 tools/usb/usbip。设备树、gpiod、i2c-tools、spi-tools、ALSA、IIO、传感器及 Python 接口来自上述 Ubuntu 快照。

## 对照依据

- Radxa 旧 Wiki 的[入门](https://wiki.radxa.com/RockpiS/getting_started)、[下载](https://wiki.radxa.com/RockpiS/downloads)、[Ubuntu](https://wiki.radxa.com/RockpiS/Ubuntu)、[BSP](https://wiki.radxa.com/RockpiS/dev/Debian)、[分区](https://wiki.radxa.com/RockpiS/partitions)、[硬件版本](https://wiki.radxa.com/RockpiS/hardware/revisions)和[串口说明](https://wiki.radxa.com/RockpiS/dev/serial-console)。另查[新文档](https://docs.radxa.com/en/rockpi/rockpis)和 [V1.3 原理图](https://dl.radxa.com/rockpis/docs/hw/ROCK-PI-S_v13_sch_200910.pdf)，PDF SHA256 为 `65ea7e18b071b9201508444bba859287699cc91f00a183d8e50dbf94d2967c3f`。
- [Debian Buster 0412 镜像](https://github.com/radxa/rock-pi-s-images-released/releases/tag/rock-pi-s-v20210924)与 Focal 来自同一 Release。资产 ID 与 SHA256 见 [compare-buster.py](../scripts/compare-buster.py)，对照结果见 [buster.json](buster.json)。此文件仅用于取证。
- [rockchip-bsp 06714bf4](https://github.com/radxa/rockchip-bsp/tree/06714bf4a687c6171db9f1da848fcca31ff0c198)、[历史构建脚本 e638ee66](https://github.com/radxa/build/tree/e638ee66b14fa8d4e7469acaa22a3f475dff02ab)与[原厂内核 58431d38](https://github.com/radxa/kernel/tree/58431d38f8f36c01b8e44da9d0d27cbfe0502cfd)。BSP 的内核 gitlink 与发行内核不同，见[分析](../docs/BOOT_ANALYSIS.md)。
- [Armbian 板页](https://www.armbian.com/rockpi-s/)、[构建框架](https://github.com/armbian/build)、[构建说明](https://docs.armbian.com/build-framework/getting-started/)、[Armbian rkbin 4c487a66](https://github.com/armbian/rkbin/tree/4c487a6693403c13d852281edd6a4b883185bebc/rk33)。[差异报告](../docs/COMPATIBILITY.md)中有精确镜像下载链接和社区资料。可选复核命令为 `python3 scripts/compare-armbian.py --image /path/to/Armbian_26.11.3_Rockpi-s_resolute_current_6.18.65_minimal.img.xz`。此步骤不参与装配，不向卡写入任何内容。

发布二进制时请同时保留本仓库对应提交、上游精确源码、补丁和构建配置，并核查第三方固件和软件的再分发条款。公开源代码与发布镜像分别处理。
