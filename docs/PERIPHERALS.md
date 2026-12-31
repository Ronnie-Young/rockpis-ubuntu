# ROCK Pi S V1.3 外设配置

本页适用于带 `sudo set-hardware` 的镜像。v26.04-rc1 没有该命令。先用备用卡、网线和默认配置验证冷启动和 SSH，再按实际接线逐项启用外设。内核选项、设备树和用户空间工具可以在云端核对，连接器电气状态、波形、枚举和采样质量仍需在板上验证。

## 菜单和命令

```sh
sudo set-hardware
sudo set-hardware status
sudo set-hardware list
```

英文菜单每次选择一项，按 Enter 取消。勾选代表下一次启动要启用的项目。状态页的 Active pins 来自运行中的设备树，Next boot 来自 TF 卡。菜单和命令行使用同一份[配置表](../hardware/profiles.py)，会检查物理脚位、传感器地址和保留设备。配置 LED 仍用 `sudo set-leds`。

例如外接一个地址为 0x76 的 BME280，并使用 UART3。确认硬件和接线后执行以下命令。

```sh
sudo set-hardware enable bme280-76 uart3
sudo set-hardware status
sudo reboot
```

重连后用 `sudo set-hardware sensors` 和 `sudo set-hardware status` 检查，按需运行 `sensors`、`iio_info`、`i2cdetect -l`。要换用 SPI1，先执行 `sudo set-hardware disable uart3`，再执行 `sudo set-hardware enable spi1`。保存后重启一次即可。每次提交一组引脚，整组检查通过才会保存。USB 功能单独控制。

## 物理引脚与冲突

按 [Radxa 排针表](https://docs.radxa.com/en/rockpi/rockpis/hardware/pin-gpio) 连续编号，H1 为 1–26，H2 为 27–52。H2 的 39 脚对应第二排从 1 起数的第 13 脚。先核对 [V1.3 原理图](https://dl.radxa.com/rockpis/docs/hw/ROCK-PI-S_v13_sch_200910.pdf)、板上方向、模块逻辑电平和供电，断电接线，信号共地。不要把 5 V 接到 GPIO 或 ADC。调试串口用 3.3 V TTL，不接转换器 VCC。模拟输入需先核实允许范围，不要按数字口电压接线。

| 配置名 | 接口和引脚 | 使用限制 |
|---|---|---|
| 默认 I²C1 | H1 3 SDA、5 SCL | `gpio35` 释放两脚用于 GPIO，同时禁用 I²C1。恢复用 `disable gpio35` |
| `i2c0` | H1 23 SDA、24 SCL | 与 uart1、spi2 互斥 |
| `i2c3` | H1 11 SDA、13 SCL | 与 pwm2、pwm3 互斥 |
| `pwm2`、`pwm3` | H1 11、13 | 可分别选择。仅启用控制器，不自动输出波形 |
| `uart1`、`uart2` | H1 TX/RX 分别为 24/23、19/21 | 仅数据线，可一起启用。UART2 在早期 U-Boot 可能输出日志 |
| `uart3` | H2 39 TX、40 RX | 与 spi1 互斥 |
| `spi1` | H2 39 CS0、40 MOSI、41 时钟、42 MISO | 独占四脚，目标为 /dev/spidev1.0 |
| `spi2` | H1 19 MOSI、21 MISO、23 时钟、24 CS0 | 与 uart1、uart2、i2c0 互斥。接线需考虑早期 UART2 活动 |
| `i2s-out` | H1 12 BCLK、22 LRCK、18 数据输出 | PCM5102A，使用 I²S0 |
| `i2s-in` | H1 12 BCLK、22 LRCK、H2 28 数据输入 | ICS43432，与 i2s-out 二选一 |
| `codec` | RK3308 内置音频编解码器和 I²S2 | 独立声卡，模拟通路和增益待实测 |
| `w1`、`dht11` | H1 15，GPIO0_C1 | DS18B20 单总线或 DHT11 二选一，按模块要求外接上拉 |
| 默认 SARADC | H1 26 ADC_IN0 | `sudo set-hardware adc` 读取可见电压通道原始值 |

UART0 的 H1 8/10 保留给控制台，UART4 留给板载蓝牙，PWM0 参与核心供电。菜单不开放 SPI0 或 PWM0，不改动网口、TF、Wi-Fi、LED 及板载存储配置。不要在复位或引导期间让其他器件驱动调试 TX 线。I²C2 未列作已核实的排针接口。

- `sudo set-hardware gpio` 列出 gpiochip 和线路。仅对确认空闲的信号使用 `gpioget`、`gpioset` 或 Python 的 gpiod。排针编号、GPIO bank 偏移和设备编号含义不同。
- 用 `readlink -f /sys/class/pwm/pwmchip*/device` 核对 PWM2 的 ff180020 和 PWM3 的 ff180030。避免根据 pwmchip 的编号猜测通道。切勿操作供电用 ff180000。
- SPI 启用后通过 [driver_override](https://docs.kernel.org/spi/spidev.html) 绑定专门标记的 CS0 节点，默认上限 1 MHz。工具含 spi-config、spi-pipe 及 Python spidev。未自动收发数据。串口可通过 `stty -F /dev/ttyS3 -a` 确认，音频用 `aplay -l`、`arecord -l` 检查。
- 如果选中的外设无设备节点，查看 `journalctl -b -u rockpis-spi.service` 和 `sudo dmesg`。不要通过停用系统设备来强行抢占引脚。

## 传感器

I²C 传感器预设均在 I²C1。名称由型号、短横和两位十六进制地址组成。选择模块真实型号及地址，不做盲扫或自动改址。地址冲突时先移除旧选择。另可在已启用的 I²C 总线上使用 Python smbus。

| 型号 | 可选地址 |
|---|---|
| bme280、bmp280、bme680 | 76 或 77 |
| sht3x、sht4x | 44 或 45 |
| bh1750 | 23 或 5c |
| ina219、ina226 | 40 或 41 |
| ads1115 | 48、49、4a 或 4b |
| lm75 | 48 或 49 |
| mpu6050 | 68 或 69，仅轮询，未指定外部中断 |

`sudo set-hardware sensors` 列出 hwmon、IIO、单总线温度、热区和 I²C 总线。传感器可能由 hwmon、IIO 或 w1 暴露，部分设备不会出现在 `sensors` 输出中。电流读数须按模块实际分流电阻校准，ADC 原始计数也要按对应量程和比例换算。

## USB Gadget

USB-C 设备端使用 DWC2 和 [configfs](https://docs.kernel.org/usb/gadget_configfs.html)。使用带数据线的 USB 连接，测试时保留独立的有线网络管理通道。先确认供电，不要并联不同电源。USB-A 主机端保留，另提供 CH341、CP210x、FTDI、PL2303、CDC ACM 和 USB 声卡模块。

```sh
sudo set-hardware gadget acm
ls /sys/class/udc
sudo systemctl status rockpis-gadget.service
sudo set-hardware gadget off
```

默认关闭。一次选择一种功能，立即切换，重启保留。切换时会断开当前 USB 连接。配置失败会尝试恢复上一个选择。仅在存在 /etc/rockpis-gadget 时启动服务。

| 参数 | 功能 |
|---|---|
| `acm` | USB 串口，板端检查 /dev/ttyGS0，不自动提供登录终端 |
| `ecm`、`ncm`、`rndis` | USB 网卡，usb0 使用链路本地地址，不抢默认路由。主机端需要对应驱动 |
| `keyboard`、`mouse` | HID 设备描述符，默认不产生任何输入 |
| `storage` | 只读导出独立的 2 MiB 演示 FAT 文件，绝不映射系统盘或板载存储 |
| `uac1`、`uac2`、`midi` | USB 音频或 MIDI 端点，音频源和路由需按应用配置 |
| `off` | 断开并清除预设 |

示例使用 Linux 复合设备开发标识。量产需使用有权使用的 VID/PID。若启动异常，可通过网口执行 `sudo set-hardware gadget off`。

## USB/IP

默认不监听、不导出任何设备。仅用于可信隔离网络。[USB/IP 协议](https://docs.kernel.org/usb/usbip_protocol.html) 本身不提供这里需要的用户认证或链路加密。不要对公网开放 TCP 3240。

- `sudo set-hardware usbip client` 加载 vhci-hcd 并查看端口。使用 `usbip help` 查看连接和断开命令。
- `sudo set-hardware usbip list` 列出本机 USB 设备。
- `sudo set-hardware usbip server` 需手动输入 SHARE 才在本次启动开启 IPv4 监听。需要共享时仅向 usbip bind 指定明确确认的总线设备。不要导出系统盘、管理网卡、键盘或其他敏感设备。
- `sudo set-hardware usbip stop` 停止监听。已经绑定的设备仍需先结束远端使用，再用 `sudo usbip unbind -b BUSID` 解除绑定，将 BUSID 换成对应编号。

## 恢复默认引脚

执行 `sudo set-hardware reset` 后重启。若误配导致不能登录，断电取出测试卡，在 Linux 电脑挂载 ext4 根分区，普通版删除该卷下的 `boot/rockchip/extra.dtb`，启用 SD NAND 的版本删除 `boot/rockchip/extrasd.dtb`。旧 rc8 在 FAT 启动卷的 `rockchip/` 目录操作。保留原来的两份 rk3308 开头的 DTB 和 boot.scr。不改动原系统卡。

工具在写入前核对板型、TF 控制器、分区和 PARTUUID，使用 fdtoverlay 离线合并，再写入可选文件，完成后恢复原挂载模式。每种存储配置独立保存。引导脚本在可选文件缺失、读取失败或 FDT 头检查失败时使用对应基础 DTB。有效但配置不适合实际接线的 DTB 仍可能阻止启动，保存期间请勿断电。重置引脚不会关闭 USB，需分别使用 gadget off 和 usbip stop。
