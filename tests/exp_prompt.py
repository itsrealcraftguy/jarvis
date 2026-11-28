import asyncio, subprocess, edge_tts, re
from jarvis.voice import wakecheck
POS = ["Hey Jarvis", "Hey Jarvis, wie spät ist es", "Hey Jarvis mach das Licht an", "Hey Jarvis, was steht morgen im Kalender"]
NEG = ["Gestern hat Jarvis gesagt dass es regnet", "Hey Jakob kommst du heute Abend in den Discord", "Das ist ein Service den ich nutze", "Hey Harvey wie geht es dir",
       "Hey, wie geht's euch allen", "Hallo Javier schön dich zu sehen", "Hey Jan wie läuft das Spiel", "Tschüss Leute bis morgen"]
VOICES = ["de-DE-ConradNeural","de-DE-KatjaNeural","en-US-GuyNeural","en-GB-RyanNeural"]
async def tts(text, voice, out):
    await edge_tts.Communicate(text, voice).save(out + ".mp3")
    subprocess.run(["ffmpeg","-loglevel","error","-y","-i",out+".mp3","-ar","16000","-ac","1","-t","3.0",out], check=True)
async def main():
    m = wakecheck.model()
    for lang, prompt in [("de","Hey Jarvis."),("en","Hey Jarvis.")]:
        print("=====", lang, prompt)
        for voice in VOICES:
            for lab, texts in (("POS",POS),("NEG",NEG)):
                outs=[]
                for t in texts:
                    await tts(t, voice, "/tmp/w.wav")
                    segs,_ = m.transcribe("/tmp/w.wav", language=lang, beam_size=5, vad_filter=True, condition_on_previous_text=False, initial_prompt=prompt)
                    outs.append(" ".join(s.text.strip() for s in segs))
                print(lab, voice[:8], outs)
asyncio.run(main())
