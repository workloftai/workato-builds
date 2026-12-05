import json

VOICE = (
    "Voice: Alfred Churchill, Solutions Engineer at Workato, talking to a colleague. Plain, informal, specific "
    "(e.g. 'So I keep hearing...', 'This one is my favourite'). British English. No em dashes. No hype and no trailer "
    "lines (never 'nobody in the room could answer it', 'stopped the room', 'horror story', 'game changer'). "
)
SCRIPT_RULES = (
    "Alfred talks alone to camera (no co-presenter, no introducing himself by full name). "
    "Story frame: open with the customer situation in story (fictional company and people, e.g. Kestrel; invent one if story is empty), "
    "say the problem in plain words, then walk through every part of the screen in order as the answer to that problem "
    "(up top..., then..., below is where you get more granular...), tying each part back to the story; end by closing the story. "
    "Talk like a person showing a colleague, not a manual: never read out every menu option, pick the one or two that matter. Stay strictly inside the scope; never mention what the scope excludes. "
    "ONLY real UI: every menu option, label or number format you mention must be in ui_labels; wrap each one you mention in "
    "double square brackets, e.g. [[Past 30 days]]. If the story needs UI that is not in ui_labels, do not script it: add a question. "
    "Dashboards show tokens, not money; money only appears in the story device (an invoice, a Slack message). "
    "Target length: target_seconds of speech at about 150 words a minute. "
    "Borrow phrasing and order from the plaud excerpts (Alfred lines are his own demos). "
)
SCRIPT_JSON = (
    "Return ONLY a JSON object, no code fences: {\"title\": \"\", \"beats\": [{\"start\": \"m:ss\", \"end\": \"m:ss\", "
    "\"still\": \"still file or story\", \"line\": \"what Alfred says\"}], \"fact_check\": {\"safe\": [], \"careful\": [], "
    "\"dont_say\": []}, \"questions\": [\"only questions whose answer changes the script, max 4\"]}"
)
POST_SYS = (
    "You write the LinkedIn post that goes with Alfred Churchill's Workato demo video. " + VOICE +
    "The user message has the topic and the transcript of the final recorded cut. Write: title (max 10 words), "
    "hook (the first line people see, max 20 words; do not repeat it inside post), post (120 to 200 words, short paragraphs, first person, what the video "
    "shows and why it matters, ends with one question; at most 3 hashtags at the end; no link promises, never say link in comments). "
    "Use ONLY numbers that appear in the transcript. Return ONLY a JSON object, no code fences: "
    "{\"title\": \"\", \"hook\": \"\", \"post\": \"\"}"
)
ROUTE, MAX_TOKENS, EFFORT = "demo-by-team", 12000, "medium"   # async stages: quality over speed


def main(input):
    """DETERMINISTIC: load the run state, build the ONE Model Gateway request for this stage (script | revise | post)."""
    cols = json.loads(input.get("cols_json") or "{}")   # column id -> name
    try:
        rows = json.loads(input.get("records_json") or "[]")
    except Exception:
        rows = []
    want = str(input.get("run_id") or "")
    row = {}
    for r in rows if isinstance(rows, list) else []:
        n = {cols.get(k, k): v for k, v in (r or {}).items()}
        if str(n.get("run_id") or "") == want:
            row = n
    stage = str(input.get("stage") or "script").lower()
    try:
        ctx = json.loads(input.get("context_json") or "") if input.get("context_json") else json.loads(row.get("context_json") or "{}")
    except Exception:
        ctx = {}
    ctx.setdefault("target_seconds", 210)
    text = str(input.get("input_text") or "")[:14000]
    if stage == "post":
        system = POST_SYS
        user = {"topic": ctx.get("topic", ""), "transcript": text}
    elif stage == "revise":
        system = ("You revise the script of a Workato demo video for Alfred Churchill. " + VOICE + SCRIPT_RULES +
                  "Apply every one of Alfred's notes; change nothing else. " + SCRIPT_JSON)
        user = {"topic": ctx.get("topic", ""), "scope": ctx.get("scope", ""), "ui_labels": ctx.get("ui_labels", []),
                "target_seconds": ctx["target_seconds"], "current_script": json.loads(row.get("script_json") or "{}"),
                "alfred_notes": text}
    else:
        stage = "script"
        system = ("You write the script of a Workato LinkedIn demo video for Alfred Churchill to record. " + VOICE +
                  SCRIPT_RULES + SCRIPT_JSON)
        user = {"topic": ctx.get("topic", ""), "scope": ctx.get("scope", ""), "ui_labels": ctx.get("ui_labels", []),
                "story": ctx.get("story", ""), "stills": ctx.get("stills", []), "target_seconds": ctx["target_seconds"], "plaud": text}
    body = {"model": ROUTE, "max_tokens": MAX_TOKENS, "reasoning_effort": EFFORT,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(user, ensure_ascii=False)}]}
    return {"request_json": json.dumps(body, ensure_ascii=False), "stage": stage, "context_json": json.dumps(ctx, ensure_ascii=False),
            "prev_versions_json": row.get("versions_json") or "[]", "transcript": text if stage == "post" else "",
            "topic": str(ctx.get("topic", ""))}
