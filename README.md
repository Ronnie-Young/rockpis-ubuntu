# ROCK Pi S V1.3 · Ubuntu 26.04 LTS Minimal

**GW1 单网口 IPv4 网关**　[部署、私有配置恢复、实测与回滚](docs/GATEWAY.md)。本分支加入原生 nftables、TPROXY、REDIRECT、Socket、策略路由及 v2rayA 2.5.18。首次启动仍使用 DHCP，面板和网关均默认停用。请先在板端执行 `sudo rockpis-check` 和 `sudo rockpis-gateway-check --expect stopped`。下文 rc3 的启动记录只适用于旧版。

面向早期 Radxa ROCK Pi S、RK3308、256/512 MiB、TF 卡启动。默认不探测未焊接的 SD NAND。只提供 ARM64 命令行系统。内核来自 Linux 6.18.70，早期引导来自 Radxa 2021-09-24 的非 v20 Focal 镜像，用户空间来自 Ubuntu Base 26.04.1 和 Canonical 签名的 ARM64 软件源。

板主确认可用的 [Radxa 下载页](https://wiki.radxa.com/RockpiS/downloads)上，Ubuntu Bionic 链接实际为 Focal。已比对该页 Debian Buster 和 Ubuntu 的两份原件，发现它们的三段引导、内核和板级 DTB 均相同。

**验收状态**　[v26.04-rc3](https://github.com/Ronnie-Young/rockpis-ubuntu/releases/tag/v26.04-rc3) 已在一块早期 V1.3 上从 TF 启动。四核、有线 DHCP、SSH 监听、双灯服务、首次扩容和蓝牙固件加载均有实机记录。Wi-Fi 连接地址、蓝牙配对和长期稳定性待测。旧验收脚本曾误报扩容失败，详见[测试报告](docs/TEST_REPORT.md)。请保留可用旧卡，用另一张卡测试。

## 获取和使用

旧版请到 [Releases](https://github.com/Ronnie-Young/rockpis-ubuntu/releases) 选择适用版本。GW1 从对应 Actions 运行下载，核对 SHA256 后从第 4 步开始。

1. 自行构建时进入 [Actions → ROCK Pi S V1.3](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/workflows/build.yml)，点击 **Run workflow**，选择包含 GW1 完整改动的分支，保持两个复选框不勾选，LED 预设默认 `io`。`release_tag` 留空。推送和 PR 都不会触发构建。
2. `kernel` 在 x86_64 交叉编译或恢复同一配置的缓存。`image` 在 ARM64 上安装用户空间，生成磁盘文件并回读校验。只勾选 `kernel_only` 会跳过打包。板载存储选项只对完整镜像有效。
3. 完整构建成功后，从 **Summary** 或 **Artifacts** 下载 `rockpis-v13-ubuntu-26.04.1-arm64-gateway-gw1.img.xz`，按[烧录说明](docs/FLASHING.md)核对摘要中的 SHA256。另有验证包 `gateway-gw1-verification`。两者保留 14 天。
4. 使用 balenaEtcher 把完整的 `.img.xz` 烧入备用卡，插网线并上电。在路由器查找主机 rockpis，执行 `ssh -t rock@设备IP`。
5. **用户名 rock，初始密码 rock，首次登录必须修改。** 看到 Current password 时再输入一次 rock，随后输入两次新密码。如断开连接，用新密码重新登录。sudo 也使用新密码。具体见[首次开机](docs/FIRST_BOOT.md)。
6. **LED 服务已经预装并开机启用。** 默认蓝灯指示写入，绿灯指示读取。运行 `sudo set-leds` 即可打开英文菜单切换[八种模式](docs/LED_CONTROL.md)，重启后保留。
7. **含外设菜单的镜像**可用 `sudo set-hardware` 配置 [GPIO、I²C、SPI、PWM、UART、I²S、传感器、USB Gadget 和 USB/IP](docs/PERIPHERALS.md)。先验证默认配置能启动。引脚选择在重启后生效，USB 功能默认关闭。早期 rc1 无此外设菜单。

初始凭据是公开的。请在可信、隔离的局域网完成首次登录，不要提前把 SSH 暴露到公网。也可以在烧录前[自行设置密码或公钥](docs/FLASHING.md)，跳过通用初始密码。提交 47c31fb 和 d954713 的早期构建没有这个默认密码。

## 烧录后验收

登录开发板并完成首次改密后，按[板端验收说明](docs/BOARD_CHECK.md)在开发板终端执行。检查程序随源码提供，默认只读，使用系统自带 Python，不需要安装软件。已有 rc2 可直接检查。

## 文档

| 需要查什么 | 文档 |
|---|---|
| 板型、引脚、可选板载存储 | [硬件](docs/HARDWARE.md) |
| 外设配置、引脚冲突与恢复 | [外设菜单](docs/PERIPHERALS.md) |
| 原始镜像拆解、哈希、加载地址 | [启动链](docs/BOOT_ANALYSIS.md) · [清单](manifests/stock.json) |
| Armbian 差异、启动故障排序 | [兼容性](docs/COMPATIBILITY.md) |
| 单步构建与重现 | [构建](docs/BUILD.md) · [来源](manifests/SOURCES.md) |
| 网络和 LED | [网络](docs/NETWORK.md) · [读写分灯](docs/LED_CONTROL.md) |
| 诊断与实机验收 | [故障定位](docs/TROUBLESHOOTING.md) · [测试报告](docs/TEST_REPORT.md) |
| 版本记录 | [变更](CHANGELOG.md) |

上游内核、固件和 Ubuntu 软件包各自遵循其许可证。仓库不存放原厂镜像或 rkbin 二进制文件。重新分发成品前应核对各项再分发条件和对应源码义务。
