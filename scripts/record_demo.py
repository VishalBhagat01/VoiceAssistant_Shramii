"""Capture a local browser conversation with isolated bookings and two-sided audio."""
from uuid import uuid4
from threading import Thread
import time
import json
from hashlib import sha256

import psycopg
from psycopg.conninfo import make_conninfo
from playwright.sync_api import sync_playwright
import uvicorn

from backend.config.settings import ROOT
from backend.database import connections
from backend.main import app
from backend.services import tts

TAKES = ROOT / ".cache" / "voice-demo"
SCENES = [
    (101, "Confirm a repair", "af_bella", "confirmed", [
        "Yes, I'd like to keep my appointment.",
        "My washing machine makes a loud noise when it spins.",
        "Near the public library.",
        "What is the visit fee?",
        "Morning works for me.",
        "Yes, that's correct.",
    ]),
    (102, "Move to a new time", "am_michael", "confirmed", [
        "I'd like to reschedule.",
        "My fridge isn't cooling.",
        "Across from the city park.",
        "Evening, please.",
        "Yes, please.",
    ]),
    (104, "Fill a cancelled slot", "af_sarah", "cancelled", [
        "Actually, I will not be home tomorrow.",
        "Yes, please.",
    ]),
    (106, "Hand off an urgent issue", "af_nova", "human", [
        "There is a burning smell coming from my washing machine.",
    ]),
]


def audio_path(voice, text):
    return TAKES / (sha256((voice+text).encode()).hexdigest()+".wav")


def capture():
    TAKES.mkdir(parents=True, exist_ok=True)
    timeline = []

    def take(speaker, text, paths):
        index = len(timeline)
        page.screenshot(path=str(TAKES / f"{index}.png"))
        timeline.append(dict(speaker=speaker, text=text, clips=[p.name for p in paths],
                             chapter=title, customer=customer, scene=number))
        print(index, speaker, text, flush=True)
        (TAKES / "timeline.json").write_text(json.dumps(timeline,ensure_ascii=False),encoding="utf8")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(90000)
        page.on("pageerror", lambda err: print(err,flush=True))
        page.goto("http://127.0.0.1:8764")
        page.wait_for_function("current?.phase==='menu' && !busy")
        page.add_style_tag(content="""
            .wrap{width:1280px;max-width:94%}.desk{height:640px}
            .grid{grid-template-columns:1.32fr 1fr}.title{margin:12px 0 18px}
            header .wrap{height:62px}.bubble{font-size:17px;line-height:1.45}
            #messages{padding-top:14px}.foot{font-size:14px}
            .bar{padding:14px 20px}.slot{padding:7px 0}
            #messages{scrollbar-width:none}
        """)
        # Replace microphone input with scripted customer turns. Mix the actual
        # /speak audio in post-production instead of recording computer sounds.
        page.evaluate("""()=>{
          LocalWhisper.prototype.start=function(){window.rec=this;this.onstart()};
          window.say=(text,final)=>{
            const result=[{transcript:text}];result.isFinal=final;
            rec.onresult({results:[result]});
          };
          window.spoken=[];
          const fetchClip=requestSpeech;
          requestSpeech=async(text,signal)=>{
            const audio=await fetchClip(text,signal);
            window.spoken.push(text);
            return audio;
          };
          playClip=async()=>{};
        }""")

        def deliver(route):
            text=route.request.post_data_json["text"]
            path=audio_path(tts.AGENT,text)
            if path.exists():
                route.fulfill(path=path,content_type="audio/wav")
            else:
                response=route.fetch(timeout=90000)
                assert response.ok, response.status
                path.write_bytes(response.body())
                route.fulfill(response=response)

        page.route("**/speak",deliver)
        for number,(cid,title,voice,expected,lines) in enumerate(SCENES,1):
            if number==1:
                page.click("#voiceMode")
            else:
                page.click("#schedule")
                page.select_option("#person",str(cid))
            customer=page.locator("#person option:checked").inner_text()
            for turn in range(len(lines)+1):
                page.wait_for_function("!busy && current && spoken.length>0 && !utterance")
                reply=page.evaluate("current")
                if reply["phase"]!="done":
                    page.wait_for_function("!!recognition")
                if reply["phase"]=="done":
                    page.evaluate("refresh()")
                    if expected=="human": page.click("#decision")
                    if expected=="cancelled":
                        assert page.evaluate("data.queue.length")==3
                elif number==3:
                    page.click("#queue")
                elif number==1 and turn in (2,3):
                    page.click("#decision")
                else:
                    page.click("#schedule")
                page.evaluate("status('Shramii is speaking…')")
                phrases=page.evaluate("spoken.splice(0)")
                take("Shramii",reply["reply"],[audio_path(tts.AGENT,t) for t in phrases])
                if turn==len(lines):
                    assert reply["result"]==expected,reply
                    break
                assert reply["phase"]!="done",reply
                text=lines[turn]
                wav=audio_path(voice,text)
                if not wav.exists():
                    wav.write_bytes(tts.render(text,voice))
                page.wait_for_function("!!recognition")
                page.evaluate("t=>{status('Listening…'); say(t,false)}",text)
                take(customer,text,[wav])
                page.evaluate("t=>say(t,true)",text)
        page.evaluate("socket.close(1000)")
        browser.close()


def record():
    capture()
    from scripts.mix_demo import mix
    mix(TAKES)


if __name__ == "__main__":
    name = "demo_"+uuid4().hex
    with psycopg.connect(connections.URL,autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {name}")
        connections.URL = make_conninfo(connections.URL,options=f"-c search_path={name}")
        connections.mongo = connections.client[name]
        server = uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8764,log_level="warning"))
        thread = Thread(target=server.run,daemon=True)
        thread.start()
        try:
            while not server.started and thread.is_alive():
                time.sleep(.1)
            if not server.started:
                raise RuntimeError("Demo server failed to start")
            record()
        finally:
            server.should_exit = True
            thread.join()
            db.execute(f"DROP SCHEMA {name} CASCADE")
            connections.client.drop_database(name)
