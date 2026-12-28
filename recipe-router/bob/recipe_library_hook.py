#!/usr/bin/env python3
"""UserPromptSubmit hook (16 Dec 2026, router added 28 Dec 2026): check the recipe library BEFORE acting.

Telegram and web channel messages go to the Recipe Router first (Workato, POST /recipe-router-v1/route, 4 s total deadline,
one quick retry on the API's intermittent fast 401; an unknown verdict counts as a failure): it says USE / CHANGE / NEW / NONE with the recipe, how to run it and a one-line reason,
and that verdict is injected. The verdict, its correlation id, the session id and the chat id are saved to
~/.bob-route/latest.json for the reply guard
(~/.claude/hooks/telegram_reply_guard.py, first reply must start with a 'Recipe:' line) and the NEW/CHANGE gate
(~/.claude/hooks/recipe_route_gate.py). On any router failure, and for every other prompt, the keyword matcher below runs
unchanged. Matches Alfred's message against ~/workato/recipe-library/library.json and injects the recipe to use, how to run it,
and the richest 'wow' format. Mandate (Alf, 16 Dec): dazzle, amaze, delight colleagues, partners and clients; words are the last
resort. Never blocks; fails open and silent. Companion gate: ~/.claude/hooks/recipe_first_gate.py."""
import json, os, re, sys, time
LIB = os.path.expanduser("~/workato/recipe-library/library.json")
ROUTER_DIR = os.path.expanduser("~/workato/recipe-router")
STATE = os.path.expanduser("~/.bob-route/latest.json")
BUDGET = 4.0   # seconds for the router, all tries included; the keyword matcher takes over after that
CHANNEL = re.compile(r'<channel source="[^"]*(telegram|web)[^"]*"[^>]*>(.*?)</channel>', re.S)
ASK = re.compile(r"\b(make|build|create|draft|write|send|prepare|put together|design|do me|give me|need|can you|could you)\b")
DAZZLE = ("DAZZLE CHECK (Alf, 16 Dec) - answer these before producing anything, and say them in the reply in one line each:\n"
          "  1. Who is the audience? (role, company, what they already know or have seen)\n"
          "  2. How do we dazzle them? (the one thing that would make them say 'wow' - a live demo, motion, their own data/story, a surprise)\n"
          "  3. Which recipe and format delivers that? (from the matches below, or the Recipe Recipe if none fits)\n")
FIRST_LINE = {"USE": "Recipe: {recipe}", "CHANGE": "Recipe: {recipe} (changing it)", "NEW": "Recipe: new, running the Recipe Recipe",
              "NONE": "No recipe: <question / chat / decision>"}


def out(ctx):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}}))


def save(state):
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        tmp = STATE + ".tmp"
        json.dump(state, open(tmp, "w"))
        os.replace(tmp, STATE)
    except Exception:
        pass


VERDICTS = ("USE", "CHANGE", "NEW", "NONE")


def route(message, source):
    """The router's verdict, or None on any failure. BUDGET is a total deadline for everything (both tries, connect, every
    read): the request runs in a daemon thread and is abandoned when the deadline passes, so a slow trickle can't hold the hook."""
    import threading, urllib.request, urllib.error
    key = open(os.path.join(ROUTER_DIR, ".api_key")).read().strip()
    base = os.environ.get("RECIPE_ROUTER_URL", "https://apim.workato.com/<your-api-handle>/recipe-router-v1")
    cid = f"rt-{int(time.time() * 1000)}-{os.urandom(2).hex()}"
    body = json.dumps({"text": message[:1500], "source": source, "correlation_id": cid}).encode()
    deadline = time.time() + BUDGET
    box = {}

    def work():
        for _ in range(2):
            left = deadline - time.time()
            if left < 0.5:
                return
            try:
                req = urllib.request.Request(f"{base}/route", data=body, method="POST",
                                             headers={"Content-Type": "application/json", "API-TOKEN": key})
                with urllib.request.urlopen(req, timeout=left) as r:
                    box["v"] = json.loads(r.read() or b"{}")
                return
            except urllib.error.HTTPError as e:
                if e.code != 401:   # the API's intermittent fast 401 is worth one retry (G166); anything else is not
                    return
            except Exception:
                return

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(max(0.0, deadline - time.time()))
    v = box.get("v") if not t.is_alive() else None
    if not isinstance(v, dict) or v.get("status") != "ok" or v.get("verdict") not in VERDICTS:
        return None   # failed, too slow, or an unknown verdict (e.g. MAYBE): fall back, enforce nothing
    return v


def keyword_match(text):
    lib = json.load(open(LIB))
    hits = []
    for r in lib:
        score = sum(len(k) for k in r["keywords"] if re.search(r"(?<![a-z])" + re.escape(k.lower()) + r"(?![a-z])", text))
        if score: hits.append((score, r))
    hits.sort(key=lambda x: -x[0])
    lines = []
    for _, r in hits[:3]:
        lines.append(f"🧰 RECIPE MATCH: {r['name']} ({r['project']}). For: {r['for']}\n   Run: {r['run']}" + (f"\n   Wow: {r['wow']}" if r.get("wow") else ""))
    if lines:
        out("<recipe_library>\n" + DAZZLE + "Use OUR recipe for this, not a hand-built version (HARD rule, repeated 3x). Mandate: dazzle, amaze, delight; "
            "pick the richest format we can make (deck with motion, GIF, live demo, video) over a block of words.\n" + "\n".join(lines) + "\n</recipe_library>")
    elif ASK.search(text):
        out("<recipe_library>\n" + DAZZLE + "No recipe matched by keyword. Before producing anything for someone, check ~/workato/recipe-library/library.json "
            "for a recipe that fits; if none does, run the Recipe Recipe first (/recipe). Mandate: dazzle, amaze, delight, not just words.\n</recipe_library>")


def main():
    payload = json.load(sys.stdin)
    prompt = payload.get("prompt") or ""
    ch = CHANNEL.search(prompt)
    if ch:
        message = re.sub(r"\s+", " ", ch.group(2)).strip()
        v = None
        try:
            v = route(message, os.environ.get("RECIPE_ROUTER_SOURCE") or ch.group(1))   # telegram or web; tests set test
        except Exception:
            v = None
        if v:
            verdict, recipe = v["verdict"], v.get("recipe") or ""
            chat = re.search(r'chat_id="([^"]*)"', ch.group(0))
            save({"correlation_id": v.get("correlation_id") or "", "verdict": verdict, "recipe": recipe, "ts": time.time(),
                  "acknowledged": False, "message": message[:300], "session_id": payload.get("session_id") or "",
                  "channel": ch.group(1), "chat_id": chat.group(1) if chat else ""})   # the guard and gate enforce only here
            first = FIRST_LINE[verdict].format(recipe=recipe)
            block = (f"<recipe_router>\nRECIPE ROUTER VERDICT (Workato, before you act): {verdict}"
                     + (f": {recipe}" + (f" ({v.get('project')})" if v.get("project") else "") if recipe else "")
                     + f"\nReason: {v.get('reason')}\n"
                     + (f"How to run: {v.get('run')}\n" if v.get("run") else "")
                     + f"correlation_id: {v.get('correlation_id')}\n"
                     f"Your first substantive reply to Alfred must start with a line like '{first}'. If you are not following the verdict, "
                     "say what you are doing instead on that line (it is recorded as an override).\n"
                     + (DAZZLE if verdict in ("USE", "CHANGE", "NEW") else "")
                     + "</recipe_router>")
            out(block)
            return
        save({"correlation_id": "", "verdict": "", "recipe": "", "ts": time.time(), "acknowledged": True, "fallback": True,
              "session_id": payload.get("session_id") or ""})
    keyword_match(prompt.lower())


try:
    main()
except Exception:
    sys.exit(0)
