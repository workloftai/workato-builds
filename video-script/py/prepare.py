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
    "IMPACT (hard rule): include one short beat on what this means to an enterprise, money saved and risk mitigated, WITH numbers. "
    "Use only numbers from the context field impact (sourced studies) or clearly illustrative sums built from them (say 'roughly' and keep the sum simple). "
    "SIGN-OFF (hard rule): the very last line of the script ends with exactly: If you liked this one, give it a like, and I'll see you on the next one. It is spoken over the final scene; never plan a separate end-card slide for it. "
)
SIGNOFF_RULE = ("SIGN-OFF (hard rule): the very last line of the script ends with exactly: If you liked this one, give it a like, and I'll see you on the next one. It is spoken over the final scene; never plan a separate end-card slide for it. ")
# Presentation mode (Alf, 9 Dec 2026, Berner talk track): context mode="presentation" = a live deck, not a video.
PRESENT_RULES = (
    "Alfred presents a slide deck LIVE to a customer, with colleagues in the room. Write ONE beat per slide, in slide order: "
    "still = the slide key from ui_labels order (slide1, slide2, ...), or the segment name given in the input for a no-slide segment "
    "(e.g. a screen share). Talk naturally, as he would walk the room through it; never read a slide title out like a label "
    "('On Title you see', 'So, What you shared with us'). Use the customer's people by name where the speaker notes do, and keep "
    "the questions from the speaker notes. ONLY figures that are on the slides or in the input; never do money maths and never "
    "invent savings, rates or totals. No impact beat, no sign-off, no 'like and subscribe', no camera talk. "
    "Target: target_seconds of Alfred talking (the rest of the meeting is conversation). "
)
SCRIPT_JSON = (
    "Return ONLY a JSON object, no code fences: {\"title\": \"\", \"beats\": [{\"start\": \"m:ss\", \"end\": \"m:ss\", "
    "\"still\": \"still file or story\", \"line\": \"what Alfred says\"}], \"fact_check\": {\"safe\": [], \"careful\": [], "
    "\"dont_say\": []}, \"questions\": [\"only questions whose answer changes the script, max 4\"]}"
)
CAPTION_EXAMPLES = __CAPTION_EXAMPLES__   # Alf's real captions (caption_examples.json); new approved ones get added there
POST_SYS = (
    "You write the LinkedIn caption for Alfred Churchill's video, in HIS voice. Match the tone, rhythm and format of his real captions below "
    "exactly: a short, punchy, conversational hook (a relatable moment, a bold claim or a mini story with real times and numbers), then one line "
    "that sets up the video and ends with an emoji pointer like 👇; optionally a friendly opener like 'Happy Friday everyone ✨' or a 3-word "
    "punchline ('Governed. Auditable. Done ✅'). Two short beats in total, each its own paragraph, 1 to 2 emojis, plain everyday words, never "
    "describe the video ('I show what...'), never corporate. No hashtags (added in code). No em dashes. Use ONLY numbers that appear in the transcript. "
    "HIS REAL CAPTIONS: " + " ||| ".join(e["caption"].replace("\n", " / ") for e in CAPTION_EXAMPLES) + ". "
    "The user message has the topic and the transcript of the final cut. Also write a title (max 10 words). Return ONLY a JSON object, no code fences: "
    "{\"title\": \"\", \"hook\": \"\", \"post\": \"\"} where post holds the whole caption (use \\n\\n between paragraphs) and hook is empty."
)
GLOSSARY = ["AIRO (never Aero, Arrow, Airo)", "Workato", "Genie", "Agent Studio", "Model Gateway", "MCP", "MCP Gateway",
            "Control Plane", "Kestrel", "Data masked", "Recipe", "OPA"]
PROOF_SYS = (
    "You proof-read the transcript of a spoken Workato demo video by Alfred Churchill before it becomes captions. British English. "
    "NEVER change meaning and NEVER reword speech: the words must still match what was said. You may only fix: product and brand names "
    "(use the glossary), spelling, British spelling (per cent, -ise, colour), number style (words for spoken numbers under one hundred in "
    "prose, consistent throughout; keep clock times like 8:58 as spoken), hyphenation (e.g. real-looking), punctuation and sentence breaks. "
    "Each fix is the SHORTEST exact phrase (one to eight words) that contains the error, never a whole sentence, and keeps sentence-start capitals (Twenty-two, not twenty-two). Never list a fix that changes nothing. "
    "Use the approved script to see which words were intended. Wherever the transcript differs from the approved script in meaning (e.g. 'text free' vs 'free text', a missing word, a wrong number), that is a slip: ask, don't fix. "
    "If the speaker said a wrong or unclear word (a slip), do NOT fix it: put it "
    "in questions with a suggestion. Return ONLY a JSON object, no code fences: {\"fixes\": [{\"from\": \"exact text in the transcript\", "
    "\"to\": \"corrected text\", \"why\": \"short reason\"}], \"questions\": [{\"text\": \"exact text\", \"suggestion\": \"\", "
    "\"why\": \"\"}], \"corrected_transcript\": \"full transcript with the fixes applied\"}"
)
ROUTE, MAX_TOKENS, EFFORT = "alf-builds", 12000, "low"   # 8 Dec (Optimiser #6): medium let long stages pass 60 s, the route fell back to Haiku, which rejects reasoning_effort (400). Low for every stage (G31).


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
    except Exception as e:
        # 14 Dec 2026: a 10k-char context was cut by the data table's text limit, so revise silently ran with ctx = {} (no scope,
        # no impact, no mode). Fail loudly instead: the fix is a shorter context.
        raise ValueError(f"run context is unreadable ({len(str(row.get('context_json') or ''))} chars stored; keep context_json "
                         f"under ~9,000 characters): {e}")
    ctx.setdefault("target_seconds", 210)
    text = str(input.get("input_text") or "")[:14000]
    if stage == "proof":
        system = PROOF_SYS
        try:
            approved = json.loads(row.get("script_json") or "{}")
            approved = " ".join(str(b.get("line", "")) for b in approved.get("beats", []))
        except Exception:
            approved = ""
        user = {"topic": ctx.get("topic", ""), "glossary": GLOSSARY, "approved_script": approved[:6000], "transcript": text}
    elif stage == "post":
        system = POST_SYS
        user = {"topic": ctx.get("topic", ""), "transcript": text}
    elif stage == "revise" and ctx.get("mode") == "presentation":
        system = ("You revise Alfred Churchill's talk track for a live customer presentation. " + VOICE + PRESENT_RULES +
                  "Apply every one of Alfred's notes; change nothing else. " + SCRIPT_JSON)
        user = {"topic": ctx.get("topic", ""), "scope": ctx.get("scope", ""), "slides": ctx.get("ui_labels", []),
                "target_seconds": ctx["target_seconds"], "current_script": json.loads(row.get("script_json") or "{}"),
                "alfred_notes": text}
    elif stage == "revise":
        system = ("You revise the script of a Workato demo video for Alfred Churchill. " + VOICE + SCRIPT_RULES +
                  "Apply every one of Alfred's notes; change nothing else. " + SCRIPT_JSON)
        user = {"topic": ctx.get("topic", ""), "scope": ctx.get("scope", ""), "ui_labels": ctx.get("ui_labels", []),
                "target_seconds": ctx["target_seconds"], "current_script": json.loads(row.get("script_json") or "{}"),
                "impact": ctx.get("impact", []), "wording_rules": ctx.get("wording_rules", []), "alfred_notes": text}
    elif ctx.get("mode") == "presentation":
        stage = "script"
        system = ("You write Alfred Churchill's spoken talk track for a live customer presentation of a slide deck. " + VOICE +
                  PRESENT_RULES + SCRIPT_JSON)
        user = {"topic": ctx.get("topic", ""), "scope": ctx.get("scope", ""), "slides": ctx.get("ui_labels", []),
                "story": ctx.get("story", ""), "target_seconds": ctx["target_seconds"], "deck_and_notes": text}
    else:
        stage = "script"
        system = ("You write the script of a Workato LinkedIn demo video for Alfred Churchill to record. " + VOICE +
                  SCRIPT_RULES + SCRIPT_JSON)
        user = {"topic": ctx.get("topic", ""), "scope": ctx.get("scope", ""), "ui_labels": ctx.get("ui_labels", []),
                "story": ctx.get("story", ""), "stills": ctx.get("stills", []), "target_seconds": ctx["target_seconds"], "plaud": text,
                # 14 Dec 2026: these three never reached the model, so the IMPACT rule had no numbers to use ("no impact supplied")
                "impact": ctx.get("impact", []), "wording_rules": ctx.get("wording_rules", []),
                "facts_from_the_real_run": ctx.get("facts_from_the_real_run", [])}
    if ctx.get("mode") == "direct" and stage in ("script", "revise"):
        # direct mode (14 Dec 2026, partner video for Lars): a video sent straight to people, not a LinkedIn post: no like sign-off
        system = system.replace(SIGNOFF_RULE, "NO SIGN-OFF: this video is sent directly to people, not posted; end on the close, never 'give it a like'. ")
    # proof: low effort (7 Dec). At medium the route's primary model passes 60 s and falls back to Haiku, which rejects reasoning_effort.
    body = {"model": ROUTE, "max_tokens": MAX_TOKENS, "reasoning_effort": EFFORT,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(user, ensure_ascii=False)}]}
    return {"request_json": json.dumps(body, ensure_ascii=False), "stage": stage, "context_json": json.dumps(ctx, ensure_ascii=False),
            "prev_versions_json": row.get("versions_json") or "[]", "transcript": text if stage in ("post", "proof") else "",
            "topic": str(ctx.get("topic", ""))}
