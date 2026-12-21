# 验证记录

## 已取得的证据

- Radxa 原件的 MD5、独立 SHA256、679 段 bmap、主备 GPT CRC、分区边界和引导区间隙均通过。DDR、miniloader 与 BL31 两段逐字节匹配，原始配置、内核、DTB、overlay、initrd 已提取。参见[启动链报告](BOOT_ANALYSIS.md)。
- 板主报告 Buster 和 Wiki 上标为 Bionic 的 Ubuntu 均可用。独立下载该页指向的 Buster 原件，核对 MD5、SHA256、681 个 bmap 范围、两份 GPT、三段引导和 9 个 FAT 文件。结果见 [buster.json](../manifests/buster.json)。
- 完整校验 Armbian 对照压缩文件的 SHA256，并从开头 17 MiB 核对引导组件和 FIT。板主保留的同名 Armbian 文件和 Focal 原始文件均经独立 SHA256 复核，与本次分析文件完全一致。没有故障卡的回读结果。
- [GitHub Actions 50705863124](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50705863124) 的 kernel 作业成功。提交 7f58c13，aarch64-linux-gnu-gcc 13.3.0，Linux 6.18.70-rockpis-v13。产物为 15816712 B ARM64 Image、37389 B DTB、76 个 .ko 和对应配置。读取回传产物确认 text_offset=0、运行大小 0xf80000、flags=0xa 和 MMC、LED、PHY、串口节点。哈希见 [kernel-7f58c13.sha256](../manifests/kernel-7f58c13.sha256)。
- 已查到 Ubuntu ARM64 Universe 的 btop 1.4.6-2、Realtek 固件包中的 rtw88/rtw8723d_fw.bin.zst 及蓝牙固件。包目录存在不等于目标系统已安装。

- [首次完整流程 50714743738](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50714743738/job/156493304922) 在 ARM64 上复核了内核缓存、Radxa 原件、固件、Ubuntu Base 和 FAT 文件。LED 模拟测试通过，dpkg-deb 已生成 arm64 包。随后在获取 Ubuntu 快照的 InRelease 时 TLS 校验失败，退出码 100。该次任务未生成整盘镜像，首次运行的 LED 包未单独上传。后续追加临时 CA 路径和失败时保留 LED 包的步骤，结果以新运行日志为准。

## 完整镜像关卡

本记录不预填尚未执行的结果。每次运行查看对应 reports 的 RESULT.txt、layout.json、gpt.txt、initramfs.txt、vermagic.txt、packages.tsv、led-tests.txt、grow.txt 和日志。完整流程要求 SHA、FAT/ext4、GPT 双份、引导区、内核标志、地址上界、模块、两份 DTB、initramfs、主机密钥清除、公钥初始化重试、服务、SSH、DHCP、btop、LED 模拟、压缩解压比对全部通过。增长测试用临时文件和模拟 sysfs，不写物理设备。完整构建是否成功以实际运行记录为准。静态检查和 ARM64 运行器都不等于实机启动。

## 真实 V1.3 验收单

以下均待实机执行。记录板号、TF 型号、电源规格、镜像和个性化文件 SHA256、串口日志、运行时长和结果。请勿使用旧卡进行写入实验。

- [ ] 1. TF 冷启动三次均进入系统，包含首次初始化。
- [ ] 2. 连续重启至少五次，观察每次 UART 和 DHCP。
- [ ] 3. 对照 DRAM 日志、/proc/iomem 和 free -h 确认 256 或 512 MiB，扣除保留区。
- [ ] 4. lscpu 与 /sys/devices/system/cpu/online 显示四核。
- [ ] 5. 在新卡用户目录创建临时小文件，sync 后校验内容，无 MMC I/O 错误。
- [ ] 6. ethtool 和插拔测试确认物理链路、速率及重连。
- [ ] 7. DHCP 取得地址、重启后 MAC 稳定、DNS 可用。
- [ ] 8. rock 公钥可登录并 sudo，错误密钥和密码均拒绝，SSH 主机指纹跨重启不变。
- [ ] 9. 核实 SDIO ID、无线扫描与连接，若有蓝牙检查 bluetoothctl list。
- [ ] 10. sudo apt update 无源或签名错误。
- [ ] 11. btop --version 和交互界面，核对 CPU、内存、磁盘、网络和温度，温度另用 /sys/class/thermal 对照。
- [ ] 12. 写入且 sync 时蓝灯闪，stat 第 7 列增长。
- [ ] 13. 从新卡读取未缓存数据时绿灯闪，stat 第 3 列增长。
- [ ] 14. 计数静止后两灯均灭。
- [ ] 15. 并行读写可同时触发，test 中两灯均能点亮。
- [ ] 16. 服务重启、stop、enable、掉电后自启行为与配置一致。
- [ ] 17. 检查 df、lsblk、实际 TF 盘上的 sgdisk -v，备份 GPT 正确且二次启动不重复扩容。
- [ ] 18. journalctl -b -p warning 和 systemctl --failed 无持续异常。
- [ ] 19. top 观察空闲消耗与 LED 服务唤醒，无持续日志写入。
- [ ] 20. 至少 24 小时记录 MemAvailable、zram、关键进程 RSS、温度和重连稳定性。
- [ ] 21. 先审核 apt-get -s upgrade，实际升级前后只读比较三段引导哈希，冷启复测。
