"""Discovery Dojo (17 Dec 2026, Alf: "let's make this a sales tool built by you and workato recipes").

Two routes for the Workato recipes in project Dojo (the ElevenLabs key and Bob's bot token stay on the VPS, never in Workato):
  POST /dojo/agent   {prompt, first_message, gender?, prospect_id?}  -> PATCH the ONE fixed ElevenLabs agent with the new
                     persona (and a voice matching the persona's gender) -> {status, agent_id, talk_url, error}
  POST /dojo/notify  {chat_id, text}  -> Telegram sendMessage with Bob's bot; chat 1 = test, never sent (G119)
                     -> {status, sent, message_id, error}
The agent id lives in ~/workato/discovery-dojo/setup_state.json (setup.py creates the agent once)."""
import json
import os
import urllib.error
import urllib.request

STATE = os.path.expanduser("~/workato/discovery-dojo/setup_state.json")
KEYS = os.path.expanduser("~/larry-tier-routing/.env.tier-keys")
TEST_CHAT = "1"
VOICES = {"male": "iP95p4xoKVk53GoZ742B", "female": "XrExE9yKIg1WjnnlVkGX"}   # Chris / Matilda: conversational, middle-aged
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
    cfg = {"agent": {"prompt": {"prompt": prompt[:20000]}, "first_message": first[:600]}}
    if gender in VOICES:
        cfg["tts"] = {"voice_id": VOICES[gender]}
    s, r = _call("PATCH", f"https://api.elevenlabs.io/v1/convai/agents/{aid}", {"conversation_config": cfg},
                 {"xi-api-key": key})
    if s >= 300:
        return {"status": "failed", "agent_id": aid, "error": f"ElevenLabs PATCH {s}: {str(r)[:300]}"}
    return {"status": "ok", "agent_id": aid, "talk_url": TALK.format(aid), "error": ""}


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
