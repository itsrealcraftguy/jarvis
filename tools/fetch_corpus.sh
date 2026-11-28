#!/bin/bash
# Negativ-Korpus (nur lokal zum Testen): deutsche Podcasts per RSS + YouTube-Audio. -> /var/lib/jarvis/corpus/{tune,holdout}
set -u
C=/var/lib/jarvis/corpus; mkdir -p $C/raw $C/tune $C/holdout; cd $C/raw
feed() { curl -sL -m 30 "$1" | grep -o '<enclosure[^>]*url="[^"]*"' | sed 's/.*url="//;s/"$//' | head -$2; }
i=0; for u in $(feed https://feeds.lagedernation.org/feeds/ldn-mp3.xml 8); do i=$((i+1)); curl -sL -m 900 -o ldn_$i.mp3 "$u"; done
i=0; for u in $(feed https://feeds.br.de/radiowissen/feed.xml 40); do i=$((i+1)); curl -sL -m 300 -o rw_$i.mp3 "$u"; done
i=0; for q in "deutsch gaming gespräch discord talk" "deutscher podcast gespräch freunde lustig" "minecraft deutsch let's play talk" "deutsch stream irl gespräch"; do
  yt-dlp -q --no-warnings -x --audio-format mp3 --audio-quality 7 --match-filter "duration>600 & duration<5400" --max-downloads 4 -o "yt_$((++i))_%(autonumber)s.%(ext)s" "ytsearch8:$q" 2>/dev/null; done
for f in *.mp3; do [ -s "$f" ] || rm -f "$f"; done
# Aufteilung: jede 4. Datei -> holdout (nie zum Tunen benutzen)
n=0; for f in $(ls *.mp3 | sort); do n=$((n+1)); d=tune; [ $((n%4)) -eq 0 ] && d=holdout; ffmpeg -loglevel error -y -i "$f" -ar 16000 -ac 1 -c:a pcm_s16le "$C/$d/${f%.mp3}.wav"; done
echo CORPUS_DONE; du -sh $C/tune $C/holdout
