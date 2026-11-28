import asyncio, subprocess, time, edge_tts, sys
from faster_whisper import WhisperModel
POS = [("en-US-GuyNeural","Hey Jarvis"),("en-GB-RyanNeural","Hey Jarvis"),("en-US-AriaNeural","Hey Jarvis"),("en-US-GuyNeural","Hey Jarvis, wie spät ist es"),("de-DE-ConradNeural","Hey Jarvis"),("de-DE-KatjaNeural","Hey Jarvis")]
NEG = [("de-DE-ConradNeural","Hey Jakob kommst du in den Discord"),("de-DE-KatjaNeural","Gestern hat Jarvis gesagt"),("de-DE-ConradNeural","Hallo Javier schön dich zu sehen"),("de-DE-KatjaNeural","Hey Harvey wie geht es dir"),("en-US-GuyNeural","Hey Marvin what is up")]
async def mk(v,t,i):
    await edge_tts.Communicate(t, v).save(f"/tmp/b{i}.mp3"); subprocess.run(["ffmpeg","-loglevel","error","-y","-i",f"/tmp/b{i}.mp3","-ar","16000","-ac","1","-t","2.1",f"/tmp/b{i}.wav"],check=True)
async def main():
    items=[("POS",v,t) for v,t in POS]+[("NEG",v,t) for v,t in NEG]
    for i,(_,v,t) in enumerate(items): await mk(v,t,i)
    for name in ["tiny","base","small"]:
        m=WhisperModel(name,compute_type="int8",cpu_threads=4); ok=[0,0]; tt=0
        for i,(lab,v,t) in enumerate(items):
            t0=time.time(); segs,_=m.transcribe(f"/tmp/b{i}.wav",language="de",beam_size=1,vad_filter=True,condition_on_previous_text=False,initial_prompt="Hey Jarvis.",word_timestamps=True); txt=" ".join(s.text for s in segs).strip(); tt+=time.time()-t0
            w=txt.lower().replace(",","").replace(".","").split(); hit = (w[:2]==["hey","jarvis"] or w[:1]==["jarvis"])
            ok[0 if lab=="POS" else 1]+=hit
        print(name, f"POS erkannt {ok[0]}/{len(POS)}, NEG faelschlich {ok[1]}/{len(NEG)}, {tt/len(items):.2f}s pro Clip")
asyncio.run(main())
