"""Markdown -> WhatsApp-Formatierung. WhatsApp kennt *fett*, _kursiv_, ~durch~, ```mono``` – aber kein **fett**,
keine Ueberschriften (###) und keine Tabellen. Wird zentral in notify.text angewandt."""
import re


def wa(md: str) -> str:
    if not md or not any(x in md for x in ("**", "#", "|", "__")): return md
    out = []
    for line in md.splitlines():
        if re.fullmatch(r"\s*\|?\s*:?-{2,}[-:| ]*", line): continue                    # Tabellen-Trennlinie
        if line.strip().startswith("|") and line.strip().endswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|") if c.strip()]
            line = "• " + " – ".join(cells)
        line = re.sub(r"^\s*#{1,6}\s+(.+?)\s*#*\s*$", r"*\1*", line)
        line = re.sub(r"\*\*\s*(.+?)\s*\*\*", r"*\1*", line)                            # **fett** -> *fett*
        line = re.sub(r"__\s*(.+?)\s*__", r"_\1_", line)
        line = re.sub(r"\*\*+", "", line)                                                # uebrige Sternpaare
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
