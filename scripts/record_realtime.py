"""Record a continuous Chrome session. No fixed customer lines, cuts or speed changes."""
import asyncio
from base64 import b64decode, b64encode
import json
from pathlib import Path
import time
from threading import Thread
from uuid import uuid4

import httpx
import psycopg
from psycopg.conninfo import make_conninfo
from playwright.async_api import async_playwright
import uvicorn

from backend.config.settings import ROOT
from backend.database import connections
from backend.main import app
from backend.services import tts

PERSONA = """You are Maya Patel, the customer in a live phone call about tomorrow's washer repair.
You want to keep the appointment. Invent plausible details as needed and stay consistent.
Answer only the latest question briefly in ordinary spoken English. Keep it under 12 words.
When offered options, pick one. Speak as the customer, never as the agent. Only say your own
words. No labels, stage directions, quotes or explanations."""


class Caller:
    def __init__(self):
        self.messages=[{"role":"system","content":PERSONA}]

    def reply(self,question):
        self.messages.append({"role":"user","content":question})
        response=httpx.post("http://127.0.0.1:11434/api/chat",trust_env=False,timeout=45,
            json={"model":"qwen2.5:3b","messages":self.messages,"stream":False,
                  "options":{"num_predict":45,"temperature":0.7,"num_ctx":2048}})
        response.raise_for_status()
        text=response.json()["message"]["content"].strip().strip('"')
        print("Customer:",text,flush=True)
        self.messages.append({"role":"assistant","content":text})
        # Do not use pre-rendered customer clips, even if wording repeats.
        audio=tts.render.__wrapped__(text,"af_bella")
        return dict(text=text,wav=b64encode(audio).decode())


async def capture(url,folder):
    caller=Caller()

    async def reply(question):
        print("Agent:",question,flush=True)
        return await asyncio.to_thread(caller.reply,question)

    async with async_playwright() as pw:
        browser=await pw.chromium.launch(channel="chrome",headless=True,
            args=["--autoplay-policy=no-user-gesture-required"])
        page=await browser.new_page(viewport={"width":1440,"height":930})
        page.on("pageerror",lambda err:print("Page error",err,flush=True))
        await page.expose_function("customerTurn",reply)
        await page.goto(url,wait_until="domcontentloaded")
        await page.evaluate("unlockVoice()")
        await page.evaluate(Path(__file__).with_name("live_capture.js").read_text(encoding="utf8"))
        await page.click("#voiceMode")
        frames=[]
        last=0
        while True:
            before=await page.evaluate("performance.now()/1000")
            path=folder/f"{len(frames):05}.jpg"
            await page.screenshot(path=path,type="jpeg",quality=88)
            state=await page.evaluate("""()=>({now:performance.now()/1000,done:take.done,
                error:take.error,events:take.events.length,status:$('status').textContent,
                clock:output.currentTime,paused})""")
            frames.append(((state["now"]+before)/2,path.name))
            if last!=state['events']:
                print(round(state['now'],1),state['status'],flush=True)
                last=state['events']
            if state.get("error"):
                print(state["error"],flush=True)
                break
            if state.get("done") and state["now"]-state["done"]>=2:break
            if state['now']>230:break
            if state["paused"] and not state.get("done"):
                print("Recognition paused:",state["status"],flush=True)
                await page.evaluate("""()=>{if(!line.value&&!busy&&paused){take.answered=null;$('mic').click()}}""")
            await asyncio.sleep(max(0,.19-(state["now"]-before)))
        meta=await page.evaluate("""()=>({events:take.events,rate:take.rate,offset:take.offset,
            blocks:take.blocks.length,first:take.blocks[0].frame,phase:current?.phase,
            result:current?.result,clock:output.currentTime,now:performance.now()/1000})""")
        meta["frames"]=frames
        print("End",state,"audio blocks",meta["blocks"],flush=True)
        (folder/"capture.json").write_text(json.dumps(meta,indent=2),encoding="utf8")
        with (folder/"audio.raw").open("wb") as f:
            for start in range(0,meta["blocks"],64):
                encoded=await page.evaluate("([i,n])=>take.getAudio(i,n)",[start,min(64,meta["blocks"]-start)])
                f.write(b64decode(encoded))
        await browser.close()


def run():
    name="live_"+uuid4().hex
    folder=ROOT/".cache"/name
    folder.mkdir(parents=True)
    print("Recording",folder,flush=True)
    with psycopg.connect(connections.URL,autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {name}")
        connections.URL=make_conninfo(connections.URL,options=f"-c search_path={name}")
        connections.mongo=connections.client[name]
        server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=0,log_level="warning"))
        thread=Thread(target=server.run,daemon=True)
        thread.start()
        try:
            while not server.started and thread.is_alive():time.sleep(.1)
            port=server.servers[0].sockets[0].getsockname()[1]
            asyncio.run(capture(f"http://127.0.0.1:{port}",folder))
        finally:
            server.should_exit=True
            thread.join()
            db.execute(f"DROP SCHEMA {name} CASCADE")
            connections.client.drop_database(name)
    return folder


if __name__=="__main__":
    from scripts.export_realtime import export
    export(run())
