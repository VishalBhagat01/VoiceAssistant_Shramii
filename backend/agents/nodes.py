import re

from langgraph.runtime import Runtime

from backend.config.settings import WINDOWS
from backend.database import visits as store
from backend.models.state import Context, State
from backend.services.extract import extract, period
from backend.services.knowledge import search, reply
from backend.services.dialogue import understand


MENU = "Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule."
ASK = {
    "problem": "What problem are you having with the appliance?",
    "landmark": "What's a nearby landmark?",
    "period": "Which window works for you? Morning, midday, afternoon or evening?",
    "cancel": "Should I cancel the visit and release the slot? Say yes or no.",
}
YES = {"yes", "yes please", "yes confirm", "confirm", "correct", "that's right",
       "yes that is correct", "yes that's correct", "yes that's right", "yes please confirm",
       "that works for me", "yes that works", "sounds good", "ok", "okay", "haan", "han", "हाँ", "हां", "जी", "ठीक है"}
NO = {"no", "no thanks", "no thank you", "nahi", "नहीं", "नही"}


def respond(phase, prompt, reason, result="active", **updates):
    return dict(phase=phase, prompt=prompt, reason=reason, result=result, route="end", **updates)


def finish(result, prompt, reason):
    return respond("done", prompt, reason, result)


def route(name, reason, **updates):
    return dict(route=name, reason=reason, **updates)


def identify(s: State, runtime: Runtime[Context]):
    v = runtime.context.v
    runtime.context.log("lookup_visit", customer=s["cid"], status=v["status"])
    if v["opted_out"] or v["status"] in ("waiting", "cancelled"):
        return finish("blocked", "This visit is unavailable for calls.", "Suppressed or inactive visit")
    if s["phase"] == "start":
        return respond("menu", f"Hi {v['name']}, this is Shramii about your {v['appliance']}. {MENU}",
                       "Opened simulated call", original=v["slot_id"])
    return {}


def collect(s: State, runtime: Runtime[Context]):
    if s["result"] != "active" or not s["text"]:
        return {"route": "end"}
    ctx = runtime.context
    v = ctx.v
    phase = s["phase"]
    raw = s["text"].strip()
    t = raw.lower().strip(".!? ।").replace("’", "'").replace(",", "")
    t = {"१":"1", "२":"2", "३":"3", "press one":"1", "press two":"2", "press three":"3",
         "press 1":"1", "press 2":"2", "press 3":"3"}.get(t,t)
    has = lambda pattern: re.search(pattern, t)
    details = s["details"].copy()
    if has("do not call|don.t call|stop calling|never call|opt out|फोन मत|कॉल मत|call mat"):
        store.opt_out(ctx.db, s["cid"])
        ctx.log("suppress_calls")
        return finish("opt_out", "I’ve stopped future calls. Your booking is unchanged.", "Customer withdrew consent")
    if has("burn|smoke|spar(k|king)|fire|urgent|emergency|gas leak|जलने|जल रहा|धुआ|आग|jalne"):
        return route("escalate", "Urgent appliance hazard")
    if s["original"] != v["slot_id"]:
        return route("escalate", "Booking changed during conversation")
    if t in ("no answer", "unanswered", "कोई जवाब नहीं"):
        return finish("no_answer", "No answer. The booking is unchanged.", "Simulated timeout")
    if has(r"wrong customer|not me|wrong person|not my|different address|weather|pizza|insurance|discount|install|buy a|sales|delivery|\brent\b|taxi|restaurant|plumbing|sell|tracking"):
        return route("escalate", "Outside booking scope")
    if has("human|manager|agent|refund|complaint|wrong number|wrong address|insaan|इंसान|गलत"):
        return route("escalate", "Human help requested or records disputed")
    if has("not be (?:at )?home|won.t be home|not home|away tomorrow|cannot be home|घर पर नहीं|ghar par nahi"):
        return respond("cancel", ASK["cancel"], "Customer will be absent")
    if has("maybe|unsure|possibly|whenever|anytime|no idea|sometime|not sure|don.t know|unclear|शायद|pata nahi|shayad"):
        return route("escalate", "Unclear availability")
    if t in ("repeat", "say that again", "please repeat", "could you repeat that"):
        return respond(phase, s["prompt"], "Repeated prompt")
    if has(r"(?:what time|when|what is my|what's my).*\b(?:visit|slot|appointment|scheduled|coming|time)\b") and not has("fee|cost|price|much|charge|prepare|warranty"):
        return booking_info(s, v)
    # Clear single-field replies need no model classification. Keep mixed turns on the full path.
    if phase == "menu" and re.fullmatch(
        r"(?:yes |sure |hey there yes )?(?:i(?:'d| would) (?:like|love) to |i want to |please )?"
        r"(?:keep|confirm) (?:my |the )?(?:appointment|visit|booking)(?: please)?", t
    ):
        return next_detail(details, v)
    if (phase == "problem" and not period(t) and not re.search(r"[,;?]", raw)
            and not has(r"\b(near|landmark|cancel|reschedule|cost|fee|price|charge|warranty|how|what|why|can|where|beside|opposite)\b")
            and has(r"\b(leaks?|leaking|rattl\w*|noise|noisy|drain\w*|spin\w*|cool\w*|heat\w*|broken|vibrat\w*|not working)\b")):
        details["problem"] = raw.rstrip(".")
        return next_detail(details, v)
    if phase == "period" and re.fullmatch(r"(?:the |tomorrow )?(?:morning|midday|afternoon|evening|सुबह|दोपहर|शाम)(?: please| works for me)?", t):
        details["period"] = period(t)
        return next_detail(details, v)
    if phase == "landmark" and has(r"^(near |next to |opposite |beside |across from |we live (?:right )?across from )") and not period(t):
        details["landmark"] = raw
        return next_detail(details, v)
    if has(r"\breschedule\b|समय बदल|time change") and not has("fee|price|cost"):
        details["move"] = True
        if period(t):
            details["period"] = period(t)
        else:
            details.pop("period", None)
        return next_detail(details, v)
    parsed = None
    if (phase in ("menu", "problem", "landmark", "period") and
            not t.isdigit() and t not in YES | NO | {"one","two","three","एक","दो","तीन",
            "cancel","cancel my visit","रद्द","कैंसल","same","same time","original","वही"} and
            not has(r"\b(fee|cost|price|pricing|charge|warranty|guarantee|cash|card|pay|payment|prepare)\b|वारंटी|कीमत|खर्च")):
        parsed = understand(ctx, phase, raw)
    if parsed:
        if parsed.intent == "urgent":
            return route("escalate", "Urgent appliance hazard")
        if parsed.intent == "human":
            return route("escalate", "Human help requested or records disputed")
        if parsed.intent == "booking":
            return booking_info(s, v)
        if parsed.intent == "repeat":
            return respond(phase, s["prompt"], "Repeated prompt")
        if parsed.intent == "greeting":
            return respond(phase, s["prompt"], "Greeting")
        if parsed.intent == "cancel":
            return respond("cancel", ASK["cancel"], "Verify cancellation request")
        if parsed.intent in ("confirm", "reschedule", "details"):
            fields = parsed.model_dump(exclude={"intent"}, exclude_none=True)
            if period(t):
                fields["period"] = period(t)
            if parsed.intent == "reschedule":
                details["move"] = True
                details.pop("period", None)
            if fields or parsed.intent != "details":
                details.update(fields)
                ctx.log("interpret", intent=parsed.intent, fields=fields)
                return next_detail(details, v)
    if has("कितने बजे|किस समय|कब आ|कहाँ|क्यों|कौन|क्या आप|कैसे") and not has("वारंटी|कितना|कीमत|खर्च"):
        return route("escalate", "No supported answer in the local guides")
    if has(r"\b(cost|costs|price|pricing|charge|fee|much|warranty|guarantee|pay|payment|prepare|cash|card|long|adult|how|why|what|can|who|when|where)\b|कितना|कीमत|वारंटी|खर्च|kitna|warranty") or raw.endswith("?"):
        query = t
        if has("वारंटी"):
            query = "warranty"
        if has("कितना|कीमत|खर्च|kitna"):
            query = "visit fee" if has("विजिट|visit|जांच") else "repair cost"
        unknown = (re.search("repair|total|final|fix", query) and
                   re.search("cost|much|price|charge|total", query) and
                   not re.search("start|minimum|labor|labour", query))
        hit = None if unknown else search.invoke(query)
        ctx.log("knowledge_search", source=hit["source"] if hit else None)
        if not hit:
            return route("escalate", "No supported answer in the local guides")
        return {"prompt": reply.format(answer=hit["answer"], prompt=s["prompt"].split(" • ")[-1]),
                "route": "end", "reason": hit["source"]}
    if t in ("2", "two", "दो", "cancel", "cancel my visit", "रद्द", "कैंसल"):
        return route("confirm", "Explicit cancellation", phase="cancel")
    if t in ("3", "three", "तीन", "reschedule", "change time", "बदलना है"):
        return respond("problem", ASK["problem"], "Requested a new time", details={"move": True})
    if phase in ("review", "cancel", "offer"):
        if t in YES:
            return route("waitlist" if phase == "offer" else "confirm", "Explicit approval")
        if t in NO:
            return respond("menu", "I’ve kept your original visit. "+MENU, "Declined change", details={})
        if phase == "offer" and period(t):
            details["period"] = period(t)
            return route("reschedule", "Requested another window", details=details)
        return route("escalate", "Approval unclear")
    if phase == "menu":
        if t in YES | {"1", "one", "एक", "पुष्टि"}:
            return respond("problem", ASK["problem"], "Started confirmation")
        if t.isdigit():
            if s["attempts"]:
                return route("escalate", "Repeated invalid key")
            return respond("menu", "That key isn’t valid. "+MENU, "Wrong key", attempts=1)
        if period(t):
            return respond("problem", ASK["problem"], "Recorded time request", details={"period": period(t)})
        return route("escalate", "Outside booking scope")
    if phase == "period" and t in ("same", "same time", "original", "वही"):
        details["period"] = v["period"]
    else:
        try:
            fields = extract(raw, phase).model_dump(exclude_none=True)
        except Exception:
            return route("escalate", "Detail extraction failed")
        ctx.log("extract_details", fields=fields)
        if not fields or t in YES | NO or t.isdigit():
            return route("escalate", "Could not extract details")
        details.update(fields)
    return next_detail(details, v)


def booking_info(s, v):
    return respond(s["phase"], f"Your {v['appliance']} visit is tomorrow, {WINDOWS[v['period']]}. "
                   + "• " + s["prompt"].split(" • ")[-1], "Appointment information")


def next_detail(details, v):
    for field in ("problem", "landmark", "period"):
        if field not in details:
            return respond(field, ASK[field], "Collecting "+field, details=details)
    if details.get("move") and details["period"] == v["period"]:
        return respond("period", "That’s the current slot. "+ASK["period"], "Same window", details=details)
    return route("reschedule", "Check availability", details=details)


def summary(v, d):
    problem = d["problem"].strip(" .,")
    landmark = d["landmark"].strip(" .,")
    return (f"{v['name']}, I have your {v['appliance']} repair at {v['address']}, "
            f"{landmark}. You reported: “{problem}”. "
            f"The visit would be tomorrow, {WINDOWS[d['period']]}")


def reschedule(s: State, runtime: Runtime[Context]):
    ctx, d = runtime.context, s["details"]
    available = store.free(ctx.db)
    ctx.log("availability", windows=list(available))
    if d["period"] != ctx.v["period"] and d["period"] not in available:
        alt = "Available instead: "+", ".join(available)+". " if available else "No other openings. "
        return respond("offer", f"That window is full. {alt}{summary(ctx.v,d)} if a slot opens. "
                       f"Join the {d['period']} waitlist and release your current slot? Say yes, no or another window.",
                       "Requested period full")
    return respond("review", summary(ctx.v,d)+". Is that correct? Say yes or no.", "Window available")


def waitlist(s: State, runtime: Runtime[Context]):
    ctx, d = runtime.context, s["details"]
    store.lock_schedule(ctx.db)
    if d["period"] in store.free(ctx.db):
        return reschedule(s, runtime)
    store.save_details(ctx.db, ctx.v["id"], d)
    promoted = store.assign(ctx.db, ctx.v, None, d["period"])
    ctx.log("enqueue", promoted_visit=promoted)
    return finish("waiting", "You’re on the waitlist. Your original slot was released.",
                  "Consented to wait for "+d["period"])


def confirm(s: State, runtime: Runtime[Context]):
    ctx, d = runtime.context, s["details"]
    store.lock_schedule(ctx.db)
    v = ctx.v
    if s["phase"] == "cancel":
        ctx.log("cancel", promoted_visit=store.cancel(ctx.db, v))
        return finish("cancelled", "Your visit is cancelled.", "Customer approved cancellation")
    slot = v["slot_id"] if d["period"] == v["period"] else store.free(ctx.db).get(d["period"])
    if not slot:
        return reschedule(s, runtime)
    store.save_details(ctx.db, ctx.v["id"], d)
    promoted = store.assign(ctx.db, v, slot)
    ctx.log("book", slot=slot, promoted_visit=promoted)
    return finish("confirmed", f"Confirmed for tomorrow, {WINDOWS[d['period']]}. Thank you!",
                  "Customer approved details and available window")


def escalate(s: State):
    msg = "I don’t know the answer. " if s["reason"].startswith("No supported") else ""
    if s["reason"].startswith("Urgent"):
        msg = "This sounds urgent. This simulation cannot dispatch help. "
    return finish("human", msg+"I’ve flagged this for human review.", s["reason"])
