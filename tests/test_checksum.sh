#!/bin/sh
# install.sh has to refuse a package that does not match SHA256SUMS.
set -eu
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "${tmp:?}"' EXIT
MESHMIND_SO_FUNCOES=1
. ./install.sh
printf 'package' > "$tmp/p.tar.gz"
if command -v sha256sum >/dev/null 2>&1; then sum="$(sha256sum "$tmp/p.tar.gz")"; else sum="$(shasum -a 256 "$tmp/p.tar.gz")"; fi
echo "${sum%% *}  meshmind-skills.tar.gz" > "$tmp/SHA256SUMS"
conferir_hash "$tmp/p.tar.gz" "$tmp/SHA256SUMS" || { echo "FAIL: refused a good package"; exit 1; }
printf 'x' >> "$tmp/p.tar.gz"
if conferir_hash "$tmp/p.tar.gz" "$tmp/SHA256SUMS" 2>/dev/null; then echo "FAIL: accepted a changed package"; exit 1; fi
: > "$tmp/SHA256SUMS"
if conferir_hash "$tmp/p.tar.gz" "$tmp/SHA256SUMS" 2>/dev/null; then echo "FAIL: accepted without a hash"; exit 1; fi
echo "checksum: ok"
