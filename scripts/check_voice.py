"""Exercise the browser voice controls against isolated mock visits, without a microphone."""
from threading import Thread
from time import sleep
from uuid import uuid4

import psycopg
import uvicorn
from playwright.sync_api import sync_playwright
from psycopg.conninfo import make_conninfo

from backend.database import connections
from backend.main import app


def check(page, url):
    page.add_init_script("""
        window.SpeechRecognition = class {
          start(){window.rec=this; this.onstart()}
          abort(){setTimeout(()=>this.onend(),0)}
        };
        window.speechSynthesis.speak=u=>{window.spoken=u};
        window.say=(text,final=true)=>{
          const result=[{transcript:text}];
          result.isFinal=final;
          rec.onresult({results:[result]});
        };
    """)
    page.goto(url)
    page.wait_for_function("current?.phase==='menu' && !busy")
    page.select_option("#engine","browser")
    page.select_option("#speaker","browser")
    page.click("#voiceMode")
    page.evaluate("spoken.onend()")
    page.wait_for_selector("#mic.listening")
    page.evaluate("window.first=rec; rec.onend()")
    page.wait_for_function("rec!==first && recognition===rec")
    page.evaluate("rec.onerror({error:'no-speech'})")
    page.get_by_text("No speech detected. Check", exact=False).wait_for()
    page.click("#mic")
    page.evaluate("rec.onerror({error:'not-allowed'})")
    page.get_by_text("Microphone blocked", exact=False).wait_for()
    page.click("#mic")
    page.evaluate("say('won',false)")
    assert page.input_value("#line") == "won"
    page.evaluate("say('one',false)")
    assert page.input_value("#line") == "one"
    assert page.locator(".me").count() == 0
    for text, phase in [("one","problem"), ("Washer leaks","landmark")]:
        assert page.evaluate("text=>{say(text);return document.querySelector('#line').value}", text) == text
        page.wait_for_function("phase=>current.phase===phase && !busy && !!utterance",arg=phase)
        assert page.input_value("#line") == ""
        assert page.locator(".me").last.inner_text() == text
        assert page.evaluate("recognition===null")
        page.evaluate("spoken.onend()")
        page.wait_for_selector("#mic.listening")
    page.evaluate("say('incorrect transcript')")
    page.fill("#line", "my draft")
    page.wait_for_timeout(600)
    assert page.input_value("#line") == "my draft"
    page.evaluate("say('two')")
    assert page.locator(".me").count() == 2
    assert page.evaluate("paused && !recognition")
    page.fill("#line", "")
    page.click("#mic")
    page.evaluate("say('burning smell')")
    page.wait_for_function("current.phase==='done' && !busy")
    page.evaluate("spoken.onend()")
    assert page.evaluate("!recognition && current.result==='human'")
    page.evaluate("socket.close(1000)")
    page.wait_for_function("socket.readyState===WebSocket.CLOSED")


if __name__ == "__main__":
    name = "voice_" + uuid4().hex
    with psycopg.connect(connections.URL, autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {name}")
        connections.URL = make_conninfo(connections.URL, options=f"-c search_path={name}")
        connections.mongo = connections.client[name]
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
        thread = Thread(target=server.run, daemon=True)
        thread.start()
        try:
            while not server.started and thread.is_alive():
                sleep(.1)
            if not server.started:
                raise RuntimeError("Voice test server failed to start")
            port = server.servers[0].sockets[0].getsockname()[1]
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True)
                page = browser.new_page()
                page.set_default_timeout(60000)
                check(page, f"http://127.0.0.1:{port}")
                browser.close()
            print("Voice browser checks passed")
        finally:
            server.should_exit = True
            thread.join()
            db.execute(f"DROP SCHEMA {name} CASCADE")
            connections.client.drop_database(name)
