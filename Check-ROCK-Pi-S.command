#!/bin/bash
# macOS Bash 3.2 and later. No password handling and no board-side installation.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
probe="$here/scripts/check-rockpis.py"
interactive=0
full=''
finish() {
    if [ "$interactive" = 1 ]; then
        read -r -p "按回车结束 " _ || true
    fi
    exit "$1"
}
if [ "$#" -eq 0 ]; then interactive=1; fi
if [ "${1:-}" = '--full' ]; then full=--full; shift; fi
if [ "$#" -gt 1 ] || [ "${1:-}" = '--help' ]; then
    echo 'Usage  ./Check-ROCK-Pi-S.command [--full] [board IPv4]'
    exit 2
fi
if [ ! -f "$probe" ] || [ -L "$probe" ]; then
    echo '请从项目根目录启动，保留同一项目下的 scripts/check-rockpis.py。' >&2
    finish 3
fi
echo 'ROCK Pi S V1.3 · Ubuntu 26.04 rc2'
echo '请先完成 rock 用户首次登录改密。SSH 会检查主机密钥，sudo 使用改好的密码。'
address=${1:-}
if [ -z "$address" ]; then
    read -r -p '输入路由器显示的开发板 IPv4 地址 > ' address || finish 3
fi
valid_address() {
    local octet
    local -a octets
    [[ $1 =~ ^[0-9]{1,3}([.][0-9]{1,3}){3}$ ]] || return 1
    IFS=. read -r -a octets <<<"$1"
    for octet in "${octets[@]}"; do
        [[ $octet = 0 || $octet != 0* ]] && (( 10#$octet <= 255 )) || return 1
    done
    (( octets[0] > 0 && octets[0] < 224 && octets[0] != 127 ))
}
if ! valid_address "$address"; then
    echo '请输入有效的开发板 IPv4 地址，不带用户名、端口或协议。' >&2
    finish 3
fi
if [ "$interactive" = 1 ]; then
    echo '回车执行只读检查，只连接开发板。'
    echo '输入 2 额外访问 Ubuntu 官方源，向已验证的新卡写入并回读 1 MiB 匿名临时文件。请观察双灯。'
    read -r -p '选择 [回车/2] > ' reply || finish 3
    case "$reply" in
        2) full=--full ;;
        '') ;;
        *) echo '已取消。'; finish 3 ;;
    esac
fi
output="$HOME/Downloads/rockpi/reports"
mkdir -p "$output"
folder=$(mktemp -d "$output/rc2-$(date +%Y%m%d-%H%M%S)-XXXXXXXX")
report="$folder/report.txt"
payload=$(gzip -c < "$probe" | base64 | tr -d '\r\n')
[[ -n $payload && $payload =~ ^[a-zA-Z0-9+/=]+$ ]] || finish 3
# Only fixed arguments and a Base64 payload enter the remote command. Keep the
# SSH pseudo-TTY for sudo's /dev/tty. Python reads the probe from a separate pipe.
remote="printf '%s' '$payload' | /usr/bin/base64 -d | /usr/bin/gzip -dc | sudo /usr/bin/python3 -I -B -u - $full"
# A private FIFO keeps password prompts visible even when they have no newline.
# Save only the marked test output, never the terminal transcript.
pipe="$folder/.stream"
mkfifo -m 600 "$pipe"
trap 'unlink "$pipe" 2>/dev/null || true' EXIT
LC_ALL=C tr -d '\r' < "$pipe" |
    LC_ALL=C sed -n '/^=== ROCKPIS CHECK BEGIN ===$/,/^=== ROCKPIS CHECK END ===$/p' > "$report" &
reader=$!
set +e
ssh -tt -F /dev/null -x -a -o StrictHostKeyChecking=ask -o ConnectTimeout=12 \
    -o ServerAliveInterval=10 -o ServerAliveCountMax=3 -o ClearAllForwardings=yes \
    "rock@$address" "$remote" |
    tee "$pipe"
codes=("${PIPESTATUS[@]}")
wait "$reader"
saved=$?
set -e
if [ "${codes[1]}" -ne 0 ] || [ "$saved" -ne 0 ] ||
   ! grep -Fxq '=== ROCKPIS CHECK END ===' "$report"; then
    echo '未取得完整报告。请核对 IP、SSH 主机指纹、首次改密和 sudo。连接不上时请查看 docs/TROUBLESHOOTING.md。' >&2
    if [ -s "$report" ]; then echo "不完整报告  $report"; fi
    finish 3
fi
echo "本机报告  $report"
finish "${codes[0]}"
