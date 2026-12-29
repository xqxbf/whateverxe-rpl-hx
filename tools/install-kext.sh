#!/bin/bash
# 把构建好的 WhateverXe.kext 装进 OpenCore 的 ESP。
# 用法: sudo tools/install-kext.sh <path/to/WhateverXe.kext>
# 会先把现有 WhateverXe.kext 备份到 ~/Desktop/whateverxe-bak-<时间戳>/
set -euo pipefail

KEXT="${1:-}"
[ -n "$KEXT" ] || { echo "用法: sudo $0 <path/to/WhateverXe.kext>"; exit 1; }
KEXT="${KEXT%/}"
[ -d "$KEXT" ] || { echo "找不到目录: $KEXT"; exit 1; }
BIN="$KEXT/Contents/MacOS/WhateverXe"
[ -f "$BIN" ] || { echo "不是有效的 kext（缺 Contents/MacOS/WhateverXe）: $KEXT"; exit 1; }

TS="$(date +%Y%m%d-%H%M%S)"
BAK="$HOME/Desktop/whateverxe-bak-$TS"
MP="$(mktemp -d /tmp/ocs-esp.XXXXXX)"

# --- 找 ESP：必须是带 OpenCore 的那个（有 EFI/OC/config.plist + Kexts） ---
found=""
for d in $(diskutil list | awk '/^\/dev\/disk[0-9]+s[0-9]+/ {print $1}'); do
  mount -t msdos "$d" "$MP" 2>/dev/null || continue
  if [ -f "$MP/EFI/OC/config.plist" ] && [ -d "$MP/EFI/OC/Kexts" ]; then
    found="$d"; echo "已挂载 ESP: $d -> $MP"; break
  fi
  umount "$MP" 2>/dev/null || true
done
[ -n "$found" ] || { echo "没找到带 OpenCore 的 ESP；先确认 分区 与 EFI 目录"; rmdir "$MP" 2>/dev/null || true; exit 1; }

K="$MP/EFI/OC/Kexts"
DST="$K/WhateverXe.kext"

# --- 备份 ---
mkdir -p "$BAK"
if [ -d "$DST" ]; then
  cp -R "$DST" "$BAK/WhateverXe.kext"
  shasum -a 256 "$BAK/WhateverXe.kext/Contents/MacOS/WhateverXe" > "$BAK/backup.sha256" 2>/dev/null || true
  echo "已备份原 kext -> $BAK"
else
  echo "ESP 上原本没有 WhateverXe.kext，跳过备份"
fi

# --- 安装 ---
rm -rf "$DST"
cp -R "$KEXT" "$DST"
sync
echo "--- 已安装 ---"
shasum -a 256 "$DST/Contents/MacOS/WhateverXe"
echo "源文件 hash:"
shasum -a 256 "$BIN"

echo "--- boot-args ---"
/usr/libexec/PlistBuddy -c "Print :NVRAM:Add:7C436110-AB2A-4BBB-A880-FE41995C9F82:boot-args" \
  "$MP/EFI/OC/config.plist" 2>/dev/null || echo "(读不到 boot-args)"

echo
echo "回滚: sudo cp -R \"$BAK/WhateverXe.kext\" \"<ESP>/EFI/OC/Kexts/\""
