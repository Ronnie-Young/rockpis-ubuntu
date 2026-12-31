# 原厂 2021-09-24 启动链取证

## 证据范围

从 [Radxa Release](https://github.com/radxa/rock-pi-s-images-released/releases/tag/rock-pi-s-v20210924) 的 [API](https://api.github.com/repos/radxa/rock-pi-s-images-released/releases/tags/rock-pi-s-v20210924) 读取资产 45507800、45507835、45507799。文件为 `rockpis_ubuntu_focal_server_arm64_20210924_0418-gpt.img.gz`，与 v20 分开。压缩文件 210256811 B，SHA256 为 `ab59870212fbcbbf9093a6b08a281289eb7b127c74733e63bf1205f14e310128`。官方 MD5 对应**解压后的文件**，实测 716b82fc41fe8284053726795d6c7b0b。自行计算原始 950000128 B 的 SHA256 为 `a485f5c4f94dca099ae825a87a772c592df105757c13bbda45cfcc4e3119d782`。额外逐项核对 bmap 自身和 679 个范围，覆盖 171671 个 4096 B 块。MD5 与同处下载的 bmap 不能替代独立的发行签名。

使用普通文件解压、只读读取 GPT、各段和分区，用 7-Zip 提取原始文件并用 dtc 反编译，未挂载真实卡。复现用 [stock.py](../scripts/stock.py) 和 [analyze-stock.sh](../scripts/analyze-stock.sh)，后者使用 Linux mtools、debugfs。原厂完整哈希见[组件清单](../manifests/stock.json)和[启动分区清单](../manifests/stock-boot.sha256)。板主报告[下载页](https://wiki.radxa.com/RockpiS/downloads)上的两项都能在其 V1.3 上运行。页面显示的 Ubuntu Bionic 标题与说明不一致，实际 href 指向上述 Focal 20.04 文件。Debian Buster 的 href 指向同一 Release 中的 `rockpis_debian_buster_server_arm64_20210924_0412-gpt.img.gz`。旧系统实机内核字符串与此镜像吻合。以下原件比对不代表实机卡经更新后的引导区也逐字节相同。

## 第二个已知可用的发行版本

实际下载 [Debian Buster 0412](https://github.com/radxa/rock-pi-s-images-released/releases/download/rock-pi-s-v20210924/rockpis_debian_buster_server_arm64_20210924_0412-gpt.img.gz) 和同批的 MD5、bmap。压缩件 221615524 B，SHA256 为 `ab37feb23634ce62ddac34c6b68d3e4a384348fef2d92c8ac5b95a1cd5145050`。原始文件 950000128 B，MD5 为 `2178fa67a2c199a3c09d9ae1e63420bd`，与官方清单一致。原始 SHA256 为 `ef70ec8cddc35f43f2d274e5321f022fc412166549655fff8c09331697027a53`。681 个 bmap 区间、171195 块及 GPT 通过。详见[实测清单](../manifests/buster.json)。

| Buster 和 Focal 的对比 | 结果 |
|---|---|
| idbloader、uboot、trust | 三段偏移、长度、二进制内容全部相同 |
| Kernel Image、config、板级 DTB、UART0 overlay、boot.cmd、boot.scr | 各自 SHA256 相同 |
| GPT | 边界和类型相同，磁盘 GUID 与两个 PARTUUID 不同 |
| initrd、uEnv、extlinux | 各自 SHA256 不同。Buster 的 uEnv 使用根 UUID 2a975457-7408-4fda-bd37-22b8d2df5b6f 和 initrd 长度 0x5c9a03 |

两种已运行的发行版共同支持保留 2021 引导组合的选择。它们共享旧内核，不能证明新内核交接已经成功。可在提取 Focal 后运行 `python3 scripts/compare-buster.py` 下载对照原件、复核三段二进制和 FAT 列表。此步骤独立于正式装配。

## 介质布局

主、备 GPT 头及分区数组的 CRC32 都通过，主表 LBA 1、数组 2 至 33，备份数组 1855436 至 1855467，备份头 1855468。扇区为 512 B。与 [Radxa 分区说明](https://wiki.radxa.com/RockpiS/partitions)中 2019-12-18 之后的两分区方式相符。

| 内容 | LBA 或字节偏移 | 长度 | 核对结果 |
|---|---:|---:|---|
| idbloader | LBA 64 | 129164 B | Rockchip SD ID 头和 DDR、对齐间隙、miniloader。bmap 对齐分配 128 KiB |
| DDR | 34816 B | 11044 B | RK33，v1.26，589 MHz UART0 M0 参考文件完全一致 |
| miniloader | 47104 B | 114828 B | emmc_port_support_sd_20190717 完全一致 |
| uboot.img | LBA 16384 | 1048576 B | LOADER 封装，单个 1 MiB 槽 |
| U-Boot 有效负载 | 8390656 B | 651376 B | 头字段给出 RAM 0x00600000，含内部 FDT |
| u-boot.dtb | 9022800 B | 19230 B | stdout-path 指向 ff0c0000，UART2 M0 |
| trust.img | LBA 24576 | 1048576 B | BL3X 封装，1 MiB 槽，两个 BL31 段 |
| BL31 段 0 | 0xc00800 B | 49224 B | RAM 0x10000，ELF 内存长 94208 B，封装留 100 扇区 |
| BL31 段 1 | 0xc0d000 B | 8192 B | RAM 0xfff82000，16 扇区 |
| boot 分区 1 | 32768 至 262143 | 112 MiB | ESP 类型、FAT16，UUID 0B53-6085 |
| rootfs 分区 2 | 262144 至 1855435 | 815765504 B | Linux filesystem、ext4，UUID d99ac41e-e8cc-4c73-a420-e71f15e42042 |

隐藏区域间隙均检查为零。新镜像独立创建保护 MBR、两份 GPT 和文件系统，只按清单写入 idbloader、uboot、trust 各自完整长度。

### 当前源码的 TF 布局

前 16 MiB 保留 GPT 主表和三段原厂引导。分区 1 从 LBA 32768 开始，设置 GPT 启动标志，ext4 同时容纳 `/boot`、`/tmp` 和系统文件。打包时只生成 p1。首次启动保留 p1 起点和 PARTUUID，扩大到卡尾预留的 p2 swap 之前。具体容量见[构建说明](BUILD.md#镜像大小)。

原厂 U-Boot 二进制中有 `ext4load`、`boot_prefixes=/ /boot/` 和可启动分区扫描逻辑。新脚本从 `/boot/` 读取 Image、initrd 和 DTB。禁用 ext4 的 64 位描述符、metadata_csum_seed 和 orphan_file。静态回读无法确认旧引导程序的 ext4 兼容性。请用备用卡验证首次上电、扩容后重启及断电冷启动，保留原卡。

### rc8 的 FAT 布局（旧卡）

保留 FAT 起点 LBA 32768。分区 1 到 LBA 165887 为止，分区 2 从 LBA 165888（81 MiB）起，首次启动后扩展到卡尾。旧版到 rc5 的根分区从 LBA 262144 起。保留 GW2 的标识符和按 PARTUUID 启动的方式。请在备用卡写入完整镜像，切勿将新分区表覆盖到旧卡。

FAT16 分区共 65 MiB。其中 1752 个保留扇区、两份各 132 扇区的 FAT 和 32 个根目录扇区共占 1 MiB。余下 32768 个 2 KiB 簇给文件使用，`df` 统计为 64 MiB。当时的镜像校验从 BPB 读取实际几何参数，比对两份 FAT，并在 `layout.json` 记录已用和剩余空间。

`/boot` 默认只读，保存单套 `Image`、`initrd.img`、启动脚本、设备树和首次登录文件。内核模块放在根分区的 `/usr/lib/modules`。日常日志和一般软件安装不会持续占用 `/boot`。更新内核、重建较大的 initramfs 或增加备用启动文件时需要复核容量。若以后超出，需重新规划新镜像的 FAT 末尾和根分区起点，不能直接扩展现有卡上的 FAT。

## 源码追溯和逐段匹配

[旧 BSP 树](https://github.com/radxa/rockchip-bsp/tree/06714bf4a687c6171db9f1da848fcca31ff0c198)固定的 build 为 e638ee66、rkbin 为 00ea6c4a、U-Boot 为 c93a0fc7，内核却是 1f77a854，不能将该树当作正式镜像的完整源码锁。实际内核为 4.4.143-65-rockchip-g58431d38f8f3。核查了[对应 DTS](https://github.com/radxa/kernel/blob/58431d38f8f36c01b8e44da9d0d27cbfe0502cfd/arch/arm64/boot/dts/rockchip/rk3308-rock-pi-s.dts)，它包含 rk3308k.dtsi。没有使用 stable 分支的后续 HEAD。

[mk-uboot.sh](https://github.com/radxa/build/blob/e638ee66b14fa8d4e7469acaa22a3f475dff02ab/mk-uboot.sh#L262-L293)指定 rksd 格式、追加 miniloader、用 loaderimage 按 1024 KiB 单槽打包、用 trust_merger 生成 BL31。实测 DDR 与 miniloader 文件的每个字节匹配。trust 并非整个 ELF，校验了 [rkbin v2.10](https://github.com/radxa/rkbin/tree/00ea6c4a8ec03d28865fc525138bb6be1f2e8240/bin/rk33) 的两个 PT_LOAD，内嵌 TF-A 字符串为 v1.3(release) 3a579d3，构建日期 2019-01-29。另一个 260430 B 的 USB 下载 loader 未作为整件出现在引导区。介质中 U-Boot 自报 2017.09-02389-gc93a0fc709，编译时间 2021-05-24 01:09:26 UTC。未对旧 U-Boot 做可复现源码重编，直接复用核实的二进制封装。

[历史构建目录](https://github.com/radxa/build/tree/e638ee66b14fa8d4e7469acaa22a3f475dff02ab) 的 board_configs.sh 对应 rk3308_linux_defconfig 和 rock-pi-s-rk3308_defconfig。rockpis-partitions.sh 给出 229376 个 boot 扇区。mk-image.sh 的独立 FAT 示例只建 100 MiB；mk-kernel.sh 和 extlinux/rk3308.conf 使用 /Image、固定示例 PARTUUID。这些与正式包实物有差异。

## 实际启动文件

U-Boot 环境中先遍历 usb0、mmc0、mmc1 等，扫描 / 和 /boot/。每个前缀先运行 scan_dev_for_scripts，再运行 scan_dev_for_extlinux。因此应优先检查 boot.scr。它去掉 72 字节头后与 boot.cmd 相同。uEnv.txt 设 ttyS0,1500000n8、根 UUID、rk3308-uart0 overlay 和 0x816e8a 的 initrd 长度。旧基础 DT 的 UART0 关闭，实际提取的 382 B overlay 将其启用并选 uart0_xfer。最终用 booti 传入裸内核、带长度的 initrd 及 FDT。备用 extlinux.conf 则写 ttyFIQ0、devicetreedir 和同一根 UUID，旧 DT 的 fiq-debugger 默认关闭。不能仅按备用配置推断线上的输出。

FAT 内 vmlinuz 是未压缩的 10663944 B ARM64 Image，initrd 为 8482442 B legacy LZ4，板级 DTB 为 63554 B。原始 config 和 System.map 也在 FAT。配置中 STMMAC、DWMAC_ROCKCHIP、REALTEK_PHY、MMC_DW、8250_DW、GPIO LED 相关 trigger 均内置，RTL8723DS 为模块。根分区中发现 777 个 .ko，含 rockchip_wlan/rtl8723ds/rtl8723ds.ko。另有 rtlbt/rtl8723d_fw、rtl8723d_config、rtk_hciattach 和 rtl8723ds-btfw-load.service。NetworkManager、SSH、蓝牙固件服务在 multi-user.target.wants。NM 原配置使用 ifupdown,keyfile，允许有线和 Wi-Fi，20-rock.conf 开启 Wi-Fi 扫描随机化和稳定克隆地址。fstab 以 UUID 挂载根卷和 FAT。

## 新内核交接

[booti 源码](https://github.com/radxa/u-boot/blob/c93a0fc70993c12e605b1312577252ca9cdec6c8/cmd/booti.c)读取 ARM64 头部和 flags 位 3，再按 2 MiB 对齐，见[内核启动规范](https://docs.kernel.org/arch/arm64/booting.html)。旧默认 scriptaddr 为 5 MiB、kernel_addr_r 为 6.5 MiB、fdt_addr_r 为 31 MiB、ramdisk_addr_r 为 64 MiB。脚本中改用明确地址。首轮 Image 头 text_offset=0、size=0xf80000、flags=0xa，加载到 8 MiB 时无需上述重定位。保留 8 至 72 MiB 的最大内核窗口；实际至 23.5 MiB。FDT 在 80 MiB 并扩展 64 KiB，initramfs 放 96 MiB 且限制小于 32 MiB。两个 high 值禁止二次搬移。Linux 解包 initramfs 还需额外内存，低内存启动必须真机确认。验证脚本只放行相符的文件、地址及头部。

新启动卷只有一个主脚本，指定 /Image、/rockchip/rk3308-rock-pi-s.dtb 和 /initrd.img，保存加载器给出的 filesize，根参数为新 PARTUUID。不会由板名去猜 DTB，也不提供会回退到旧地址的 extlinux。PSCI、SMP、BL31 的 SMC 响应、内存上报、MAC 注入和时钟仍需在真实固件上检查。
