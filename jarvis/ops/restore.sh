#!/bin/bash
# jarvis-restore DATUM [ZIEL]  (ZIEL leer = Testverzeichnis /tmp/restore-DATUM; '/' = echt)
S=${1:?datum}; T=${2:-/tmp/restore-$S}; mkdir -p $T; sudo tar --zstd -xf /var/backups/jarvis/jarvis-$S.tar.zst -C $T && echo "wiederhergestellt nach $T"
