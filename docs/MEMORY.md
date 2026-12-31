# set-memory

在 ROCK Pi S 上运行 `sudo set-memory`。方向键选择，回车编辑，也可以按快捷键。星号标出已保存的方案。菜单里的 `Active` 是当前状态，`Next boot` 是重启后的方案。

| 按键 | 模式 | 什么时候写 TF 卡 |
|---|---|---|
| 1 | ZRAM only | 换出的页压缩在内存里，不写卡。 |
| 2 | TF only | 直接写卡，省去压缩的 CPU 开销。 |
| **A** | **Hybrid** | **先用 ZRAM，满了再用 TF。新镜像默认。** |
| B | ZSWAP | 给 TF 交换区加一层内存压缩缓存。缓存放不下的页会写卡。 |
| 5 | Off | 关闭交换。内存不足时进程可能被终止。 |

以 512 MiB 板和 256 MiB 交换分区为例，**A** 有 256 MiB ZRAM 加 256 MiB 磁盘交换。**B** 只有 256 MiB 磁盘交换，默认最多拿可见内存的 10% 做压缩缓存。两种方案都按需使用内存。磁盘交换内容未加密。

`S` 查看详情，`R` 恢复默认，`?` 打开帮助，`Q` 退出。编辑时回车保留原值，输入 `q` 取消。核对 `Saved` 和 `Proposed` 后输入小写 `yes` 保存。**正常重启后生效。** 不要手工重启交换服务。

## 新卡和旧卡

- 新镜像在 Actions 里选 `swap_mib`，可选 64、128、256、512、1024 MiB，默认 256。首次开机从 TF 卡尾划出 p2。切换模式只改变使用方式，分区保留。磁盘交换仅使用校验通过的 p2。
- 原始 rc8 默认纯 ZRAM，未预装 `set-memory`。旧布局上已有此工具时，选 A 或 2 才在 ext4 根分区创建 `/var/lib/rockpis-memory/swapfile`，权限 0600。更改文件大小需要新文件大小加 512 MiB 可用空间。切回纯 ZRAM 并重启后可用 `sudo set-memory purge` 删除该文件。此命令不操作分区。
- 原始 rc8 内核没有 ZSWAP，菜单隐藏 B。新构建编入 LZ4 ZSWAP，只有选 B 才启用。与 [EAIDK-310](https://github.com/Ronnie-Young/EAIDK-310/blob/5cfd6f97537378cbc2f5387de370e2dcdd1cc39e/docs/memory-manager.md) 相比，省略了需要另一个专用分区的实验性写回 C 和依赖其启动配置的 CMA 调整。

## 命令行

```sh
set-memory status
set-memory watch 120
set-memory plan --mode A --zram auto
sudo set-memory set --mode A --zram auto --swappiness auto
```

`status`、`watch`、`plan` 只读。`set` 保留未指定的参数。`sudo set-memory reset` 恢复本卡默认值。

| 参数 | 用法 |
|---|---|
| `--mode` | `zram`、`disk`、`A` 或 `hybrid`、`B` 或 `zswap`、`off` |
| `--zram` | `auto` 按 MemTotal 是否达到 384 MiB 选 128 或 256 MiB。手动范围 64 MiB 至 MemTotal。 |
| `--zram-limit` | 压缩池实际 RAM 上限，默认 `none`。可选 16 MiB 至 ZRAM 逻辑容量。太小可能使换出失败。 |
| `--swap` | 仅限旧卡交换文件，64～1024 MiB，默认 256 MiB。 |
| `--zswap` | 仅限 B，默认 `10%`，支持 1%～50%。指定容量时换算成整数百分比并向下取整。 |
| `--swappiness` | `auto` 在纯 ZRAM 下为 100，其他启用交换的模式为 60。也可填 0～200，数值越高越倾向换页。 |

容量可写 `256M`、`256MiB`、`1GiB` 或 `50%`。百分比按 Linux 的 `MemTotal` 计算。

## 看内存压力

播放并快进时运行 `set-memory watch 120`，之后在应用和数据库备份高峰各测一次。每两秒采样，结束时报告最低可用内存。

- `Avail` 是可用内存，`Zpool` 是压缩池实际占用。压缩净收益估算为原始页大小减去池占用。
- `In/s`、`Out/s` 包含所有交换设备，单位 KiB/s。用 `swapon --show` 分开看 ZRAM 和 TF 用量。
- `MemFull`、`IOFull` 是采样间因内存或 I/O 同时停顿的时间比例。`OOM kills` 是内核因内存不足终止进程的次数。若频繁换页并出现停顿，先降低数据库缓存或错开备份。业务数据和备份要为根分区留足空间。

`rockpis-zram.service` 开机执行一次，无常驻进程。保存配置在 `/etc/rockpis-memory.json`，生效记录在 `/run/rockpis-memory.json`。配置损坏时回退纯 ZRAM。A 的磁盘检查失败时保留已启动的 ZRAM。检查故障用 `sudo journalctl -b -u rockpis-grow -u rockpis-zram`。

参考 [ZRAM](https://docs.kernel.org/6.18/admin-guide/blockdev/zram.html)、[ZSWAP](https://docs.kernel.org/6.18/admin-guide/mm/zswap.html)、[交换优先级](https://man7.org/linux/man-pages/man2/swapon.2.html)和 [PSI](https://docs.kernel.org/6.18/accounting/psi.html)。
