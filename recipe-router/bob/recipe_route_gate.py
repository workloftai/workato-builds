#!/usr/bin/env python3
"""Recipe-route gate (28 Dec 2026, Recipe Router; Alf: "Not sure why you would assume this wouldn't be a recipe. Concerning").
PreToolUse on Write and Edit. While the Recipe Router's latest verdict (~/.bob-route/latest.json, from
~/workato/recipe-library/hook.py) is NEW or CHANGE and the Recipe Recipe has not run since that verdict (newest file in
~/workato/recipe-recipe/runs older than the verdict), creating a new .py or .sh file outside ~/workato/ and ~/.claude/ is denied, in the session that received the verdict
and for 2 hours after it:
the job is a recipe, so plan it with the Recipe Recipe first. Editing an existing file is not blocked.
Override, when it genuinely isn't recipe work: put '# recipe-override: <reason>' in the file content (logged to
~/.bob-route/overrides.jsonl). Fails open on any error. Companion: recipe_first_gate.py (decks)."""
import glob, json, os, re, sys, time

STATE = os.path.expanduser("~/.bob-route/latest.json")
RUNS = os.path.expanduser("~/workato/recipe-recipe/runs")
OVERRIDES = os.path.expanduser("~/.bob-route/overrides.jsonl")
ALLOWED = (os.path.expanduser("~/workato/"), os.path.expanduser("~/.claude/"))
EXPIRE_S = 2 * 3600


def main():
    p = json.load(sys.stdin)
    if p.get("tool_name") not in ("Write", "Edit"):
        return
    ti = p.get("tool_input") or {}
    path = os.path.abspath(os.path.expanduser(str(ti.get("file_path") or "")))
    if not path.endswith((".py", ".sh")) or os.path.exists(path) or path.startswith(ALLOWED):
        return
    st = json.load(open(STATE))
    if st.get("verdict") not in ("NEW", "CHANGE"):
        return
    if time.time() - float(st.get("ts") or 0) > EXPIRE_S:
        return   # verdicts expire after 2 hours
    if not st.get("session_id") or st.get("session_id") != p.get("session_id"):
        return   # only the session that received the verdict
    newest = max((os.path.getmtime(f) for f in glob.glob(os.path.join(RUNS, "*.json"))), default=0)
    if newest > float(st.get("ts") or 0):
        return   # the Recipe Recipe has run since the verdict
    content = str(ti.get("content") or ti.get("new_string") or "")
    m = re.search(r"#\s*recipe-override:\s*(.+)", content)
    if m:
        os.makedirs(os.path.dirname(OVERRIDES), exist_ok=True)
        with open(OVERRIDES, "a") as fh:
            fh.write(json.dumps({"at": time.time(), "path": path, "reason": m.group(1).strip()[:300], "verdict": st.get("verdict"),
                                 "recipe": st.get("recipe"), "correlation_id": st.get("correlation_id")}) + "\n")
        return
    v, rec = st.get("verdict"), st.get("recipe") or ""
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": (f"RECIPE-ROUTE GATE: the Recipe Router said {v}" + (f" ({rec})" if rec else "")
            + " for Alfred's latest request, and the Recipe Recipe hasn't run since. A new script outside ~/workato/ is the "
            "hand-built route. Run the Recipe Recipe first (/recipe, ~/workato/recipe-recipe/plan.py) and build the recipe. "
            "If this file genuinely isn't recipe work, add '# recipe-override: <reason>' to it (logged).")}}))


try:
    main()
except Exception:
    pass
sys.exit(0)
