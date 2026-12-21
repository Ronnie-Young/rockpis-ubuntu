#!/usr/bin/env bash
set -euo pipefail
# Never pass the final filename to curl until its content has been verified.
dest=$1 hash=$2 url=$3
mkdir -p "$(dirname "$dest")"
check() { printf '%s  %s\n' "$hash" "$1" | sha256sum --check --status; }
if [[ -f $dest ]] && check "$dest"; then exit 0; fi
for attempt in 1 2; do
    if curl --proto '=https' --proto-redir '=https' --location --fail --retry 3 --connect-timeout 25 --max-time 1200 \
        --silent --show-error -H 'Accept: application/octet-stream' -C - -o "$dest.part" "$url" && check "$dest.part"; then
        mv "$dest.part" "$dest"
        echo "sha256 OK $dest"
        exit 0
    fi
    if ((attempt == 1)); then rm -f -- "$dest.part"; fi
done
echo "Could not verify $dest" >&2
exit 1
