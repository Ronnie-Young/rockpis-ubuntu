# ROCK Pi S V1.3 · Ubuntu 26.04 ARM64

针对早期 RK3308、无板载 SD NAND 的开发板。GitHub Actions 手动交叉编译 Linux 6.18.70。保留旧版 Radxa 启动链，使用同版内核的主线板级设备树。工程开发中，尚未实机验收。

内核基于 [kernel.org](https://cdn.kernel.org/pub/linux/kernel/v6.x/) 发布的 GPL-2.0-only 源码。TSADC、热区和 10 Mbps 修复取自 [Armbian 的固定提交](https://github.com/armbian/build/tree/4af7272ebe86f27c3fb198e25fd9a3dd4285bf5d/patch/kernel/archive/rockchip64-6.18)，下载后验证 SHA256。
