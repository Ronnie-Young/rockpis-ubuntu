# ROCK Pi S V1.3 板端验收

适用于 v26.04-rc2/rc3、GW1、GW2 和本工程使用相同内核与板级标识的后续 TF 镜像。先按[首次启动说明](FIRST_BOOT.md)登录并完成改密，等首次初始化结束。无法获取 IP 或登录时请先看[串口排障](TROUBLESHOOTING.md)。

## 在开发板终端执行

rc8 已预装验收工具，直接在开发板执行 `sudo rockpis-check` 和 `sudo rockpis-gateway-check --expect stopped`。驱动主动测试使用 `sudo rockpis-driver-test`（默认只读；`--network`、`--storage` 需显式选择）。详细步骤见 [GW2 报告](GW2.md) 和[网关验收](GATEWAY.md)。

旧版 rc2、rc3 如需验证，请使用下面的命令。脚本暂存于内存，下载和校验成功后由板上已有的 Python 执行，退出后自动删除。若校验失败请停止，核对说明和脚本是否来自同一版本。

```bash
(
    set -e
    f=$(mktemp /dev/shm/rockpis-check.XXXXXX)
    trap 'rm -f "$f"' EXIT
    curl -fsSL https://raw.githubusercontent.com/Ronnie-Young/rockpis-ubuntu/748e91c1f357dfd54739d5235e2f44ae0aa32c5e/scripts/check-rockpis.py -o "$f"
    echo "eb9750ef50cc89b4724690ef2156730a6baa870619013f63ee08492999c4af5e  $f" | sha256sum -c -
    sudo /usr/bin/python3 -I -B "$f"
)
```

默认执行只读检查。需要测试联网和读写时，在最后一条命令的 `"$f"` 后追加 ` --full`。报告直接显示在终端，末尾有 CHECK END 表示执行完毕。报告不会自动上传。

rc8 预装的 `/usr/sbin/rockpis-check` 的 SHA256 为 `6720c2c37c236b91a0b7b26d6f29f8d34612ebf814eb11d58747abfcab9f53a2`。

当前源码的 `rockpis-check` SHA256 为 `26f6c7ddb0a8164ea1dd6be90db4863c9fab0bfe7d288859e1ccb39c23b1b8e9`。

## 核对 CPU 名称与容量

在开发板执行 `sudo rockpis-check` 即可，无需安装监控软件。以下命令可对照检查结果。

```bash
grep '^model name' /proc/cpuinfo
ls -l /sys/bus/event_source/devices/armv8_cortex_a35
cat /sys/bus/event_source/devices/armv8_cortex_a35/type
findmnt -T /boot
findmnt -T /tmp
df -B1 /tmp /boot /
set-memory status
cat /proc/swaps
lsblk -b -o NAME,SIZE,FSTYPE,MOUNTPOINTS
```

新卡的 `/boot` 和 `/tmp` 均应显示挂载点 `/`，TF 卡有 p1 ext4 和 p2 swap。旧 rc8 的 `/boot` 可用数据区为 64 MiB，`/tmp` 为 128 MiB tmpfs。使用出厂方案时，512 MiB 板的 `/proc/swaps` 应显示 `/dev/zram0` 的 Size 为 262144 KiB，256 MiB 板则为 131072 KiB。`lsblk` 统计原始设备，还包括 FAT 元数据和交换区头页。验收脚本同时兼容旧卡，不会按新容量检查旧布局。

自选[内存方案](MEMORY.md)时按本次启动记录核对 ZRAM 容量和交换优先级。A 检查 ZRAM 优先级 100 和磁盘优先级 10。B 检查磁盘交换、ZSWAP 状态和缓存上限。

验收通过 [perf 事件源总线](https://man7.org/linux/man-pages/man2/perf_event_open.2.html) 检查 PMU 注册。rc6 实机上的链接指向 `/sys/devices/platform/arm-pmu/armv8_cortex_a35`。旧脚本只查 `/sys/devices` 第一层，可能误报未注册。若事件源或 `type` 缺失，用 `sudo journalctl -k -b | grep -iE 'pmu|perf'` 查看日志。无需放宽 perf 权限。

rc8 不预装 btop，不写入监控工具的用户配置。[原版 btop 1.4.6](https://github.com/aristocratos/btop/blob/v1.4.6/src/linux/btop_collect.cpp#L391-L420) 优先读取 `/proc/cpuinfo` 的 `model name`，缺失时只在 `/sys/devices` 第一层查找 `arm*`。rc6 的 PMU 路径位于更深层。rc8 的[小范围内核补丁](../patches/rk3308-cpuinfo-model.patch)仅对同时匹配两项设备树标识和 Cortex-A35 MIDR 的 64 位读取者提供 `RK3308 Cortex-A35`，保留 32 位兼容输出。预期上面第一条命令出现四行。旧版缺少该字段时只提示 INFO。若已自行安装 btop，用普通用户重新启动它，检查标题并确认没有设置 `custom_cpu_name`。界面效果待实机确认。

## 两种检查分别做什么

常规模式读取运行中的设备树、系统版本、CPU 核心数、可见内存、温度、zram 和系统盘身份。核对 TF 主备 GPT 和 CRC、ext4 实际大小、原厂三段引导、内核、initramfs、boot.scr 和两份基础 DTB。检查服务、SSH 监听、板载网口链路、IPv4、DHCP 租约、默认路由、无线枚举、语言、时区、APT 配置、双灯、运行中内核配置和外设驱动。内核日志只统计特定异常，不输出原文。下载后的常规检查不访问外网，不重启、不扫描总线、不改灯效或分区。

扩展模式另做两件事。

- 访问 Ubuntu 官方源，使用系统归档公钥验证 resolute 的 InRelease。网络、DNS、系统时间、服务器可达性都可能影响结果。它不会更新 APT 索引或安装软件，完整软件源更新仍需单独执行 `sudo apt update`。
- 只有匹配目标设备、分区和启动文件清单，且 /var/tmp 位于同一根文件系统、可用空间至少 64 MiB 时，才以直接 I/O 方式分阶段写入共 1 MiB 随机数据并逐块回读。只操作自动释放的匿名普通文件，不写裸盘，不清空全局页缓存。系统盘统计同时包含后台活动。内核或文件系统不支持该方式时不会改用其他盘。

使用默认 io 模式时，先观察写入阶段蓝灯，再观察读取阶段绿灯，最后观察交替读写时两颗灯是否都响应。结束后等待磁盘空闲，双灯应熄灭。后台写入或文件系统日志可能引起额外闪烁。需要单独点亮两灯时另行运行 `sudo set-leds test`，该命令会短暂停止灯效服务。脚本不会把扇区增长等同于实体灯光已经验证。

## GW2 驱动主动测试

`sudo rockpis-driver-test` 不带参数时只读取内核配置、工具、固件并调用 `modinfo` 检查全部 GW2 模块，不加载模块、不写盘、不改网络。退出码：0 全部 PASS，1 FAIL，2 有 SKIP/UNVERIFIED，3 不是目标 GW2 或没有 root。

- `sudo rockpis-driver-test --network`：在随机命名的两个私有网络命名空间内，测试 WireGuard 双端握手/收发/隧道 ping、VLAN、bridge+veth、CAKE、IFB/ingress/mirred 和 vcan SocketCAN；不改默认命名空间。需要 CAP_NET_ADMIN/CAP_SYS_ADMIN；失败或中断时只删除本次创建的资源。
- `sudo rockpis-driver-test --storage`：只在内存临时目录新建 16 MiB 文件，用 `losetup --find --show` 新分配空闲 loop，随后 `mkfs.exfat`、`fsck.exfat -n`、读写/中文文件名/校验和、卸载、只读重挂和回读；从不操作 `/dev/mmcblk*`、`/dev/sd*` 或已有 loop。没有安全 loop 或 tmpfs 时 SKIP。
- 两项都会输出 PASS/FAIL/SKIP 和清理结果；不要因为静态检查 PASS 就认为外设或主动测试已通过。

## 首次扩容如何核实

整卡设备用于校验 GPT 和原厂引导区。判定 ext4 容量时，脚本从正在挂载的根分区读取超级块，先校验设备号、UUID 和块大小，再对比分区与文件系统字节数。仍要求差额非负且小于 1 MiB，并检查首次扩容标记。

rc3 首次启动时，较早的日志可能显示备份 GPT 仍在原始镜像末尾。请以扩容服务结束后的结果为准。若旧版脚本报错，可在板端用以下只读命令交叉核对，无需重刷或手动修改分区。

```bash
df -h /
sudo journalctl -b -u rockpis-grow --no-pager -o cat
sudo env LC_ALL=C dumpe2fs -h "$(findmnt -nro SOURCE -M /)" | grep -E '^Block (count|size):'
ls -l /var/lib/rockpis/grown
```

## 判断结果

| 标志 | 如何理解 |
|---|---|
| PASS | 对应软件检查有符合预期的证据 |
| FAIL | 核心检查失败。优先检查最早的失败项。扩容异常先看 `sudo journalctl -b -u rockpis-grow` |
| WARN | 建议确认。未装无线模块、换了灯效、未连外网等情况要结合实际判断 |
| INFO | 本次测量值或提示 |
| SKIP | 未执行，例如只读模式跳过写盘，或缺少可选硬件 |
| MANUAL | 需要观察、接线或多次重启 |

退出码 0 表示已执行的项目没有 FAIL 和 WARN，1 表示有失败，2 表示有警告，3 表示目标身份不符或无法取得完整报告。新构建从 ext4 的 `/usr/lib/rockpis/boot.sha256` 读取本次打包的五项摘要，用于检查 `/boot` 与本次镜像的一致性。下载镜像仍需核对发布页的 SHA256。没有清单时使用公开 rc2 的固定摘要。不要为通过检查而修复分区、覆盖启动区或重刷旧卡。

最终验收还应观察冷启动 3 次、重启 5 次、拔插网线重连、Wi-Fi 实际连接、LED 实际亮灭、外接模块和 24 小时稳定性。比较重启前后的可用内存与温度。完整清单见[测试报告](TEST_REPORT.md)。
