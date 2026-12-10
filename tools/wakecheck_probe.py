"""Synthetische Plausibilitaet fuer Stufe B (kein Ersatz fuer den echten Abnahmetest)."""
import asyncio, subprocess, sys, edge_tts
LANG = sys.argv[1] if len(sys.argv) > 1 else "en"
from jarvis.voice import wakecheck
POS = ["Hey Jarvis", "Hey Jarvis, wie spät ist es", "Hei Jarvis wie wird das Wetter morgen", "Hey Jarvis mach das Licht an"]
NEG = ["Gestern hat Jarvis gesagt dass es regnet", "Hey Jakob kommst du heute Abend in den Discord", "Das ist ein Service den ich nutze",
       "Ich habe Jarvis gestern ausprobiert und er war ganz okay", "Hey, wie geht's euch allen", "Wir spielen gleich Minecraft auf dem Server",
       "Tschüss Leute bis morgen", "Hey Harvey wie geht es dir"]
async def tts(text, voice, out):
    await edge_tts.Communicate(text, voice).save(out + ".mp3")
    subprocess.run(["ffmpeg","-loglevel","error","-y","-i",out+".mp3","-ar","16000","-ac","1",out], check=True)
async def main():
    res = {"pos_ok":0,"pos":0,"neg_false":0,"neg":0}
    for voice in ["de-DE-ConradNeural","de-DE-KatjaNeural","de-AT-JonasNeural"]:
        for t in POS:
            await tts(t, voice, "/tmp/w.wav"); r = wakecheck.check("/tmp/w.wav", lang=LANG); res["pos"]+=1; res["pos_ok"]+=r.ok
            print("POS", voice[6:12], r.ok, repr(r.text), r.reason)
        for t in NEG:
            await tts(t, voice, "/tmp/w.wav"); r = wakecheck.check("/tmp/w.wav", lang=LANG); res["neg"]+=1; res["neg_false"]+=r.ok
            print("NEG", voice[6:12], r.ok, repr(r.text), r.reason)
    print(res)
asyncio.run(main())
