# LED 模式选择

镜像已预装并启用 rockpis-leds。SSH 登录后运行 `sudo rockpis-leds menu`，输入编号或名称并回车。直接回车取消。选择会立即生效并写入 `/etc/default/rockpis-leds`，重启继续使用。也可以在 Actions 手动构建时选择 `led_mode` 来设置初始值。

| 编号 | 模式 | 蓝灯 | 绿灯 |
|---|---|---|---|
| 1 | `io`（默认） | 写入 | 读取 |
| 2 | `reverse` | 读取 | 写入 |
| 3 | `blue` | 读或写 | 熄灭 |
| 4 | `green` | 熄灭 | 读或写 |
| 5 | `classic` | 心跳 | 常亮 |
| 6 | `heartbeat` | 心跳 | 熄灭 |
| 7 | `power` | 熄灭 | 常亮 |
| 8 | `off` | 熄灭 | 熄灭 |

```bash
sudo rockpis-leds modes
sudo rockpis-leds mode
sudo rockpis-leds mode classic
sudo rockpis-leds mode off
sudo rockpis-leds mode io
```

前两行分别列出所有选项和当前保存的选项。后三行演示切换到原厂灯效、持续熄灯、恢复蓝写绿读。命令 `mode 5` 和 `mode classic` 等效。切换会启动服务，但保留原先的开机启用设置。最后四种模式不轮询磁盘。启动早期内核仍可能短暂点亮 LED，预设由服务接管后生效。

## 默认模式与设备识别

保持原脚本 v3 的命令路径 /usr/local/sbin/rockpis-leds 与 rockpis-leds.service。Debian 包将管理命令安装在 /usr/sbin，在本地路径不存在时创建兼容链接。旧版脚本已能在循环中用 Bash 内置 read 计时，保留其采样规则与使用习惯，改用 C 和单调时钟。v4 使用确定的板级标签，改名时按 sysfs 实际名称配置，避免误选同色外接灯。

| 行为 | 结果 |
|---|---|
| 物理读取 | 绿灯 GPIO0_A6 |
| 物理写入 | 蓝灯 GPIO0_A5 |
| 同时发生 | 两个独立事件，软件模式共用同一段亮灯时间 |
| 无活动、计数器回退 | 无新脉冲。停服务时清零 |

程序从根目录的 st_dev 解析 /sys/dev/block 下真实父设备，再读取 /sys/class/block/整盘/stat 的第 3、7 列。[Linux 文档](https://www.kernel.org/doc/html/latest/admin-guide/iostats.html)定义这两个字段。只认直接 MMC 盘及其分区，拒绝 dm、RAID、网络或 overlay 根。采样只打开一次 stat，不启动子进程。优先用 [oneshot](https://www.kernel.org/doc/html/latest/leds/ledtrig-oneshot.html) 的 shot，单灯初始化失败可回退到 none 加软件计时。服务失败后限速重试，故障与网络和 SSH 没有依赖关系。

```bash
sudo rockpis-leds status
sudo rockpis-leds test
sudo rockpis-leds stop
sudo rockpis-leds start
sudo rockpis-leds restart
sudo rockpis-leds disable
sudo rockpis-leds enable
sudo rockpis-leds off
sudo rockpis-leds restore-default
```

test 暂停监控，依次点亮绿、蓝、两灯，再恢复原运行状态。`off` 和 `restore-default` 都会临时停止服务，并保留已保存的模式。前者立即熄灯，后者恢复蓝色 heartbeat 和绿色 default-on。使用 `start` 重新应用保存的设置。enable、disable 同步开机设置，当前运行状态用 start、stop 单独控制。test 使用灯接口，不靠写卡模拟负载。页缓存命中可能没有实际磁盘读取，后台服务也可能产生真实写入。

编辑 /etc/default/rockpis-leds 后 restart。MODE 默认 io。旧配置省略 MODE 时也使用 io。READ_LED 和 WRITE_LED 必须不同，分别指定表格中绿灯、蓝灯对应的 sysfs 名称。POLL_MS 默认 250，最小 50，MAX_HZ 默认 4，范围 1 至 20。实际间隔取轮询值和向上取整的 1000/MAX_HZ 中较大者。ON_MS 默认 30，至少 1，至少留 10 ms 熄灭。AUTOSTART、DEBUG 为 0 或 1。DEBUG 只输出启动方式。缩短亮灯时间会降低平均视觉亮度，不改变瞬时硬件亮度。

只有维护其他系统时才需要单独运行 `sudo ./build.sh leds` 取得安装包，在目标板执行 `sudo apt install ./rockpis-leds_4.1.0_arm64.deb`。删除用 `sudo apt remove rockpis-leds`，完全清理配置用 purge。已有旧版自定义同名脚本或 /etc 下同名 unit 时先核查所有者并备份，避免覆盖。构建任务运行 [模拟测试](../tests/leds.c)，包括 mmcblk0p1、mmcblk0p2、mmcblk1p2、拒绝非 MMC、四种事件、计数清零与回退熄灯。另对八种预设逐一检查事件映射与固定触发器。[菜单测试](../tests/led-modes.sh)使用临时配置和模拟 systemctl，覆盖切换、取消、无效输入、旧配置与开机设置。GPIO 真实亮度和时序须实测。
