# ROCK Pi S V1.3 板端验收

适用于 [v26.04-rc2](https://github.com/Ronnie-Young/rockpis-ubuntu/releases/tag/v26.04-rc2) 和本工程使用相同内核与板级标识的后续 TF 镜像。先按[首次启动说明](FIRST_BOOT.md)登录并完成改密，等首次初始化结束。无法获取 IP 或登录时请先看[串口排障](TROUBLESHOOTING.md)。

## 在开发板终端执行

GW1 已预装，直接在开发板执行 `sudo rockpis-check` 和 `sudo rockpis-gateway-check`。详细步骤见[网关验收](GATEWAY.md)。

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

GW1 预装的 `/usr/sbin/rockpis-check` 的 SHA256 为 `f2248ef8b54ea933b14ae141746be3b6e31a9ba7c6ab88d2574896fc84547ef5`。

## 两种检查分别做什么

常规模式读取运行中的设备树、系统版本、CPU 核心数、可见内存、温度、zram 和系统盘身份。核对 TF 主备 GPT 和 CRC、ext4 实际大小、原厂三段引导、内核、initramfs、boot.scr 和两份基础 DTB。检查服务、SSH 监听、板载网口链路、IPv4、DHCP 租约、默认路由、无线枚举、语言、时区、APT 配置、双灯、运行中内核配置和外设驱动。内核日志只统计特定异常，不输出原文。下载后的常规检查不访问外网，不重启、不扫描总线、不改灯效或分区。

扩展模式另做两件事。

- 访问 Ubuntu 官方源，使用系统归档公钥验证 resolute 的 InRelease。网络、DNS、系统时间、服务器可达性都可能影响结果。它不会更新 APT 索引或安装软件，完整软件源更新仍需单独执行 `sudo apt update`。
- 只有匹配目标设备、分区和启动文件清单，且 /var/tmp 位于同一根文件系统、可用空间至少 64 MiB 时，才以直接 I/O 方式分阶段写入共 1 MiB 随机数据并逐块回读。只操作自动释放的匿名普通文件，不写裸盘，不清空全局页缓存。系统盘统计同时包含后台活动。内核或文件系统不支持该方式时不会改用其他盘。

使用默认 io 模式时，先观察写入阶段蓝灯，再观察读取阶段绿灯，最后观察交替读写时两颗灯是否都响应。结束后等待磁盘空闲，双灯应熄灭。后台写入或文件系统日志可能引起额外闪烁。需要单独点亮两灯时另行运行 `sudo set-leds test`，该命令会短暂停止灯效服务。脚本不会把扇区增长等同于实体灯光已经验证。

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

退出码 0 表示已执行的项目没有 FAIL 和 WARN，1 表示有失败，2 表示有警告，3 表示目标身份不符或无法取得完整报告。新构建从 ext4 的 `/usr/lib/rockpis/boot.sha256` 读取本次打包的五项摘要，仅用于检查 FAT 与本次镜像的一致性。下载镜像仍需核对发布页的 SHA256。没有清单时使用公开 rc2 的固定摘要。不要为通过检查而修复分区、覆盖启动区或重刷旧卡。

最终验收还应观察冷启动 3 次、重启 5 次、拔插网线重连、Wi-Fi 实际连接、LED 实际亮灭、外接模块和 24 小时稳定性。比较重启前后的可用内存与温度。完整清单见[测试报告](TEST_REPORT.md)。
