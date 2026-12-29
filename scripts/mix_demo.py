"""Edit browser captures and actual speech into an audio-synchronized MP4."""
import json
import re
import subprocess
import wave

import imageio_ffmpeg
import numpy as np

from backend.config.settings import ROOT
from backend.services import tts

GUIDE = [
    "You're listening to Shramii, a repair scheduling assistant. Both sides of these conversations use voices generated on this computer.",
    "Maya's visit is confirmed. Next, Sam needs a later appointment for his fridge.",
    "Sam now has the evening slot. Watch the waiting list as Ana cancels her visit.",
    "Eva was first in line for a morning visit. She now has Ana's slot.",
    "Shramii flagged the burning smell for human review and left Priya's booking unchanged."
]
RATE = 24000
ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 1440
PlayResY: 960
WrapStyle: 0
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Speaker,Segoe UI,23,&H00EEE0BB,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: Line,Segoe UI,30,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,4,358,62,0,1
Style: Chapter,Segoe UI,20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""


def clock(t):
    cs = round(100*t)
    return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"


def read(path):
    with wave.open(str(path)) as wav:
        assert wav.getframerate()==RATE and wav.getnchannels()==1
        samples=np.frombuffer(wav.readframes(wav.getnframes()),dtype="<i2").astype(float)/32768
    assert np.max(np.abs(samples))>0.02, path
    # Match perceived dialogue levels and keep room for AAC peaks.
    rms=np.sqrt(np.mean(samples**2))
    return np.tanh(samples*min(3.0,0.125/rms))


def mix(folder):
    takes=json.loads((folder/"timeline.json").read_text(encoding="utf8"))
    assert len(takes)==32 and takes[-1]["scene"]==4
    track=[]
    subs=[]
    frames=[]
    pos=0

    def add(data):
        nonlocal pos
        track.append(data)
        pos+=len(data)

    def gap(seconds):
        add(np.zeros(round(RATE*seconds)))

    def guide(i,frame):
        path=folder/f"guide{i}.wav"
        if not path.exists():
            path.write_bytes(tts.render(GUIDE[i],"bm_george"))
        start=pos
        gap(.3)
        add(read(path))
        gap(.45)
        frames.append((frame,start,pos))
        subs.append((start,pos,"Guide",GUIDE[i],takes[frame]))

    guide(0,0)
    for i,t in enumerate(takes):
        start=pos
        lines=re.split(r"(?<=[.!?])\s+",t["text"].replace(" • "," ")) if t["speaker"]=="Shramii" else [t["text"]]
        assert len(lines)==len(t["clips"]), (lines,t["clips"])
        for j,(line,audio) in enumerate(zip(lines,t["clips"])):
            at=pos
            gap(.10 if j else .16)
            add(read(folder/audio))
            gap(.08 if j+1<len(lines) else .28)
            subs.append((at,pos,t["speaker"],line.replace(".,",","),t))
        frames.append((i,start,pos))
        if i==len(takes)-1 or t["scene"]!=takes[i+1]["scene"]:
            guide(t["scene"],i)

    scale=180*RATE/pos
    assert .84<scale<1.16, scale
    with wave.open(str(folder/"mix.wav"),"wb") as out:
        out.setparams((1,2,RATE,0,"NONE",""))
        out.writeframes((np.concatenate(track)*31000).astype("<i2").tobytes())
    listing=[]
    for i,a,b in frames:
        listing.extend([f"file '{i}.png'",f"duration {(b-a)/RATE*scale:.6f}"])
    listing.append(f"file '{frames[-1][0]}.png'")
    (folder/"shots.txt").write_text("\n".join(listing),encoding="utf8")
    events=[ASS]
    for a,b,speaker,line,t in subs:
        span=clock(a/RATE*scale)+","+clock(b/RATE*scale)
        chapter=f"0{t['scene']}   /   {t['chapter']}"
        if speaker=="Guide":
            chapter="Shramii    /    Local voice demo"
        color="B4A6FF" if speaker=="Shramii" else "94F3CB" if speaker!="Guide" else "FFFFFF"
        for style,content in [
            ("Speaker",rf"{{\pos(78,846)\c&H{color}&}}{speaker.upper()}"),
            ("Line",rf"{{\pos(358,888)}}{line}"),
            ("Chapter",rf"{{\pos(720,30)}}{chapter}")]:
            events.append(f"Dialogue: 0,{span},{style},,0,0,0,,{content}\n")
    (folder/"captions.ass").write_text("".join(events), encoding="utf8")
    ff=imageio_ffmpeg.get_ffmpeg_exe()
    filters=(
        f"[1:a]atempo={1/scale:.7f},apad,atrim=duration=180,asplit[voice][visual];"
        "[visual]showwaves=s=210x46:mode=cline:rate=20:colors=0x90eed8:scale=sqrt[wave];"
        "[0:v]fps=20,crop=1440:812:0:0,pad=1440:960:0:0:color=0x172339,"
        "drawbox=x=470:y=8:w=500:h=44:color=0x5046cf:t=fill[base];"
        "[base][wave]overlay=78:882,ass=captions.ass,format=yuv420p[video]")
    dest=ROOT/"docs"/"scripted-demo.mp4"
    print("Rendering",len(takes),"turns", round(pos/RATE,2),"seconds before editing",flush=True)
    subprocess.run([ff,"-loglevel","error","-y","-f","concat","-safe","0","-i","shots.txt",
                    "-i","mix.wav","-filter_complex",filters,"-map","[video]","-map","[voice]",
                    "-c:v","libx264","-preset","veryfast","-crf","18","-c:a","aac","-b:a","128k",
                    "-ar","48000","-movflags","+faststart","-t","180","output.mp4"],cwd=folder,check=True)
    (folder/"output.mp4").replace(dest)
    subprocess.run([ff, "-loglevel", "error", "-y", "-i", str(dest), "-vn", "-c:a", "copy",
                    str(dest.with_suffix(".m4a"))], check=True)


if __name__=="__main__":
    mix(ROOT/".cache"/"voice-demo")
