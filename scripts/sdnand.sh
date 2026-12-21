#!/usr/bin/env bash
set -euo pipefail
# Derive only the optional 4-wire device tree from this exact kernel's DTB.
dt=$2
cp "$1" "$dt"
node=/mmc@ff490000
pins=/pinctrl/emmc
[[ $(fdtget -t s "$dt" /aliases mmc0) == "$node" ]]
[[ $(fdtget -t s "$dt" "$node" status) == disabled ]]
read -r bus clk cmd <<<"$(fdtget -t x "$dt" "$node" pinctrl-0)"
[[ $bus == "$(fdtget -t x "$dt" "$pins/emmc-bus8" phandle)" ]]
[[ $clk == "$(fdtget -t x "$dt" "$pins/emmc-clk" phandle)" ]]
[[ $cmd == "$(fdtget -t x "$dt" "$pins/emmc-cmd" phandle)" ]]
# The kernel DTB is built with -@, so keep its existing symbol and phandle.
next=$(fdtget -t x "$dt" "$pins/emmc-bus4" phandle)
fdtput -t x "$dt" "$node" pinctrl-0 "$next" "$clk" "$cmd"
fdtput -t i "$dt" "$node" bus-width 4
fdtput -t i "$dt" "$node" max-frequency 50000000
fdtput "$dt" "$node" no-1-8-v
fdtput "$dt" "$node" disable-wp
fdtput "$dt" "$node" no-mmc
fdtput -t s "$dt" "$node" status okay
[[ $(fdtget -t i "$dt" "$node" bus-width) == 4 ]]
[[ $(fdtget -t s "$dt" /aliases mmc1) == /mmc@ff480000 ]]
