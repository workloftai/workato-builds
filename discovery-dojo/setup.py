#!/usr/bin/env python3
"""One-off setup for Disco Dojo (17 Dec 2026). Idempotent; state in setup_state.json.

  1 Workato project "Dojo" (added to the daily Health check), data tables dojo_rubric, dojo_prospects, dojo_sessions (G19)
  2 seed dojo_rubric from ~/workato/DISCOVERY-QUESTIONS.md house style (rules only: the bank names real accounts, so it stays out)
  3 the ONE ElevenLabs agent "Disco Dojo prospect" (public, no auth, so the talk-to link works; 20 min max)
  4 the workspace post-call webhook -> Workato webhook suffix dojo_call with ?s=<secret> (G116: Workato drops the HMAC header),
    attached to the agent for transcript events

Run: envq run -f ~/larry-tier-routing/.env.tier-keys -f ~/workato/discovery-dojo/.env -- python3 setup.py"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.expanduser("~/workato/build-ledger"))
import wkapi  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SF = os.path.join(HERE, "setup_state.json")
st = json.load(open(SF)) if os.path.exists(SF) else {}
save = lambda: json.dump(st, open(SF, "w"), indent=1)
XI = os.environ.get("ELEVENLABS_API_KEY") or sys.exit("run under envq: ELEVENLABS_API_KEY missing")
SECRET = os.environ.get("DOJO_WEBHOOK_SECRET") or sys.exit("run under envq: DOJO_WEBHOOK_SECRET missing")
WEBHOOK = f"https://webhooks.workato.com/webhooks/rest/<your-workspace-webhook-uuid>/dojo_call?s={SECRET}"   # G117


def items(path):
    s, r = wkapi.call("GET", path)
    return r.get("items", r.get("data", r)) if isinstance(r, dict) else r


def xi(method, path, body=None):
    req = urllib.request.Request("https://api.elevenlabs.io" + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"xi-api-key": XI, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read()
            return r.status, (json.loads(t) if t else {})
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:500]


# 1 project + tables
if "folder_id" not in st:
    have = [f for f in items("/api/folders?per_page=100") if f["name"] == "Dojo"]
    if have:
        st["folder_id"] = have[0]["id"]
    else:
        s, r = wkapi.call("POST", "/api/folders", {"name": "Dojo"}); assert s < 300, r
        st["folder_id"] = r["id"]
    save(); print("project Dojo", st["folder_id"])
    hc = os.path.expanduser("~/workato/health-check/config.json")
    c = json.load(open(hc)); c["folder_ids"] = sorted(set((c.get("folder_ids") or [c["folder_id"]]) + [st["folder_id"]]))
    json.dump(c, open(hc, "w"), indent=1)

S = lambda *names: [{"type": "string", "name": n, "optional": n != names[0]} for n in names]
TABLES = {"dojo_rubric": S("key", "rule", "good_looks_like", "position"),
          "dojo_prospects": S("prospect_id", "created", "product", "industry", "difficulty", "company", "persona", "brief",
                              "prospect_json", "talk_url", "status", "job_id"),
          "dojo_sessions": S("conversation_id", "created", "prospect_id", "company", "duration_secs", "metrics_json", "scores_json",
                             "overall", "pains_uncovered", "fixes", "best_quote", "worst_quote", "scorecard", "transcript", "chat",
                             "ai_path", "job_id"),
          # 17 Dec: state for [GW] SCH | Model Gateway watch (one row = the day the gateway came back; then the watch goes quiet)
          "gateway_watch": S("back_at", "status_code", "job_id"),
          # 17 Dec: solution-matching drill. dojo_catalogue = the Solution Mapper product cards (seeded by drill_seed.py);
          # dojo_drills = each drill's scenarios with the hidden answers (the scorer reads the newest)
          "dojo_catalogue": S("card_id", "name", "category", "one_liner", "problems", "signals", "pairs_with", "caveats", "give_aways"),
          "dojo_drills": S("drill_id", "created", "level", "area", "rounds_json", "status", "job_id")}
for name, schema in TABLES.items():
    if name in st:
        continue
    s, r = wkapi.call("POST", "/api/data_tables", {"name": name, "folder_id": st["folder_id"], "schema": schema})
    assert s < 300, r
    st[name] = r["data"]["id"]; save(); print("table", name, st[name])

# 2 rubric (house style from DISCOVERY-QUESTIONS.md, rules 1-8 + the open-with-WHERE rule + earning the screen)
RUBRIC = [
    ("short_open", "Short and open. One idea per question; if it needs a comma and a clause, cut it.",
     "Questions like 'Tell me how you're managing MCPs today.' Starts with what, how, where, tell me, walk me through."),
    ("where_before_how", "Open with WHERE, not HOW: 'Tell me where you're using AI agents today' gets a business answer; "
     "'how are you building agents' gets a technical one. Ask how later.",
     "The first real question is about where or what in the business, not tools or frameworks."),
    ("conversation_not_survey", "Sound like a conversation, not a survey: plain words like 'tell me about', 'how's that working', "
     "'what about'. No jargon unless they used it first.", "Follow-ups build on what the buyer just said; no checklist feel."),
    ("confirm_then_open", "Confirm, then open: 'Can I confirm you're...' is fine to check a fact, but always follow it straight "
     "away with an open question. Never leave a yes/no hanging.", "Every closed question is followed by an open one."),
    ("one_then_silence", "One question, then silence. Don't stack questions. Let them talk.",
     "One question mark per turn; the buyer talks more than the seller."),
    ("pain_before_product", "Pain before product. Don't pitch, demo or share the screen until they've said the pain out loud.",
     "No product names or features until the buyer has named a problem in their own words."),
    ("listen_and_play_back", "Listen for the phrases that earn the demo, and play the pain back ('So identity's a service account "
     "today and the trace stops at the model call. Fair?').", "Uses the buyer's own words back to them; picks up hedges."),
    ("use_their_facts", "Use their facts: name their systems, entities and initiatives so the question feels made for them.",
     "Mentions the buyer's systems or projects by name in later questions."),
    ("bridge", "Earn the screen, then bridge in one line ('Can I show you how we handle exactly that?'), after at least two signals "
     "(they name a pain, ask how others do it, or hedge).", "A single short bridge line after the pain is clear, not before."),
    ("honest_numbers", "Use only measured numbers. Never present a target, an internal figure or a composite story as proof. "
     "Hybrid, never 'we beat native'.", "No invented percentages or savings; claims are bounded."),
]
if not st.get("rubric_seeded"):
    tid = st["dojo_rubric"]
    for i, (k, rule, good) in enumerate(RUBRIC, 1):
        s, r = wkapi.call("POST", f"https://data-tables.workato.com/api/v1/tables/{tid}/records",
                          {"document": {"key": k, "rule": rule, "good_looks_like": good, "position": f"{i:02d}"}})   # G43
        assert s < 300, (k, s, str(r)[:300])
    st["rubric_seeded"] = len(RUBRIC); save(); print("rubric rows", len(RUBRIC))

# 3 the agent
if "agent_id" not in st:
    body = {"name": "Disco Dojo prospect",
            "conversation_config": {
                "agent": {"prompt": {"prompt": "You are a busy IT leader taking a short discovery call from a software seller. "
                                               "Stay in role. Answer briefly. This placeholder is replaced before each session."},
                          "first_message": "Hi, it's a busy day, so let's keep it to twenty minutes. What did you want to talk about?",
                          "language": "en"},
                "tts": {"voice_id": "iP95p4xoKVk53GoZ742B"},
                "conversation": {"max_duration_seconds": 1200},
                "turn": {"turn_timeout": 10, "turn_eagerness": "patient"}},
            "platform_settings": {"auth": {"enable_auth": False}}}
    s, r = xi("POST", "/v1/convai/agents/create", body)
    assert s < 300, (s, r)
    st["agent_id"] = r["agent_id"]; save(); print("agent", st["agent_id"])

# 4 the post-call webhook
if "webhook_id" not in st:
    s, r = xi("POST", "/v1/workspace/webhooks", {"settings": {"auth_type": "hmac", "name": "Disco Dojo -> Workato", "webhook_url": WEBHOOK}})
    assert s < 300, (s, r)
    st["webhook_id"] = r.get("webhook_id") or r.get("id"); save(); print("webhook", st["webhook_id"], "keys:", sorted(r))
if not st.get("webhook_attached"):
    s, r = xi("PATCH", f"/v1/convai/agents/{st['agent_id']}",
              {"platform_settings": {"workspace_overrides": {"webhooks": {"post_call_webhook_id": st["webhook_id"], "events": ["transcript"]}}}})
    assert s < 300, (s, r)
    st["webhook_attached"] = True; save(); print("webhook attached to agent")
print(json.dumps(st))
