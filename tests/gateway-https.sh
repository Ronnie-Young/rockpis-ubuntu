#!/usr/bin/env bash
# Board: direct (transparent service stopped), socks, http. Independent client: lan.
set -eu
mode=${1:-}
case "$mode" in
    direct|lan) proxy=(--noproxy '*' --proxy '') ;;
    socks) proxy=(--noproxy '' --proxy socks5h://127.0.0.1:20170) ;;
    http) proxy=(--noproxy '' --proxy http://127.0.0.1:20171) ;;
    *) echo 'usage: bash gateway-https.sh direct|socks|http|lan [--http1.1|--http2]' >&2; exit 2 ;;
esac
proto=${2:---http1.1}
case "$proto" in --http1.1|--http2) ;; *) exit 2 ;; esac
umask 077
body=$(mktemp)
trap 'rm -f "$body"' EXIT
passed=0
for url in https://example.com/ https://www.kernel.org/ https://api.ipify.org/; do
    : > "$body"
    printf '\n%s %s %s\n' "$mode" "$proto" "$url"
    rc=0
    metrics=$(curl -q -4 -sS "$proto" "${proxy[@]}" --connect-timeout 8 --max-time 25 \
        -o "$body" -w '%{http_code} http=%{http_version} connect=%{http_connect} tls=%{time_appconnect} first=%{time_starttransfer} total=%{time_total} bytes=%{size_download}' \
        "$url") || rc=$?
    printf 'curl=%s %s\n' "$rc" "$metrics"
    head -c 120 "$body" | LC_ALL=C tr -cd '[:print:]\n'
    printf '\n'
    if [[ $rc == 0 && $metrics == 2??\ * && -s $body ]]; then
        if [[ $proto == --http2 && $metrics != *' http=2 '* ]]; then echo 'HTTP/2 not negotiated'; continue; fi
        passed=$((passed+1))
    else
        echo 'No complete successful HTTPS GET for this destination'
    fi
done
printf '%s/3 successful HTTPS GETs. Review each target, especially api.ipify.org.\n' "$passed"
[[ $passed -ge 2 ]]
