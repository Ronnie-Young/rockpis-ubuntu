#!/usr/bin/env bash
set -euo pipefail
# Run only inside work/led-test. The command, config and service calls stay here.
test -f config
test -x ./mock
sed -e 's|^tool=.*|tool=./mock|' -e 's|^manual=.*|manual=./manual|' \
    -e 's|^conf=.*|conf=./config|' ../../packages/rockpis-leds/rockpis-leds >cli
grep -Fxq 'tool=./mock' cli
grep -Fxq 'manual=./manual' cli
grep -Fxq 'conf=./config' cli
cat >systemctl <<'STUB'
#!/bin/sh
echo "$*" >>calls
STUB
chmod +x systemctl
export PATH="$PWD:$PATH"
test "$(command -v systemctl)" = "$PWD/systemctl"
expected=(io reverse blue green classic heartbeat power off)
test "$(sh cli modes | wc -l)" -eq "${#expected[@]}"
for i in "${!expected[@]}"; do
    mode=${expected[i]}
    sh cli mode "$mode"
    [[ $(sh cli mode) = "$mode" ]]
    [[ $(./mock resolve "$((i+1))") = "$mode" ]]
    [[ $(grep -c '^MODE=' config) = 1 ]]
    [[ $(tail -1 calls) = 'restart rockpis-leds.service' ]]
done
test -f manual
printf '2\n' | sh cli >menu
grep -Fx 'ROCK Pi S LED settings' menu
grep -F 'Current preset  off' menu
grep -F 'Blue writes, green reads (default)' menu
grep -F 'Saved LED preset reverse' menu
if LC_ALL=C grep -q '[^ -~]' menu; then exit 1; fi
[[ $(sh cli mode) = reverse ]]
sh cli disable
sh cli mode power
grep -Fxq 'AUTOSTART=0' config
sh cli enable
grep -Fxq 'AUTOSTART=1' config
cp config saved
cp calls before
printf '\n' | sh cli menu
printf '\n' | sh cli
for invalid in 0 9 12 '' invalid 'io/../off' $'off\nDEBUG=1'; do
    if sh cli mode "$invalid" 2>/dev/null; then exit 1; fi
done
cmp saved config
cmp before calls
echo 'POLL_MS=0' >>config
cp config bad
if sh cli mode io 2>/dev/null; then exit 1; fi
cmp bad config
cmp before calls
sed '/^MODE=/d' saved >config
[[ $(sh cli mode) = io ]]
sh cli mode blue
[[ $(sh cli mode) = blue ]]
sh cli off
[[ $(sh cli mode) = blue && ! -e manual ]]
echo 'PASS preset CLI, menu, persistence, legacy config, invalid input, enable, temporary off'
