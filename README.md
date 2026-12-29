# Shramii · Repair visit desk

A local, phone-style simulation for tomorrow’s appliance visits. Uses mock customers and prices. No dialer, real calls, SMS, technician dispatch or live human operator.

## Assignment submission

**Vishal Bhagat** · AI/ML Internship · Voice AI Agent

| Deliverable | Links |
|---|---|
| Run the project | [Setup steps](#run-locally) · [Database schema](backend/database/sql/schema.sql) · [Schedule query](backend/database/sql/schedule.sql) |
| Three-minute demo | [Watch or download the narrated walkthrough](docs/assignment-demo.mp4) · [Uncut voice session](docs/demo.mp4) · [Audio only](docs/demo.m4a) |
| LangSmith RunTree exports | [Successful confirmation](docs/traces/success.json) · [Simulated booking timeout](docs/traces/failed.json) |
| Design | [Conversation flow](#flow) · [Booking platform integration](docs/integration.md) |
| Evaluation | [All eight case results](docs/test-results.md) · [10 Hindi and English training samples](data/samples.jsonl) |

The three-minute walkthrough uses scripted customer turns and edited timing to show four scenarios. The separate uncut session preserves the response delays. Both recordings include audio. The trace files are local exports of the graph runs, viewable without signing in.

## Continuous real-time recording

[Turn timings](docs/realtime.json)

A second local Qwen conversation plays a mock customer with a goal and no prepared lines. Kokoro voices the answers through a virtual microphone, which goes through the app's normal Local Whisper capture and recognition. The simulated customer sees the agent's reply text after playback. Both speakers run on this computer. The clock includes customer generation time, agent processing, playback and silence.

Run `python -m scripts.record_realtime` with Chrome, Playwright, imageio-ffmpeg, both models and databases available. This creates a new unscripted session and replaces the realtime files. A temporary database isolates the mock visit. Browser frames and separate Web Audio channels are saved in .cache/live_* and encoded at their original speed. The timing report measures from the last customer audio to the first agent audio using 10 ms windows with a −45 dBFS RMS threshold.

## Project layout

| Folder | Contents |
|---|---|
| frontend/ | Browser page, CSS and JavaScript for text and voice |
| backend/ | FastAPI entry point and Python dependencies |
| backend/agents/ | LangGraph wiring in [graph.py](backend/agents/graph.py) and six conversation nodes in [nodes.py](backend/agents/nodes.py) |
| backend/routes/ | HTTP conversation and schedule endpoints, plus the voice WebSocket |
| backend/services/ | Turn orchestration, schedule assembly, structured extraction and Chroma retrieval |
| backend/database/ | Connections, seed data, visit and waitlist operations, conversation logs and SQL files |
| backend/models/ | Pydantic message and detail schemas, graph state and runtime context |
| backend/config/ | Environment settings, resource paths and appointment windows |
| backend/knowledge_base/ | FAQ and pricing documents |
| tests/ | Headless integration tests |
| scripts/ | Demo recorder and trace exporter |
| data/ | JSONL training examples |
| docs/ | Integration design, demo video and trace exports |

FastAPI serves the frontend directly. Run all commands from the project root.

## Run locally

Use Python 3.11, Docker Compose v2, Ollama with local Qwen 2.5 0.5B and 3B models and a modern browser. Run from this folder in PowerShell.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
ollama list  # Only pull missing models on first setup
ollama pull qwen2.5:0.5b
ollama pull qwen2.5:3b
docker compose up -d --wait
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements.txt
.\.venv\Scripts\python -m scripts.setup_speech  # Once per installation
.\.venv\Scripts\python -m scripts.setup_tts     # Once per installation
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

With uv, replace the environment and install commands with `uv venv --python 3.11` and `uv pip install -r backend/requirements.txt`. On macOS/Linux use `cp`, `python3.11 -m venv .venv` and `.venv/bin/python`. The bundled defaults work without an env file. Keep these unauthenticated demo services on loopback. Stop with Ctrl+C and `docker compose down`. Named volumes preserve data.

Open [the visit desk](http://127.0.0.1:8000). Startup seeds 10 pending visits, 3 technicians, one spare evening opening and 4 morning waiters for PostgreSQL’s current date plus one day. Restart the application after a date change. Existing bookings persist. Use another customer for a fresh scenario. **New conversation** resets just the dialogue.

1. Select Maya, press **1**, then enter `Washer won't drain, near the temple, morning`. Try `What is the visit fee?` during review. Approve the read-back with `yes`.
2. For Hindi, enter `पानी नहीं निकलता, मंदिर के पास, सुबह` and `हाँ`. The local parser also accepts one detail per turn. The customer selector identifies the simulated recipient. Check the name, appliance, problem, stored address, landmark and window before approval. Disputed records go to human review.
3. Select Sam, press **3**, enter `Not cooling, near park, evening`, then approve. Ask for a full window to see alternatives. Accepting the waitlist **releases the existing slot**. Pressing **2** directly cancels. Stating absence prompts for consent first.
4. In Chrome on localhost, choose English or Hindi, select **Voice** and allow microphone access. Wait for **Listening… Speak now** after each spoken prompt. Your words appear in the reply box as you speak. Once recognition finishes, the app automatically sends the final text after a brief pause. Editing the text cancels automatic sending. Press Enter to submit your edit. The microphone retries once after silence. Use **Pause** to stop listening and **Speak** to resume. Switching tabs pauses voice. **Kokoro · Local** speaks the English replies. To switch back to SpeechSynthesis, select **Browser voice**. Local Whisper is selected by default. The microphone sends short audio buffers to FastAPI on localhost. The alternative Browser speech option may use a vendor network service. If unsupported or denied, switch to Text. **No answer** simulates a timeout.

## Flow

One compiled LangGraph runs once per turn. MongoDB restores the phase between turns. The browser sends the same message format through HTTP and WebSocket. A terminal result closes that conversation.

```mermaid
flowchart TD
    UI[Text POST /turn or transcript WS /voice] --> identify
    identify[identify · load tomorrow's booking and check opt-out] --> collect
    collect{collect · keypad, details and intent} -->|query| K[LangChain + Chroma]
    K -->|answer and resume prompt| End[Return reply and log decision]
    K -->|unknown| escalate
    collect -->|next question, invalid key, opt-out, timeout| End
    collect -->|check requested window| reschedule
    reschedule -->|read-back or waitlist offer| End
    collect -->|accepted queue| waitlist
    collect -->|approved booking or cancellation| confirm
    collect -->|urgent, ambiguous, unsupported| escalate
    waitlist --> P[Release and promote earliest eligible ticket]
    confirm -->|slot released| P
    confirm -->|same window| End
    P --> End
    escalate --> H[MongoDB human review queue]
    H --> End
```

The calling role is identify plus menu handling. The detail role is collect plus [structured extraction](backend/services/extract.py). The decision role is the conditional routing and four outcome nodes. The diagram expands retrieval and database helpers inside those six graph nodes.

### Language and retrieval

**Local AI is enabled by default.** Start Ollama on this computer. Run `ollama list` and pull missing models per the setup commands. If the daemon is stopped, open Ollama or run `ollama serve` in another terminal. Use `USE_MODEL=true` if upgrading an older .env. No hosted model key or payment method is needed. The first request can take longer while the model loads.

[Dialogue](backend/services/dialogue.py) uses LangChain with Ollama on 127.0.0.1:11434. Qwen 2.5 0.5B generates short questions for the current visit phase. Complex replies use Qwen 2.5 3B for structured interpretation. Straightforward replies like “My washing machine makes a loud noise when it spins” skip that second model call. Approval and appointment changes remain in the graph.

**Local Whisper** runs the multilingual tiny model with CPU int8 inference. The installer downloads weights into .cache/speech, excluded from the ZIP. The server preloads those weights without contacting a model provider. An AudioWorklet captures mono audio. Partial and final buffers go to `POST /transcribe?language=en` or `hi` as 16 kHz little-endian float32 samples. Raw audio is processed in memory. Only final transcripts enter the voice WebSocket and conversation log. Recognition stops after roughly 560 ms of silence or a maximum of 27 seconds. Set the language before speaking. Tiny can mishear short words, names and Hindi. Use the keypad buttons for precise choices. The optional browser voice prefers installed English voices.

Each reply shows its source. **Local AI** means generated wording. **AI understood** means the model interpreted your words and the graph supplied the reply. Service replies preserve read-backs, authorization, pricing, scheduling and handoffs. A checked fallback means generated wording failed a validation check. If Ollama is unreachable, the app labels the fallback and uses its local parser and prompts. Set `USE_MODEL=false` for scripted mode. The language model cannot write bookings or give approval.

[faq.md](backend/knowledge_base/faq.md) and [pricelist.md](backend/knowledge_base/pricelist.md) use level-two headings as keywords. Chroma indexes binary term vectors in memory on first query. Restart after edits. A LangChain runnable retrieves one passage and a prompt template combines its wording with the pending question. There is no embedding download. The agent can quote a diagnostic fee or listed starting labor rate. It cannot know the final bill. Unknown questions trigger review. The JSONL samples use chat messages with a JSON-encoded assistant answer matching the Details model.

### APIs and storage

Open [FastAPI docs](http://127.0.0.1:8000/docs). Start with `POST /turn` and `{"cid":101}`. Send `{"cid":101,"conversation_id":"<returned UUID>","text":"1"}` for the next turn. WebSocket `/voice` uses identical JSON. `GET /schedule` returns ordered slots and the queue. The browser Details tab shows the latest reason, fields and trace ID.

- PostgreSQL owns customers, technicians, slots, visits, call_responses and waitlist because reservation changes require transactions and relational constraints. The final schedule is a join over visits and slots. Unique technician/day/period and unique visits.slot_id prevent double booking. An advisory lock serializes each customer's turns. A separate transaction lock protects schedule writes. Approval rechecks availability. Promotion selects the lowest matching ticket for that day, skipping incompatible windows.
- MongoDB stores conversations, turns and tool_calls because extracted fields, transcript lengths and tool payloads vary. Each turn shares its UUID with the graph run and SQL response. Human review is a durable queryable decision, with no external notification. Opt-out blocks subsequent simulated calls and leaves the visit intact.
- For a production system, avoid holding database connections during inference and reconcile dual writes. PostgreSQL and MongoDB do not commit atomically. See [integration design](docs/integration.md).

Run these after trying the burning-smell scenario.

```powershell
Get-Content backend/database/sql/schedule.sql | docker compose exec -T postgres psql -U repair -d repair
docker compose exec mongo mongosh repair --quiet --eval 'db.turns.find({decision:"human"}).sort({at:-1}).limit(5)'
docker compose exec mongo mongosh repair --quiet --eval 'db.conversations.findOne()'
```

See the [saved MongoDB turn](docs/traces/mongo-turn.json). This excerpt abbreviates its identifiers.

```json
{"conversation_id":"…","trace_id":"…","user":"There is a burning smell","agent":"This sounds urgent. This simulation cannot dispatch help. I’ve flagged this for human review.","decision":"human","reason":"Urgent appliance hazard","extracted":{}}
```

## Verification

Run `.\.venv\Scripts\python -m pytest -v` with both containers running. Each database integration test creates and drops its own random SQL schema and MongoDB database. No browser, provider keys or model downloads required. All eight assignment scenarios passed locally. Additional tests cover AI wording, local-only requests, unsupported fields, direct symptom handling, audio input validation and fallback behavior.

| Customer reply | Observed outcome |
|---|---|
| 7 | Wrong key logged, reprompt, later Hindi confirmation succeeds |
| No answer | Timeout logged, pending visit retained, HTTP to WebSocket continuation also tested |
| 1 then actually I will not be home | Requests consent, cancellation promotes ticket one |
| Come sometime after lunch, maybe? | Human review, existing reservation retained |
| Requested slot full | Waitlist offered, promotion on release, concurrent evening requests yield one winner |
| Burning smell | Urgent handoff without booking changes |
| How much will the repair cost? | Unknown total escalated, separate fee and warranty queries answered |
| Do not call me again | Opt-out persisted and subsequent contact blocked |

### Local neural voice

The default reply voice is Kokoro Heart. The one-time installer downloads and verifies the Kokoro v1.0 CPU model and voices into .cache/tts. The weights total about 121 MB and are excluded from the source ZIP. After setup, synthesis runs locally with ONNX Runtime. No subscription or hosted speech API is needed.

The app sends one phrase at a time to POST /speak on localhost and plays 24 kHz mono WAV audio. The next phrase can render while the previous one plays. Selecting Speak interrupts playback. Listening resumes after the last phrase. The backend caches up to 24 recent synthesized clips in memory. English speech is supported. Hindi text inside a read-back may be pronounced incorrectly. If Kokoro is unavailable, install the dependencies, run `python -m scripts.setup_tts` and restart the server, or choose Browser voice.

### Voice troubleshooting

If the microphone is blocked, allow it in Chrome site settings for the exact address you opened. In Windows, check Settings → Privacy & security → Microphone and enable microphone access for desktop apps. Verify your input device under System → Sound. If the browser reports a network error, the recognition service may be unavailable even when the local server works. Use the text box to continue the same conversation.

With Chrome and Playwright installed, run `python -m scripts.check_voice` to simulate recognition and playback events against the actual WebSocket and isolated test databases. This checks browser behavior without accessing microphone hardware.

### Tracing and recording

[Successful confirmation](docs/traces/success.json) and [failed booking](docs/traces/failed.json) are local LangSmith RunTree exports with child nodes. The failure is an intentional timeout injected in a rolled-back test transaction. To create hosted runs, set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT` in .env and run `.\.venv\Scripts\python -m scripts.traces`. Inspect **success** and **failed** in that project. Hosted tracing sends mock dialogue and state to LangSmith. Never commit .env.

The uncut session is saved as docs/demo.mp4. To make another recording, follow the real-time recording instructions above. The optional scripted walkthrough uses `python -m scripts.record_demo` and exports to `docs/scripted-demo.mp4`.
