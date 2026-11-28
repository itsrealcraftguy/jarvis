#!/bin/bash
# taeglich 03:30: Config + Daten (ohne Schnipsel/Korpus) -> /var/backups/jarvis, 14 Tage
set -e; D=/var/backups/jarvis; mkdir -p $D; S=$(date +%F)
tar --zstd -cf $D/jarvis-$S.tar.zst --exclude=/var/lib/jarvis/snippets --exclude=/var/lib/jarvis/corpus /etc/jarvis /var/lib/jarvis /opt/jarvis/PROGRESS.md 2>/dev/null || [ $? -eq 1 ]
chmod 600 $D/jarvis-$S.tar.zst; find $D -name 'jarvis-*.tar.zst' -mtime +14 -delete; echo "backup ok $S $(du -h $D/jarvis-$S.tar.zst | cut -f1)"
