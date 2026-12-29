#!/bin/bash
# 备份 OpenCore 所在 ESP 的 EFI/OC 到桌面。改任何驱动/配置之前跑一次。
# 用法: sudo tools/backup-esp.sh [目标目录]
set -euo pipefail

TS="$(date +%Y%m%d-%H%M%S)"
OUT="${1:-$HOME/Desktop/OC-backup-$TS}"
MP="$(mktemp -d /tmp/ocs-esp.XXXXXX)"

found=""
for d in $(diskutil list | awk '/^\/dev\/disk[0-9]+s[0-9]+/ {print $1}'); do
  mount -t msdos "$d" "$MP" 2>/dev/null || continue
  if [ -f "$MP/EFI/OC/config.plist" ] && [ -d "$MP/EFI/OC/Kexts" ]; then
    found="$d"; echo "已挂载 ESP: $d -> $MP"; break
  fi
  umount "$MP" 2>/dev/null || true
done
[ -n "$found" ] || { echo "没找到带 OpenCore 的 ESP"; rmdir "$MP" 2>/dev/null || true; exit 1; }

mkdir -p "$OUT"
cp -R "$MP/EFI/OC" "$OUT/OC"

# kext 清单 + 关键文件校验值，便于日后核对"备份的是不是这一版"
ls -1 "$OUT/OC/Kexts" > "$OUT/kexts.txt" 2>/dev/null || true
( cd "$OUT" && find OC -type f -name WhateverXe -o -type f -name config.plist \
    | while read -r f; do shasum -a 256 "$f"; done > key.sha256 )

echo "已备份 -> $OUT"
echo "  OC 体积: $(du -sh "$OUT/OC" | awk '{print $1}')"
echo "  kext 数量: $(wc -l < "$OUT/kexts.txt" 2>/dev/null || echo '?')"
