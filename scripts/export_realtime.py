"""Encode a full wall-clock capture, including silence and startup, with no time scaling."""
import json
from pathlib import Path
import subprocess
import sys
import wave

import imageio_ffmpeg
import numpy as np

from backend.config.settings import ROOT


def export(folder, name="realtime"):
    meta=json.loads((folder/"capture.json").read_text(encoding="utf8"))
    rate=meta["rate"]
    pcm=np.fromfile(folder/"audio.raw",dtype="<i2").reshape(-1,2)
    # The audio worklet can keep rendering during the final browser transfer.
    assert len(pcm)>=meta["blocks"]*4096
    # Anchor to the clock pair after Chrome has initialized audio.
    offset=meta["now"]-meta["clock"]+meta["first"]/rate
    end=offset+len(pcm)/rate
    duration=max(end,meta["now"])
    print("Audio start:",round(offset,3),"end:",round(end,3),"browser end:",round(meta["now"],3))
    # Anchor to the start of navigation, then preserve every audio sample.
    both=np.zeros((round(rate*duration),2),dtype="<i2")
    first=round(offset*rate)
    both[first:first+len(pcm)]=pcm
    mono=both.astype(np.int32).sum(axis=1).clip(-32768,32767).astype("<i2")
    with wave.open(str(folder/"full.wav"),"wb") as audio:
        audio.setparams((1,2,rate,0,"NONE",""))
        audio.writeframes(mono.tobytes())
    # Measure active speech on each separate channel, excluding TTS edge silence.
    # A frame is active at -45 dBFS RMS or louder.
    n=round(rate*.01)
    frames=both[:len(both)//n*n].astype(float).reshape(-1,n,2)/32768
    active=np.sqrt((frames**2).mean(axis=1))>10**(-45/20)
    agent,customer=[np.flatnonzero(active[:,i]) for i in range(2)]
    print("Active seconds per channel",len(agent)/100,len(customer)/100)
    assert len(agent) and len(customer)
    delays=[]
    for group in np.split(customer,np.where(np.diff(customer)>150)[0]+1):
        if len(group)<6:continue
        stop=group[-1]+1
        after=agent[agent>=stop]
        if len(after) and not customer[(customer>stop)&(customer<after[0])].size:
            delays.append(dict(customer_end=round(stop/100,2),agent_start=round(after[0]/100,2),
                               delay=round((after[0]-stop)/100,2)))
    report=dict(seconds=round(duration,2),result=meta["result"],opening=round(agent[0]/100,2),
                turns=delays,events=meta["events"])
    print("Timings:",delays,flush=True)
    dest=ROOT/"docs"/name
    dest.with_suffix(".json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    shots=meta["frames"]
    ff=imageio_ffmpeg.get_ffmpeg_exe()
    encoder=subprocess.Popen([ff,"-y","-loglevel","error","-f","image2pipe","-framerate","10",
        "-c:v","mjpeg","-i","pipe:0","-i","full.wav","-map","0:v","-map","1:a","-vf","format=yuv420p",
        "-c:v","libx264","-threads","4","-crf","17","-preset","veryfast","-c:a","aac",
        "-b:a","128k","-movflags","+faststart",str(dest.with_suffix(".mp4"))],cwd=folder,stdin=subprocess.PIPE)
    i=0
    with encoder.stdin:
        for tick in range(round(duration*10)):
            while i+1<len(shots) and shots[i+1][0]<=tick/10:
                i+=1
            encoder.stdin.write((folder/shots[i][1]).read_bytes())
    if encoder.wait():
        raise RuntimeError("Video encoding failed")
    subprocess.run([ff,"-y","-loglevel","error","-i",str(dest.with_suffix(".mp4")),
                    "-vn","-c:a","copy",str(dest.with_suffix(".m4a"))],check=True)


if __name__=="__main__":
    export(Path(sys.argv[1]).resolve(),*sys.argv[2:])
