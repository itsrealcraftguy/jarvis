#!/bin/bash
# taeglich 03:30: Config + Daten + Code mit Git-Verlauf (ohne Schnipsel/Korpus/venv) -> /var/backups/jarvis, 14 Tage; latest.tar.zst holt der PC ab (zweiter Ort)
set -e; D=/var/backups/jarvis; mkdir -p $D; S=$(date +%F)
tar --zstd -cf $D/jarvis-$S.tar.zst --exclude=/var/lib/jarvis/snippets --exclude=/var/lib/jarvis/corpus --exclude=/opt/jarvis/.venv --exclude=/opt/jarvis/whatsapp/node_modules --exclude=__pycache__ /etc/jarvis /var/lib/jarvis /opt/jarvis 2>/dev/null || [ $? -eq 1 ]
chmod 600 $D/jarvis-$S.tar.zst; install -m 600 -o jarvis -g jarvis $D/jarvis-$S.tar.zst $D/latest.tar.zst; find $D -name 'jarvis-*.tar.zst' -mtime +14 -delete; echo "backup ok $S $(du -h $D/jarvis-$S.tar.zst | cut -f1)"
