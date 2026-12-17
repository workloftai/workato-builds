"""Disco Dojo (17 Dec 2026, Alf: "let's make this a sales tool built by you and workato recipes").

Two routes for the Workato recipes in project Dojo (the ElevenLabs key and Bob's bot token stay on the VPS, never in Workato):
  POST /dojo/agent   {prompt, first_message, gender?, prospect_id?}  -> PATCH the ONE fixed ElevenLabs agent with the new
                     persona (and a random voice matching the persona's gender from voices.json, any English accent; 17 Dec,
                     Alf: "mix and match and randomise"; optional accent= or country= tilts the pick) -> {status, agent_id,
                     talk_url, voice, error}
  POST /dojo/pack    {prospect_id, chat?}  -> render the call pack PDF (~/workato/discovery-framework/build_call_pack.py, Alf's
                     large-type format) in the background and send it to chat (none or 1 = render only) -> {status, queued}
  POST /dojo/notify  {chat_id, text}  -> Telegram sendMessage with Bob's bot; chat 1 = test, never sent (G119)
                     -> {status, sent, message_id, error}
The agent id lives in ~/workato/discovery-dojo/setup_state.json (setup.py creates the agent once)."""
import json
import os
import random
import subprocess
import urllib.error
import urllib.request

STATE = os.path.expanduser("~/workato/discovery-dojo/setup_state.json")
KEYS = os.path.expanduser("~/larry-tier-routing/.env.tier-keys")
TEST_CHAT = "1"
VOICES = {"male": "iP95p4xoKVk53GoZ742B", "female": "XrExE9yKIg1WjnnlVkGX"}   # fallback if voices.json is missing: Chris / Matilda
POOL = os.path.expanduser("~/workato/discovery-dojo/voices.json")   # ElevenLabs library voices: voice_id, name, gender, accent
COUNTRY_ACCENT = {"germany": "german", "austria": "german", "switzerland": "german", "united kingdom": "british", "uk": "british",
                  "england": "british", "scotland": "scottish", "ireland": "irish", "sweden": "swedish", "norway": "swedish",
                  "denmark": "danish", "finland": "swedish", "netherlands": "dutch", "belgium": "dutch", "france": "french",
                  "italy": "italian", "spain": "spanish", "portugal": "portuguese", "poland": "polish", "czech republic": "czech",
                  "czechia": "czech"}
TALK = "https://elevenlabs.io/app/talk-to?agent_id={}"


def _env(name, files):
    for f in files:
        try:
            for line in open(os.path.expanduser(f)):
                k, _, v = line.strip().partition("=")
                if k == name and v:
                    return v.strip().strip('"')
        except OSError:
            pass
    return None


def _call(method, url, body=None, headers=None, timeout=30):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            t = r.read()
            return r.status, (json.loads(t) if t else {})
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:400]


def agent(req):
    prompt = str(req.get("prompt") or "").strip()
    first = str(req.get("first_message") or "").strip()
    if len(prompt) < 200 or not first:
        return {"status": "failed", "error": "need prompt (200+ chars) and first_message"}
    try:
        aid = json.load(open(STATE))["agent_id"]
    except Exception:
        return {"status": "failed", "error": "no agent yet: run ~/workato/discovery-dojo/setup.py"}
    key = _env("ELEVENLABS_API_KEY", [KEYS])
    if not key:
        return {"status": "failed", "error": "ElevenLabs key not found on the VPS"}
    gender = str(req.get("gender") or "").lower()
    accent = req.get("accent") or COUNTRY_ACCENT.get(str(req.get("country") or "").strip().lower())
    # 17 Dec: a pool voice the account can't use (shared-library voice not added) answers 400 voice_not_found; try another,
    # then the fixed pair, so one bad pool entry never blocks a call
    tried = set()
    for attempt in range(4):
        cfg = {"agent": {"prompt": {"prompt": prompt[:20000]}, "first_message": first[:600]}}
        voice = pick_voice(gender, accent) if attempt < 3 else ({"voice_id": VOICES[gender], "name": "fixed", "accent": "american"}
                                                                if gender in VOICES else None)
        if voice and voice["voice_id"] in tried and attempt < 3:
            continue
        if voice:
            tried.add(voice["voice_id"])
            cfg["tts"] = {"voice_id": voice["voice_id"]}
        s, r = _call("PATCH", f"https://api.elevenlabs.io/v1/convai/agents/{aid}", {"conversation_config": cfg},
                     {"xi-api-key": key})
        if not (s == 400 and "voice_not_found" in str(r)):
            break
    if s >= 300:
        return {"status": "failed", "agent_id": aid, "error": f"ElevenLabs PATCH {s}: {str(r)[:300]}"}
    return {"status": "ok", "agent_id": aid, "talk_url": TALK.format(aid),
            "voice": f"{voice['name'].split(' - ')[0].strip()} ({voice['accent']} accent)" if voice else "", "error": ""}


def pick_voice(gender, accent=None):
    """Random voice of the persona's gender (never a mismatch). A hinted accent wins half the time, so a German company often,
    not always, sounds German. Falls back to the fixed pair if the pool is missing."""
    if gender not in VOICES:
        return None
    try:
        pool = [v for v in json.load(open(POOL)) if v.get("gender") == gender and v.get("voice_id")]
    except Exception:
        pool = []
    if not pool:
        return {"voice_id": VOICES[gender], "name": "Chris" if gender == "male" else "Matilda", "accent": "american"}
    near = [v for v in pool if accent and v.get("accent") == str(accent).lower()]
    if near and random.random() < 0.5:
        return random.choice(near)
    accents = sorted({v["accent"] for v in pool})   # pick the accent first, so accents with more voices don't dominate
    a = random.choice(accents)
    return random.choice([v for v in pool if v["accent"] == a])


PACK = os.path.expanduser("~/workato/discovery-framework/build_call_pack.py")


def pack(req):
    """Returns at once (the render takes ~15 s, longer than the recipe should wait); the PDF follows on Telegram."""
    pid = str(req.get("prospect_id") or "").strip()
    if not pid.startswith("p-"):
        return {"status": "failed", "queued": False, "error": "need prospect_id"}
    chat = str(req.get("chat") or "").strip()
    cmd = ["python3", PACK, pid] + (["--send", chat] if chat else [])
    log = open(os.path.expanduser("~/workato/discovery-framework/packs/pack.log"), "a")
    subprocess.Popen(cmd, cwd=os.path.dirname(PACK), stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    return {"status": "ok", "queued": True, "error": ""}


def notify(req):
    chat = str(req.get("chat_id") or "").strip()
    text = str(req.get("text") or "").strip()
    if not chat or not text:
        return {"status": "failed", "sent": False, "error": "need chat_id and text"}
    if chat == TEST_CHAT:
        return {"status": "ok", "sent": False, "message_id": "", "error": ""}
    tok = _env("TELEGRAM_BOT_TOKEN", ["~/.claude/channels/telegram/.env"]) or _env("LARRY_BOT_TOKEN", ["~/larry-automations/.env"])
    if not tok:
        return {"status": "failed", "sent": False, "error": "bot token not found on the VPS"}
    out = {"status": "ok", "sent": True, "message_id": "", "error": ""}
    for i in range(0, len(text), 4000):   # Telegram caps a message at 4096 chars
        s, r = _call("POST", f"https://api.telegram.org/bot{tok}/sendMessage",
                     {"chat_id": chat, "text": text[i:i + 4000], "disable_web_page_preview": True})
        if s >= 300 or not (isinstance(r, dict) and r.get("ok")):
            return {"status": "failed", "sent": False, "error": f"Telegram {s}: {str(r)[:200]}"}
        out["message_id"] = str(r["result"]["message_id"])
    return out
