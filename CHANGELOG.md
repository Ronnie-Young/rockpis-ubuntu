# 变更记录

## 未发布 · V1.3 首个候选方案

- 固定 Radxa 20210924 引导链与检查值，拆分独立 GPT、FAT 和 ext4。
- GitHub Actions 手动交叉编译 6.18.70，单独组装 26.04.1 ARM64。默认 TF 启动，实验性 SD NAND 仅作为数据设备。
- 增加 LED v4、NetworkManager、btop、公钥首启、zram、扩容、验证脚本和中文诊断说明。
- 首轮内核交叉编译通过，实机未验收。
