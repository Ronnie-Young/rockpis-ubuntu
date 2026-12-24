# ROCK Pi S V1.3 单网口 IPv4 网关 GW2

## 先读这里

硬件基线是早期 RK3308、约 485 MiB 可见内存的 V1.3。rc3（8c0e69b）有实机启动记录，开发起点 748e91c 修正了板端验收。GW2 使用 Ubuntu Base 26.04.1 ARM64 和 6.18.70-rockpis-v13-gw2。内核、模块和 initramfs 必须成套使用。GW2 冷启动、代理出站和负载下的内存表现仍待实机确认。

使用备用 TF 卡。原卡保持离线、原样可启动。不要把同一 UUID 的两个副本接到同一系统。镜像保留原厂三段引导、DTS、板级补丁、网络驱动、NetworkManager、SSH 首次改密、zram 和蓝写绿读。新版调整了 [FAT 容量和根分区起点](BOOT_ANALYSIS.md)，请勿在旧卡上移动分区。初始 DHCP，配置目录为空，网关、v2rayA 和备用 DNS 均未启用。先在隔离可信网络使用 `rock / rock` 完成强制改密，勿将管理端口映射到公网。

### 构建和证据

在含本文件的提交上手动运行 `.github/workflows/build.yml`，选择 `kernel_only=false`、`sdnand=false`、`led_mode=io`，发布标签留空。Linux 构建机可使用 `sudo env LED_MODE=io SDNAND=0 ./build.sh all`，x86_64 主机需支持带 F 标志的 ARM64 binfmt。开发板与下载镜像的电脑都不承担编译。

- 只将 `rockpis-v13-ubuntu-26.04.1-arm64-gateway-gw2.img.xz` 交给 balenaEtcher。SHA256 见成功运行摘要以及 `gateway-gw2-verification` 中的同名 `.sha256`。把两个文件放到同目录，用 `sha256sum -c rockpis-v13-ubuntu-26.04.1-arm64-gateway-gw2.img.xz.sha256` 核验。
- 验证包内 `source-commit.txt` 标记源码版本。`baseline.txt` 记录同工具链重建 rc3 和 GW1 的步骤。`config.rc3` 是重建的 rc3 配置，`config.gw1` 是 GW1 原件，`config.gw1.rebuilt` 是重建结果。`gw1-config-compare.txt` 记录基线比较。`config`、`config.diff`、`config.rc3-to-gw2.diff` 分别保存 GW2 配置及其相对 GW1、rc3 的差异。`gateway.runtime.required` 对应板端完整检查清单。另附补丁、DTB、模块与软件包记录、网关和驱动验证报告。`runner-netns.txt` 仅记录 CI 宿主内核探测，板上仍需复测。
- 采用 [Linux 6.18.70 Netfilter Kconfig](https://github.com/gregkh/linux/blob/v6.18.70/net/netfilter/Kconfig)。在基线 olddefconfig 后合并 `configs/gateway.config`，再次 olddefconfig，逐项断言片段、`gateway.required` 和原 96 项板级要求。NF_TABLES_INET 选择 IPv4/6 表，NFT_SOCKET 与 NFT_TPROXY 选择两族内核实现，NFT_REDIR 选择 NF_NAT_REDIRECT。FIB、CT mark、socket、NAT、拒绝、限速、conntrack netlink、xt 兼容模块与 TUN 按需加载。核验 depmod、nft 自动加载别名、模块依赖和 ext4 文件。根盘启动无需这些模块，保留原精简 initramfs。
- [2.5.18 发行包](https://github.com/v2rayA/v2rayA/releases/tag/v2.5.18) 的安装包与校验文本都固定在 `manifests/v2raya.sha256`。安装包内有 v2raya、v2raya_core 及 geoip/geosite 数据。启动前核对 `v2raya --version`、`v2raya_core version`，两者均应为 2.5.18。未安装桌面、Docker、btop 或私人节点。后续升级需重新核对启动参数、规则、数据和回滚条件。

## 板端启用顺序

### 1. 冷启动与基准

以下命令在已登录的板端执行。只读检查不访问代理节点，不输出订阅或账户。单独的网络测试会按需加载内核模块，在两个临时网络命名空间中建立 veth，使用文档测试地址，进程结束时释放网络资源。无需拔掉网线。

```bash
sudo rockpis-check
sudo rockpis-gateway-check --expect stopped
sudo rockpis-gateway-test
sudo set-leds status
nmcli -f GENERAL.CONNECTION,GENERAL.CON-UUID,GENERAL.HWADDR,IP4 device show end0
timedatectl
free -m
```

确认双灯模式 io、四核、GPT 扩容、SSH 和 NTP。时间错误可能导致 TLS 失败。网络测试应打印 TCP、UDP 各自的 TPROXY 和端口 53 REDIRECT 结果，以及独立的 `PASS socket match counter`。测试使用固定探测载荷，真实 DNS 解析需要另验。

### 2. 保留主路由 DHCP，只改开发板

只需固定管理地址时，可在主路由为本卡当前的有线 MAC 保留 DHCP 地址，无需启用网关。下文适用于计划让开发板承担网关的情况。**确认静态地址会同时打开 IPv4 转发和防火墙。** 请从同一 IPv4 子网经板载有线网口操作，确认后新建的 SSH 连接将受此限制。先保持其他客户端的网关和 DNS 不变。

先检查连接配置。这一步只查询 NetworkManager，不修改地址或启动服务。

```bash
sudo rockpis-gateway check-profile
```

原始 rc4 镜像中的工具没有这个子命令，可能在 `prepare` 阶段误报“存在其他有线配置”。[NetworkManager 的连接列表](https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/nmcli.html)包括未激活的配置。镜像为 USB Gadget 预装的 `usb0` 配置也属于以太网。保留该配置，更新板端 `/usr/sbin/rockpis-gateway` 即可，无需替换内核、模块或设备树。

修订版要求 `end0` 使用原有 Ethernet UUID 和 stable MAC。只额外允许一条未激活、名称为 `ROCK Pi S USB gadget`、绑定 `usb0` 且 IPv4 和 IPv6 均为 `link-local` 和 `never-default=yes` 的配置。其他有线配置仍会触发保护。如检查失败，在板端运行 `sudo nmcli -f NAME,UUID,TYPE,DEVICE connection show` 核对。不要删除当前 SSH 使用的连接。

以下为示例。把 `BOARD` 换成已从 DHCP 池排除的板端 IPv4 地址，`PREFIX` 换成本网络的前缀长度，`ROUTER` 换成当前 DHCP 网关。确认主路由能提供 DNS 服务。请先核对已有租约和静态设备，ARP 探测不能排除离线设备占用。

```bash
BOARD=10.4.0.2
PREFIX=24
ROUTER=10.4.0.1
sudo rockpis-gateway prepare "$BOARD/$PREFIX" "$ROUTER"
```

5 秒后临时切换 end0。从新地址重新 SSH 登录，在启动试配起 180 秒内执行确认。两个阶段的检查含义不同。`--expect stopped` 用于检查代理停用，允许尚在 DHCP 阶段。rc7 新增的 `--expect ready` 还要求已经保存静态配置、启用网关保护及 IPv4 转发，适合在启动 v2rayA 之前使用。

```bash
sudo rockpis-gateway confirm && sudo rockpis-gateway-check --expect ready
```

[NetworkManager 的设备修改](https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/nmcli.html) 只改变当前连接的运行参数。看到 `proto static` 时，持久化可能还未完成。rc7 保留 IPv4 地址冲突检测，试配只应用一次，随后用 15 秒窗口复查唯一地址和默认网关，再复核连接身份。确认时会再次核验并探测上游。不要手工创建 `.applied`、停回退计时器或单独强制开启转发。

确认未通过时，请保持客户端使用主路由。超时或确认前重启会恢复原 DHCP 连接，SSH 可能中断。重新查询主路由的租约并登录。可查 `sudo journalctl -b -u rockpis-address-trial.service -u rockpis-dhcp-rollback.service --no-pager`。即使临时服务没有留下日志，rc7 也会将试配过程中捕获的错误阶段保存在 `/run/rockpis-gateway.trial-error`，下次试配或重启时清除。`sudo rockpis-gateway-check` 会打印这条记录。若持久化已经完成但防护服务启动失败，另查 `sudo journalctl -b -u rockpis-gateway.service --no-pager`。

确认后只修改这个 UUID 的 IPv4 属性，静态参数保存在本机 `/etc/rockpis-gateway/lan`。重新执行同一配置不会叠加连接。唯一 IPv4 默认路由经 end0 到上游，板端原始解析器使用主路由。不要让主路由再把上游 DNS 指回开发板。先保持其他客户端使用原网关，最后只选一台测试机。

`rockpis-gateway.service` 等 NetworkManager 地址和默认路由就绪，原子安装独立的 `inet rockpis_guard`，随后依次执行以下键。网卡重连、代理服务重启和透明代理钩子会重新应用。顺序依据 [内核 IP sysctl 说明](https://docs.kernel.org/networking/ip-sysctl.html)，不全局关闭 rp_filter。

```text
net.ipv4.ip_forward=1
net.ipv4.conf.all.send_redirects=0
net.ipv4.conf.default.send_redirects=0
net.ipv4.conf.end0.send_redirects=0
net.ipv4.conf.end0.forwarding=1
```

若值变化，检查 `systemd-analyze cat-config sysctl.d`、`journalctl -b -u NetworkManager -u rockpis-gateway -u v2raya` 和 `sysctl net.ipv4.conf.{all,end0}.rp_filter`。先用 `ip -4 route get 客户端IP` 和两侧抓包确认回程。只有确诊严格反向路径丢包后才评估单接口修改，保留原值和复测记录。

防护仅在确认后生效。SSH 允许来自 end0 的该 IPv4 LAN，保留已有连接与必要的控制报文。面板只在回环，显式代理、内部透明端口、DNS 模块端口不接受 LAN 直接新连接。仅 LAN 的查询可到达板端 DNS。转发默认丢弃，保留同口进出的 ICMP echo 诊断，未被核心接管的 TCP/UDP 不直通。正常 DIRECT 由核心建立出站连接。代理停掉后，测试机经此地址的公网 TCP/UDP 和 DNS 应失败，板端自身仍有上游直连。同一二层 LAN、客户端 IPv6、其他网关或应用自带隧道可能绕过本机，不提供整个网络的防泄漏保证。

### 3. 先验证直连和物理路径

保持 v2rayA 停止。板端运行 `/usr/lib/rockpis/gateway/https direct`。从单台独立测试机把 IPv4 默认网关设为板端地址，保留主路由 DHCP 服务。记录原配置。在客户端先 ping 开发板、主路由和一个允许 ICMP 的已知外部 IPv4 地址。板端同时运行下面命令，替换 CLIENT。应见请求由 end0 进入并转出，转发计数增加。主路由和客户端同网段时，返回包可能由主路由直接交给客户端，在客户端也应抓包核实。此时没有做整网 SNAT。

```bash
CLIENT=10.4.0.20
ip -4 route get "$CLIENT"
sudo nft list chain inet rockpis_guard transit
sudo timeout 20 tcpdump -ni end0 -q -s 80 "icmp and host $CLIENT"
```

### 4. 私有备份恢复，或新建配置

不需要恢复时，直接进入第 5 步。已有备份始终只放在你自己的设备。优先使用停服制作的完整备份及独立保存的 SHA256。下列工具接受 tar、tar.gz、tar.xz 等 tarfile 支持的格式。不要用公开仓库存储或转发备份。

1. 在板端普通用户下，用 `sha256sum 备份文件` 对照原始摘要。先用 `tar -tf 备份文件` 在本机查看目录，找到实际的 `v2raya.db` 成员。核对可用空间，解包、SQLite 合并及新旧两套数据都需要空间。
2. 用普通用户运行下面的工具，替换参数。它会再次验摘要，拒绝不安全路径，只读取 inventory 中的路径、内核和软件包清单及指定数据库、同目录 WAL，限制 256 MiB。候选数据库经 SQLite 检查合并，不直接写系统目录。旧版 bolt.db、缺 WAL 的在线拷贝、非一致性快照和跨版本数据库请停止自动恢复。单个 quick_check 无法证明数据是最新的。

```bash
/usr/lib/rockpis/gateway/extract-backup "$ARCHIVE" "$EXPECTED_SHA256" "$DB_MEMBER"
```

3. 把输出目录填入 `STAGE`，仅在本机查看 `inventory-config-path.txt` 及包清单。核对原配置路径与选取的数据库属于同一实例，旧版服务和核心均为 2.5.18。若无版本记录，回原卡只读确认。`inventory-kernel.config` 仅用于比对。先将测试客户端恢复到主路由，再停服。以下代码在板端同一终端内执行，`STAGE` 必须已设置。

```bash
(
    set -eu
    test -s "${STAGE:?}/candidate.db"
    sudo systemctl stop rockpis-dns.service v2raya.service
    sudo rockpis-gateway-check --expect stopped
    SAVE=$(sudo mktemp -d /var/backups/v2raya.XXXXXXXX)
    echo "Rollback directory $SAVE"
    sudo cp -a /etc/v2raya "$SAVE/original"
    sudo install -d -m700 -o root -g root /etc/v2raya
    for f in v2raya.db v2raya.db-wal v2raya.db-shm v2raya.db-journal; do
        if sudo test -e "/etc/v2raya/$f"; then sudo mv "/etc/v2raya/$f" "$SAVE/$f"; fi
    done
    sudo install -m600 -o root -g root "$STAGE/candidate.db" /etc/v2raya/v2raya.db
    sudo stat -c '%U %G %a %n' /etc/v2raya /etc/v2raya/v2raya.db
)
```

4. 保存打印的回滚目录。只逐个恢复确认需要的自有证书、规则或路径引用，按需合并参数，不执行备份里的钩子。保留 systemd 覆盖文件及面板地址限制，本版明确清空上游 EnvironmentFile。不得整体覆盖 /etc、/boot、NetworkManager、机器身份、旧内核模块、sysctl 或动态规则。LED 用 `sudo set-leds` 重新选 io。确认恢复有效后妥善离线保存或清理含敏感数据的临时目录。不要将私有文件、截图或完整代理日志贴到公开工单。

### 5. 初始化本机面板并单独验证显式代理

```bash
sudo systemctl start v2raya
sudo systemctl status v2raya --no-pager
sudo ss -lntup | grep -E ':(2017|20170|20171|52345|52353|53)\b'
```

在可信管理终端用 SSH 本地转发 `ssh -N -L 127.0.0.1:12017:127.0.0.1:2017 rock@板端IPv4`，浏览器访问 `http://127.0.0.1:12017`。这是手动管理连接，板端启动与验收不依赖电脑脚本。先完成账户注册或检查恢复的账户，确认没有未知节点或脚本。核对 VMess、WS 路径、Host、TLS SNI、证书校验、时间与 RoutingA。仅在本机配置凭据。先关闭透明模式，只开启已配置的核心和本机显式代理，分别运行以下测试。

```bash
/usr/lib/rockpis/gateway/https socks
/usr/lib/rockpis/gateway/https http
curl --version
/usr/lib/rockpis/gateway/https socks --http2
/usr/lib/rockpis/gateway/https http --http2
```

默认用 HTTP/1.1。只有 curl 支持 HTTP2 才作第二组测试。脚本分别通过 SOCKS5 主机名解析端口 20170、HTTP 20171 或无显式代理访问 example.com、www.kernel.org 和 api.ipify.org。逐项记录 GET 最终状态码、HTTP 版本、CONNECT 状态、握手与首字节耗时、总耗时、响应字节数及正文开头。至少两个独立目标 2xx 且正文非空才返回整体成功。ipify 会显示出口地址，保留在私有终端。CONNECT 200、TLS 握手、节点延迟均不能替代 GET 响应。

若 ipify 仍失败，分别对照另外两个站点与原网络直连。查看 `sudo journalctl -b -u v2raya --since '5 minutes ago'`，检查节点连通、证书与 SNI、WS、上游响应和规则分流。区分 DNS 错误、TCP 建连、TLS 失败、握手后 GET 超时和 HTTP/2 协商。先换已知正常的授权节点交叉验证，必要时分析重传、ICMP 与路径 MTU 证据。不要关闭 TLS 校验或盲改 MTU。内核功能测试通过不能解释该历史出站异常。

### 6. 开启原生接管后，再切换测试客户端 DNS

在面板核对透明代理类型 TPROXY、允许 LAN、IP 转发、DNS 劫持、RoutingA 及启动状态。恢复出来的配置可能关闭这些选项。保持内部端口 52345 和 52353。先检查 SSH 和 LAN 管理可达。RoutingA 的代理出站和 DIRECT 各选一个可访问目标，避免把核心、节点解析或本机网关再指回自身。不要另启一套防火墙代理脚本或 nftables.service。核实面板未对外开放后按需开机启动。

```bash
sudo systemctl enable v2raya
sudo rockpis-gateway-check --expect tproxy
sudo nft list ruleset
ip -4 rule show
ip -4 route show table all
sudo nft list table inet v2raya
sudo nft list table inet rockpis_guard
sudo ss -lntup
```

按 [2.5.18 的 TPROXY 实现](https://github.com/v2rayA/v2rayA/blob/v2.5.18/service/kernel/iptables/tproxy.go) 检查核心 0x80 旁路标志、ct mark、fib 判断、0x40/0xc0 策略规则和相同表的 local default dev lo。这个版本源码采用表 100，检查程序从实际规则解析表号。启动前检查占用，不预写表或策略。由 v2rayA 创建和清理 `inet v2raya`、DNS 表和策略。原生 nft 明确打开，iptables 与 ip6tables 选择 nft 后端兼容探测及清理。不要同时运行 legacy。REDIRECT 只作为 TCP 对照，TUN 需要单独验证路由、接口和防护，切换前先检查旧规则已清除。参见 [内核 TPROXY 说明](https://docs.kernel.org/6.18/networking/tproxy.html)。

[原生 DNS 规则](https://github.com/v2rayA/v2rayA/blob/v2.5.18/service/kernel/iptables/dns_tproxy_rules.go) 在一般本地地址判断前标记 53，跳过普通 TPROXY，再由 prerouting NAT 重定向 52353。默认 DNS 监听取决于允许 LAN 和转发。单看 127.2.0.17 或 52353 无法证明端到端可用。[上游解析器处理](https://github.com/v2rayA/v2rayA/blob/v2.5.18/service/kernel/v2ray/dnsHijack.go) 会尝试替换 resolv.conf。服务包装在独立挂载空间和临时 /etc 视图运行，配置目录持久化，系统存根与 resolved 运行目录保持隔离。板上用 `readlink /etc/resolv.conf` 检查仍是 `/run/systemd/resolve/stub-resolv.conf`。

在独立测试机上把 IPv4 网关和唯一 DNS 都改为板端 IPv4，关闭显式代理、浏览器安全 DNS、备用 DNS 和其他网络。不要先替换全网 DHCP。记录原设置，确认路由指向板端。以下均在测试机执行，`BOARD` 替换成实际 IP。将验证包里的 `gateway-https.sh` 复制到这台独立测试机即可。不要复制账户数据。

```bash
ip -4 route get 1.1.1.1
dig +time=3 +tries=1 @"$BOARD" example.com A
dig +tcp +time=3 +tries=1 @"$BOARD" www.kernel.org A
bash gateway-https.sh lan
ip -6 route show default
curl -q -6 --noproxy '*' --max-time 10 https://example.com/
```

两种 DNS 应返回 NOERROR 和有效答案，SERVER 为板端 53。板端同时执行 `sudo timeout 30 tcpdump -ni end0 -q -s 80 "host $CLIENT and port 53"`，对比 `sudo nft list table inet rockpis_guard` 的 dns_udp_in、dns_tcp_in、dns_redirect 或 dns_local 增量。检查路由器管理页、同网段另一台主机及板端 SSH。对照客户端实际响应、代理日志和 proxy_tcp、proxy_udp 计数确认分流。重复连接要用新五元组。若客户端 IPv6 仍可达，可能绕过本机。只在测试机暂时关闭 IPv6 或另行部署 IPv6 路由策略，勿据此声称已接管双栈。

普通 DNS 不能替代 UDP 代理验证。使用自己控制的测试服务器，服务端 `iperf3 -s`，在独立客户端执行 `iperf3 -4 -c "$TEST_SERVER" -t 8` 和 `iperf3 -4 -c "$TEST_SERVER" -u -b 512K -t 8`。测试服务器应为已授权且与本地不同网段的 IPv4 目标，分别选代理与 DIRECT 路由。核对服务端源地址、接收字节、UDP 丢包及板端计数。iperf3 无需安装到板上。节点或上游不支持 UDP 时单列失败。

### 7. 原生 53 未覆盖时的备用模式

先检查实际 dport 53、redirect、监听和计数。若原生方案失败，在管理页切换 DNS 为 **service**，关闭 DNS 劫持，明确设为 `127.0.0.1:52353`。上游必须为独立端点，不能指回本机、板端 LAN IP 或使用指回本机的主路由。确认 53 没有被其他服务占用、原生 redirect 已清除，并在板端先测通上下游。

```bash
dig @127.0.0.1 -p 52353 example.com
dig +tcp @127.0.0.1 -p 52353 example.com
sudo nft list ruleset
sudo ss -lntup
sudo systemctl enable --now rockpis-dns
sudo rockpis-gateway-check --expect tproxy
```

备用 dnsmasq 仅绑定板端 LAN IP 的 TCP/UDP 53，不加载其他配置，不读系统解析文件，无 DHCP 地址池、缓存和备用解析器。它只转发到本地 52353。若监听冲突，保持停用并查因。重做客户端两种查询。切回原生前执行 `sudo systemctl disable --now rockpis-dns`。不要同时启用两套 DNS 接管。

### 8. 停服、重启与回滚

1. 仅保留测试客户端。执行 `sudo systemctl stop v2raya`、`sudo rockpis-gateway-check --expect stopped`。确认代理表、策略路由和监听消失，守卫仍在。客户端用未缓存域名重测 TCP/UDP DNS 和无代理 GET，应该失败。若能访问，先找 IPv6、显式代理、DoH、备用 DNS 或其他默认路由。禁止清空整个规则集。
2. `sudo systemctl start v2raya`。如使用备用 DNS，检查并按需启动 `rockpis-dns`。面板确认核心运行，等待规则就绪。连续两次 `sudo systemctl restart v2raya`，每次运行 `sudo rockpis-gateway-check --expect tproxy`，对照规则和计数，不能出现重复路由或重复 hook。拔插网线和重启后复测。完成 3 次冷启动、5 次重启和 24 小时负载测试，检查 `free -m`、`zramctl`、`systemctl --failed`、`journalctl -k -b`，观察 OOM、温度、蓝写绿读和空闲熄灯。
3. 先让所有测试客户端恢复原网关和 DNS。仅撤销网关配置时，在板端执行 `sudo rockpis-gateway rollback`，会停用代理和专属服务，确认动态规则清除，恢复原 DHCP 模式。保留私有数据库，重新从主路由查地址。若发现残留会停止操作，请核对日志与原规则。
4. 恢复数据库时，停用 v2raya 和备用 DNS，保留失败状态副本。确认 `SAVE` 指向先前保存的正确目录，执行 `sudo test -d "$SAVE/original" && sudo mv /etc/v2raya "$SAVE/failed" && sudo cp -a "$SAVE/original" /etc/v2raya`。检查权限，再按第 5 步启动。回滚前确认 `failed` 不存在。
5. 镜像回滚时关机断电，换回未修改的 rc3 卡，检查静态租约与 MAC，再恢复客户端。原 FAT 的 boot.scr 固定加载 /Image、/initrd.img 和 DTB，缺少事务式 A/B 切换、启动计数回退和已验证的内核升级器。在线替换多个文件存在断电失配风险。单换内核和模块也不会加入用户空间工具。此次不交付原卡就地升级包。需要保留业务数据时保留原卡，使用新卡选择性迁移，避免复制机器身份和引导文件。
