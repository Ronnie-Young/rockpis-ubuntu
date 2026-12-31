# 早期 V1.3 硬件依据

实物信息来自板主。PCB 丝印 ROCK PI S V1.3、20190910，SoC 丝印 RK3308，板载 SD NAND 空焊，旧卡能以 Ubuntu Focal 和 4.4.143-65-rockchip-g58431d38f8f3 启动。板主另外确认 [Radxa 下载页](https://wiki.radxa.com/RockpiS/downloads)的 Debian Buster 和标为 Ubuntu Bionic 的两项均能运行。后者在该页面实际链接到 Focal 20.04，和板主提供的系统版本相符。旧卡中根盘为 mmcblk0，eth0 可用，能看到 wlan0、p2p0。尚未取得运行 DTB、UART 日志、实际内存容量、WLAN SDIO ID 或 SoC stepping。不能仅凭丝印给出 A/B/B-S 结论。

[Radxa 的版本说明](https://wiki.radxa.com/RockpiS/hardware/revisions)明确区分早期 V1.3 和 2022 年后使用 RK3308B-S 的板。下表核对了 [V1.3 原理图](https://dl.radxa.com/rockpis/docs/hw/ROCK-PI-S_v13_sch_200910.pdf)、[新文档的排针表](https://docs.radxa.com/en/rockpi/rockpis/hardware/pin-gpio)、Focal 镜像 DTB 和 6.18.70 的 rk3308.dtsi、rk3308-rock-pi-s.dts。没有采用 v20、S0 或其它板子的 DTB。

| 子系统 | 证据和处理 |
|---|---|
| CPU、内存、保留区 | 四个 Cortex-A35，PSCI SMC。旧 DT 有零长度标志性 DRM 保留区，BL31 低地址段和片内 SRAM 不作普通载荷。新 DT 不硬编码 RAM，依赖引导程序填入可用区及保留信息。用串口 DRAM、/proc/iomem、MemTotal 和在线核数复核。 |
| 调频、供电 | 旧表含最高 1296 MHz 的条目。新表为 408/600/816/1008 MHz，基准目标 950/950/1025/1125 mV。沿用主线 VDD_CORE PWM0（ff180000，周期 5000 ns、反相、827000 至 1340000 µV）及固定 VDD_LOG 1.05 V，不移植 B-S 表或超频。旧 U-Boot 自有早期电源参数，不能用 Linux 表反推启动阶段电压。 |
| 电源域和时钟 | 板上独立降压和固定电源，未附加未证实的 PMIC。使用 RK3308 CRU、GRF、Rockchip I/O domain、reset 和 pinctrl。旧 DT 中 vccio2/3 对应 1.8 V，主线使用 VCC_IO；实机需核对电源域，不要直接套其它板的调整值。 |
| TF 卡 | ff480000，4 线，使用原生检测引脚。主线已有 SD 高速，限制 50 MHz、禁 1.8 V 切换，检测去抖 200 ms。旧 DTS 有拼写错误的 max-frequeency 和 ard-detect-delay，不能假定这些字段生效。 |
| 板载存储 | ff490000 在主线别名为 mmc0；TF 为 mmc1，SDIO 为 mmc2。主线默认启用 8 位 eMMC，旧 DT 为 4 位。按空焊信息默认禁用 ff490000。不要用固定 mmcblk 编号判断系统盘。 |
| Ethernet | ff4e0000，RMII 时钟输出，RTL8201F，PHY 地址 1。旧 MAC 用 snps,reset-gpio 与 0/50000/50000 µs。新 PHY 子节点使用 GPIO0_A7 低有效、复位和释放各 50 ms。主线 DWMAC、Realtek PHY 内置，加入 Armbian 的 10 Mbps 时钟修复，100/10 Mbps 都需测试。 |
| 无线和蓝牙 | 原理图和旧 DT 为 RTL8723DS。SDIO ff4a0000，GPIO0_A2 低有效复位、A0 唤醒，主线 mmc-pwrseq-simple、rtw88_8723ds。UART4 为蓝牙，GPIO4_B3 使能、B2/B4 唤醒，H5、RTL、BlueZ。用 SDIO ID 和 dmesg 最终确认装配。 |
| USB | 主线启用 EHCI/OHCI Host、Innosilicon USB2 PHY、DWC2 OTG 默认 peripheral，沿用 GPIO0_C5 电源开关。未自动启用 USB 网络共享。 |
| 排针和外设 | 见[外设配置表与恢复方法](PERIPHERALS.md)。可选配置默认不占用 SPI、额外串口或传感器地址。 |
| 串口 | UART0 ff0a0000 为新系统 serial0，UART2 ff0c0000 为旧 U-Boot 内置 DT 的 stdout。分段接线见[故障定位](TROUBLESHOOTING.md)。 |
| 热管理和复位 | RK3308 TSADC ff1f0000 和两个热区使用固定 Armbian 补丁，硬件关断走 CRU，保留主线 DesignWare watchdog ff080000，未自动喂狗。温度标定和降频待测。 |
| 双灯 | GPIO0_A5 蓝、A6 绿，高有效。开关型 GPIO。旧 max_brightness=255 不代表有 PWM 调光。 |

## 带 SD NAND 的同版 PCB

原理图的 U4200 参考料为 XTSD01G，走 EMMC_CLK、EMMC_CMD、FLASH_D0 至 D3，属于四线 SD 接口。不能由原理图推断实物已焊、容量或兼容所有替代料。先确认实物料号，保留原存储备份。仅针对同类 SD 协议的器件使用实验选项。

同一镜像内有第二份派生树。[生成脚本](../scripts/sdnand.sh)校验主线引脚组，选原有 emmc-bus4 和对应时钟、命令线，启用 4 位、非可移除、禁 MMC/SDIO 探测、禁 1.8 V。以 `/boot/sdnand.on` 是否存在决定选择（旧卡为 FAT 根目录），内容无关。可在另一张测试卡上创建或移除该文件切换，无需重新编译。上电后用 `lsblk -o NAME,TYPE,SIZE,MODEL,FSTYPE,MOUNTPOINTS` 和 `readlink -f /sys/class/block/mmcblk*/device` 对照控制器。系统不会自动格式化、扩容或挂载 SD NAND。

这只解决 Linux 枚举路径。板载旧引导可能比 TF 卡优先，Linux DT 无法改变 BootROM 启动顺序。直接从 NAND 启动还需核对容量、Maskrom 恢复方式、早期加载器、卡槽优先级以及单独的根卷布局。当前镜像只按 TF 启动设计，不要向板载介质写入它。
