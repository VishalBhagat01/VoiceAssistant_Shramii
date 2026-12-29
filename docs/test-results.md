# Voice AI Agent test results

**8 of 8 assignment cases passed.** The full suite passed all 17 tests in 11.79 seconds on December 29, 2026, using Python 3.11.16 and pytest 9.2.0.

The [integration tests](../tests/test_agent.py) ran headlessly against PostgreSQL and MongoDB. Each case used a new schema and database with mock bookings. Model generation and remote tracing were disabled for repeatability. The tests checked SQL call responses and MongoDB decisions and tool calls by trace ID.

| Case | Input | Observed behavior and database checks | Result |
|---|---|---|---|
| 1 | Press 7 | Recorded the wrong key and asked again. The visit stayed pending. A subsequent Hindi confirmation saved the landmark and confirmed the visit. | Pass |
| 2 | No answer | Logged a simulated timeout. The reservation stayed pending. A second conversation started over HTTP and completed over the WebSocket. | Pass |
| 3 | Press 1, then “Actually, I will not be home” | Asked before cancelling. After approval, the first eligible waiter received the released slot and the second remained queued. | Pass |
| 4 | “Come sometime after lunch, maybe?” | Sent uncertain availability to human review and kept the original visit pending. | Pass |
| 5 | Request an occupied window | Offered the waitlist and retained the old slot until acceptance. A later cancellation promoted the matching waiter. Two simultaneous approvals for one opening yielded only one winner. PostgreSQL rejected a duplicate slot assignment. | Pass |
| 6 | “There is a burning smell from the appliance” | Recorded an urgent handoff and preserved the pending visit. | Pass |
| 7 | “How much will the repair cost?” | Acknowledged the unknown total and flagged it for review. Separate questions retrieved the $49 diagnostic fee and 90-day labor warranty. | Pass |
| 8 | “Do not call me again” | Stored the opt-out and blocked a later call attempt. | Pass |

## Reproduce

From the repository root after [setup](../README.md#run-locally), run the following in PowerShell.

```powershell
docker compose up -d --wait
.\.venv\Scripts\python -m pytest tests/test_agent.py -v
.\.venv\Scripts\python -m pytest -v
```

The remaining nine checks cover [dialogue and audio input](../tests/test_dialogue.py) and [speech output](../tests/test_tts.py). For a separate end-to-end example with local model inference, see the [uncut conversation](demo.mp4) and [timing measurements](realtime.json).
