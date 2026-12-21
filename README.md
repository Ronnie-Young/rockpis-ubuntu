# ROCK Pi S V1.3 · Ubuntu 26.04 LTS Minimal

面向早期 Radxa ROCK Pi S、RK3308、256/512 MiB、TF 卡启动。默认不探测未焊接的 SD NAND。只提供 ARM64 命令行系统。内核来自 Linux 6.18.70，早期引导来自 Radxa 2021-09-24 的非 v20 Focal 镜像，用户空间来自 Ubuntu Base 26.04.1 和 Canonical 签名的 ARM64 软件源。

板主确认可用的 [Radxa 下载页](https://wiki.radxa.com/RockpiS/downloads)上，Ubuntu Bionic 链接实际为 Focal。已比对该页 Debian Buster 和 Ubuntu 的两份原件，发现它们的三段引导、内核和板级 DTB 均相同。

**验收状态**　[首轮云端内核构建](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50705863124)和[首个 TF 完整镜像](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/runs/50715331164)均已通过对应构建与静态检查。首版启动早期 fsck 限制及后续补充见[测试报告](docs/TEST_REPORT.md)。每版以该次 `image` 任务和 `reports/RESULT.txt` 为准。等待 V1.3 实机测试。请保留可用旧卡，用另一张卡测试。

## 获取和使用

1. 进入 [Actions → ROCK Pi S V1.3](https://github.com/Ronnie-Young/rockpis-ubuntu/actions/workflows/build.yml)，点击 **Run workflow**，选 main，默认两个选项都不勾。推送和 PR 都不会触发构建。
2. `kernel` 在 x86_64 交叉编译或恢复同一配置的缓存。`image` 在 ARM64 上安装用户空间，生成磁盘文件并回读校验。只勾选 `kernel_only` 会跳过打包。板载存储选项只对完整镜像有效。
3. 在这次运行页面底部的 **Artifacts** 下载 `rockpis-v13-ubuntu-26.04-arm64-minimal-tf` 和 `reports`。解开外层 ZIP。前者包含 `.img.xz`、SHA256 与独立的 LED 包。内核包 `linux-arm64` 不能直接烧录。镜像和报告保留 14 天，内核产物保留 7 天。没有自动发布 Release。
4. **烧录前设置密码或公钥。** 下面会提示输入自己选择的密码。也可使用 `--generate-password` 生成本地 0600 登录文件，或传入公钥路径。见[烧录说明](docs/FLASHING.md)。不要提交凭据、诊断包或个人镜像。

```bash
python3 scripts/personalize.py rockpis-v13-ubuntu-26.04-arm64-minimal.img.xz --password
```

选择生成的 `*-local.img.xz` 用 balenaEtcher 烧入备用 TF 卡。插好网线启动，查找 DHCP 主机 rockpis，执行 `ssh rock@设备地址`。没有通用密码。首次登录后请阅读 [初始化和权限](docs/FIRST_BOOT.md)。

## 文档

| 需要查什么 | 文档 |
|---|---|
| 板型、引脚、可选板载存储 | [硬件](docs/HARDWARE.md) |
| 原始镜像拆解、哈希、加载地址 | [启动链](docs/BOOT_ANALYSIS.md) · [清单](manifests/stock.json) |
| Armbian 差异、启动故障排序 | [兼容性](docs/COMPATIBILITY.md) |
| 单步构建与重现 | [构建](docs/BUILD.md) · [来源](manifests/SOURCES.md) |
| 网络和 LED | [网络](docs/NETWORK.md) · [读写分灯](docs/LED_CONTROL.md) |
| 诊断与实机验收 | [故障定位](docs/TROUBLESHOOTING.md) · [测试报告](docs/TEST_REPORT.md) |
| 版本记录 | [变更](CHANGELOG.md) |

上游内核、固件和 Ubuntu 软件包各自遵循其许可证。仓库不存放原厂镜像或 rkbin 二进制文件。重新分发成品前应核对各项再分发条件和对应源码义务。
