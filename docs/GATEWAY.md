# 通用镜像的固定 IP 和局域网代理

本页适用于 v26.04-rc8。rc7 和更早的网关版请看[对应旧文档](https://github.com/Ronnie-Young/rockpis-ubuntu/blob/v26.04-rc7/docs/GATEWAY.md)。不要把旧版的服务、启动参数、转发规则或整个 `/etc` 复制进新系统。首次启动先完成 SSH 改密。

## 默认网络

有线口 `end0` 使用 NetworkManager 和 DHCP。镜像不含 v2rayA、代理核心、地理规则库、账号、节点、DNS 接管或代理专用防火墙。内核保留 nftables、TPROXY、REDIRECT、Socket 匹配、策略路由、转发和 WireGuard。出厂不自动开启转发。可在板端运行以下命令。

```bash
ip -br -4 addr show dev end0
sudo rockpis-gateway-check --expect stopped
sudo rockpis-gateway-test
```

第一条显示开发板实际地址。第二条核对内核、模块、基础服务及转发关闭状态。第三条在临时网络命名空间中主动测试 TCP/UDP TPROXY、DNS REDIRECT 和 Socket 匹配，可能加载内核模块。它不修改当前网口的地址或规则。

## 需要固定地址时

建议在上游路由器为开发板保留 DHCP 地址。也可以在板上选择同一私网的空闲地址，避开 DHCP 分配池。以下仅演示 `192.168.0.0/24` 和网关 `192.168.0.1` 的情况，不会写入公开镜像。

```bash
sudo rockpis-gateway prepare 192.168.0.110/24 192.168.0.1
```

约 5 秒后 SSH 会断开。在新地址重新登录，等待网口就绪，试配开始后 180 秒内执行以下两条。

```bash
sudo rockpis-gateway confirm
sudo rockpis-gateway-check --expect ready
```

未确认会回到 DHCP。确认仅保存 IP、前缀、网关和 DNS（例中使用主路由），不设置防火墙或转发。`ready` 只验证已保存的静态配置和实际路由。要撤销本工具设置的地址，运行 `sudo rockpis-gateway rollback`，从主路由重新查找 DHCP 地址。手工改过配置时工具会拒绝覆盖。

## 自己安装 v2rayA 并共享代理

不使用代理可跳过本节。只在可信、隔离的局域网操作。先限制其他设备访问，防止首个管理员账号被抢注。上游面板用 HTTP，端口分享可能允许其他可达设备直接使用代理。不要将这些端口映射到公网，同时检查 IPv6 入站限制。不要把节点、订阅或密码贴到公开仓库。

以下命令**只在新卡开发板的 SSH 终端**运行，下载[上游 ARM64 完整包 2.5.18](https://github.com/v2rayA/v2rayA/releases/tag/v2.5.18)。这个版本的完整包包含代理核心和规则数据，其他来源或 Lite 包可能不同。校验失败会中止。

```bash
(
    set -eu
    dir=$(mktemp -d)
    cd "$dir"
    deb=installer_debian_arm64_2.5.18.deb
    curl -q -fL --proto '=https' --proto-redir '=https' --retry 3 \
        "https://github.com/v2rayA/v2rayA/releases/download/v2.5.18/$deb" -o "$deb"
    echo "74cee6bbed16625e730740e55e7a5b1dfc9a051fb7501ffbb2fa6621ab91150e  $deb" | sha256sum -c -
    sudo dpkg -i "./$deb"
    rm -- "$deb"
    cd /
    rmdir "$dir"
    sudo systemctl enable --now v2raya
    curl -q --noproxy '*' --retry 15 --retry-connrefused --retry-delay 1 \
        --max-time 5 -fsS -o /dev/null -w 'HTTP %{http_code}\n' http://127.0.0.1:2017/
    ip -br -4 addr show dev end0
)
```

1. 在同一局域网的浏览器输入 `http://开发板实际IP:2017/`。例如当前确实是 `192.168.0.110` 时用 `http://192.168.0.110:2017/`。浏览器里的 `127.0.0.1` 指浏览器所在电脑。无需在电脑上运行脚本。
2. 立即创建管理员账号。到设置里打开**端口分享**（Port Sharing）并保存，导入自己的节点，选择节点并连接。如仍显示未运行，点击启动。仅需显式代理时保持透明代理关闭，无需修改主路由、客户端网关、IP 转发或 DNS。使用独立 DNS 时也可在面板关掉 DNS 劫持。
3. 在需要用代理的设备设置 HTTP 代理为开发板地址及端口 `20171`，或 SOCKS5 为端口 `20170`。`2017` 是管理面板。端口被手动修改时以面板为准。只在开发板执行 `sudo ss -lntp | grep -E ':(2017|20170|20171) '` 可检查监听。确认分享后，代理端口应能通过局域网访问。
4. 用客户端浏览器访问已知可用的 HTTPS 网站，核对面板的流量和预期出口。使用显式代理时只处理支持并已配置代理的流量。整网透明转发另需专门的网关、防火墙、DNS 与 IPv6 策略。**不要直接把全网网关指向这张新卡。**

若面板不可达，先用 `systemctl status v2raya --no-pager`、`sudo journalctl -u v2raya -b -n 30 --no-pager` 在板端查看。先确认服务已经开始监听，再检查 IP、访客网络隔离或已有防火墙。面板返回 HTTP 200 只能说明面板可用。停用时先撤销客户端代理设置，再在板上运行 `sudo systemctl disable --now v2raya`。卸载可运行 `sudo apt remove v2raya`。备份和保管自己的账号与节点数据，勿把配置放进镜像。

## 验证边界与回滚

Actions 先生成并校验镜像，再在独立内存文件系统内复制 ARM64 根目录。只在副本安装[固定摘要的包](../manifests/v2raya.sha256)。检查服务单元，按上游命令直接启动进程，在私有虚拟网线另一端检查面板、HTTP 和 SOCKS5 请求及随机响应。测试节点仅应答特定文档地址，不连接互联网。测试结束销毁副本，重新校验原 XZ。结果在 `minimal-verification/manual-lan.txt`。该测试使用运行器内核，不覆盖开发板真实启动、systemd 开机自启、公共出口、私人节点、UDP 或全网透明转发。

使用备用 TF 卡保留旧系统。若需回退，先恢复客户端原代理、网关和 DNS，关机后换回原卡。新旧系统的内核版本字符串相同，镜像内容不同，勿混换模块、引导文件或整套用户空间。
