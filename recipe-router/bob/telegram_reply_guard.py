#!/usr/bin/env python3
"""
Stop hook: enforces that any Telegram channel message in the current session
gets a reply via mcp__plugin_telegram_telegram__reply BEFORE the assistant ends
its turn.

How it works:
  1. Read the transcript at transcript_path.
  2. Find the LATEST user entry whose origin.kind == "channel" AND
     origin.server contains "telegram". This is the most reliable signal —
     the transcript marks channel-originated inputs with that metadata,
     which avoids the false positives a substring search would catch
     (e.g. when the assistant or skill text mentions the channel marker
     as part of a meta-discussion).
  3. From that index forward, scan assistant tool_use blocks for
     mcp__plugin_telegram_telegram__reply.
  4. If no reply tool was called after the latest channel msg, return
     {"decision": "block", ...} with a clear instruction. The harness
     surfaces the reason back to the assistant, which then continues
     and (per the instruction) fires the reply tool.

stop_hook_active=true means we already blocked once this Stop cycle —
honour it so we don't loop forever.

Second job (28 Dec 2026, Recipe Router), when registered as a PreToolUse hook on the reply tools:
first-line guard. While the router's latest verdict (~/.bob-route/latest.json, written by
~/workato/recipe-library/hook.py) is under 30 minutes old and not yet acknowledged, the first
substantive reply (over 80 characters) must start with a 'Recipe:' or 'No recipe:' line. Short
acks pass untouched. A passing line marks the verdict acknowledged and records the outcome with the
router (followed=yes when the line matches the verdict, else followed=no with the line as the
override reason), in the background so the reply is never held up. Fails open on any error.
It enforces only in the session and chat that received the verdict (session_id and chat_id saved by
the router hook), so other sessions are never blocked. Markdown around the line is accepted
(**Recipe:**, *Recipe:*, leading spaces).

Denials (28 Dec 2026, independent check): a reply the guard denies still appears as a reply
tool_use in the transcript. Every denial is recorded in ~/.bob-route/denied.jsonl (tool_use_id,
session, time), and the Stop check below only counts a reply as sent when its tool_use_id is not
there and its tool_result is not an error (which also covers replies denied by any other hook).

Bug history:
  Previous version walked back to find the most recent type=="user" entry
  and checked it for the channel marker. That broke because tool_results
  are ALSO type=="user" in the transcript, so the most recent type=="user"
  entry was usually a tool_result, not the real Telegram message. Switching
  to origin.kind == "channel" makes the check unambiguous.
"""
import json
import os
import sys
import time

REPLY_TOOL = "mcp__plugin_telegram_telegram__reply"
LOG_PATH = "/tmp/telegram_reply_guard.log"


def log(msg: str) -> None:
    try:
        with open(LOG_PATH, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except Exception:
        pass


def read_payload() -> dict:
    try:
        return json.loads(sys.stdin.read() or "{}")
    except Exception:
        return {}


def passthrough(reason: str = "") -> None:
    if reason:
        log(f"PASS: {reason}")
    sys.exit(0)


def block(reason: str) -> None:
    log(f"BLOCK: {reason[:100]}")
    print(json.dumps({
        "decision": "block",
        "reason": reason,
        "systemMessage": "Telegram reply enforcement: blocking turn end.",
    }))
    sys.exit(0)


def is_telegram_channel_entry(entry: dict) -> bool:
    if entry.get("type") != "user":
        return False
    origin = entry.get("origin") or {}
    if origin.get("kind") != "channel":
        return False
    server = origin.get("server") or ""
    return "telegram" in server


def extract_chat_id(entry: dict) -> str:
    msg = entry.get("message", {})
    content = msg.get("content")
    text = content if isinstance(content, str) else json.dumps(content)
    marker = 'chat_id="'
    idx = text.find(marker)
    if idx < 0:
        return ""
    end = text.find('"', idx + len(marker))
    return text[idx + len(marker):end] if end > 0 else ""


ROUTE_STATE = os.path.expanduser("~/.bob-route/latest.json")
DENIED = os.path.expanduser("~/.bob-route/denied.jsonl")
ROUTER_CLIENT = os.path.expanduser("~/workato/recipe-router/rr.py")
REPLY_TOOLS = (REPLY_TOOL, "mcp__plugin_web_web__reply")
FRESH_S, SUBSTANTIVE = 30 * 60, 80


def _norm(line: str) -> str:
    """'**Recipe:** Deck Builder', '  *Recipe:* x', '__No recipe:__ q' -> 'recipe: deck builder' ..."""
    import re
    return re.sub(r"\s+", " ", re.sub(r"[*_`>#]", "", line)).strip().lower()


def _record_denial(payload: dict) -> None:
    try:
        os.makedirs(os.path.dirname(DENIED), exist_ok=True)
        with open(DENIED, "a") as fh:
            fh.write(json.dumps({"ts": time.time(), "session_id": payload.get("session_id") or "",
                                 "tool_use_id": payload.get("tool_use_id") or ""}) + "\n")
    except Exception:
        pass


def _denied_ids() -> set:
    try:
        return {json.loads(l).get("tool_use_id") for l in open(DENIED) if l.strip()} - {""}
    except Exception:
        return set()


def _followed(line: str, verdict: str, recipe: str) -> bool:
    l = _norm(line)
    if verdict in ("USE", "CHANGE"):
        return l.startswith("recipe:") and bool(recipe) and recipe.lower() in l
    if verdict == "NEW":
        return l.startswith("recipe:") and ("new" in l or "recipe recipe" in l)
    return l.startswith("no recipe")   # NONE


def first_line_guard(payload: dict) -> None:
    """PreToolUse on the reply tools. Never blocks on its own errors."""
    try:
        if payload.get("tool_name") not in REPLY_TOOLS:
            sys.exit(0)
        st = json.load(open(ROUTE_STATE))
        if not st.get("verdict") or st.get("acknowledged") or time.time() - float(st.get("ts") or 0) > FRESH_S:
            sys.exit(0)
        ti = payload.get("tool_input") or {}
        if not st.get("session_id") or st.get("session_id") != payload.get("session_id"):
            sys.exit(0)   # the verdict belongs to another session: never block here
        if str(st.get("chat_id") or "") != str(ti.get("chat_id") or ""):
            sys.exit(0)   # a reply to a different chat
        text = str(ti.get("text") or "").strip()
        if len(text) <= SUBSTANTIVE:
            sys.exit(0)   # an ack or a reaction-sized reply: not the substantive one
        line = text.splitlines()[0].strip()
        v, rec = st["verdict"], st.get("recipe") or ""
        if not (_norm(line).startswith("recipe:") or _norm(line).startswith("no recipe")):
            want = {"USE": f"Recipe: {rec}", "CHANGE": f"Recipe: {rec} (changing it)", "NEW": "Recipe: new, running the Recipe Recipe",
                    "NONE": "No recipe: question"}[v]
            log(f"RECIPE-LINE BLOCK: {v} {rec} {st.get('correlation_id')}")
            _record_denial(payload)
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": (f"RECIPE LINE: the Recipe Router said {v}" + (f" ({rec})" if rec else "")
                    + f" for Alfred's last message (correlation {st.get('correlation_id')}). Start this reply with a first line like '{want}'. "
                    "If you are not following the verdict, put what you are doing instead on that line (it is recorded as an override).")}}))
            sys.exit(0)
        ok = _followed(line, v, rec)
        st["acknowledged"] = True
        st["first_line"] = line[:200]
        tmp = ROUTE_STATE + ".tmp"
        json.dump(st, open(tmp, "w"))
        os.replace(tmp, ROUTE_STATE)
        if st.get("correlation_id"):
            import subprocess
            args = ["python3", ROUTER_CLIENT, "outcome", st["correlation_id"], "yes" if ok else "no"] + ([] if ok else [line[:300]])
            if os.environ.get("RECIPE_ROUTER_SOURCE"):
                args += ["--source", os.environ["RECIPE_ROUTER_SOURCE"]]
            subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        log(f"RECIPE-LINE PASS: {v} followed={ok} {st.get('correlation_id')}")
    except SystemExit:
        raise
    except Exception as e:
        log(f"RECIPE-LINE error (fail open): {e}")
    sys.exit(0)


def main() -> None:
    payload = read_payload()

    if payload.get("hook_event_name") == "PreToolUse":
        first_line_guard(payload)

    if payload.get("stop_hook_active") is True:
        passthrough("stop_hook_active=true, not looping")

    transcript_path = payload.get("transcript_path")
    if not transcript_path or not os.path.exists(transcript_path):
        passthrough(f"no transcript_path or missing: {transcript_path}")

    try:
        with open(transcript_path, "r") as f:
            lines = f.readlines()
    except Exception as e:
        passthrough(f"transcript read err: {e}")

    last_channel_idx = None
    for i in range(len(lines) - 1, -1, -1):
        try:
            entry = json.loads(lines[i])
        except Exception:
            continue
        if is_telegram_channel_entry(entry):
            last_channel_idx = i
            break

    if last_channel_idx is None:
        passthrough("no telegram channel msg in transcript")

    channel_entry = json.loads(lines[last_channel_idx])
    chat_id = extract_chat_id(channel_entry)

    denied = _denied_ids()
    errored = set()   # tool_use ids whose tool_result came back as an error (denied by any hook, or failed)
    for i in range(last_channel_idx + 1, len(lines)):
        try:
            entry = json.loads(lines[i])
        except Exception:
            continue
        if entry.get("type") != "user":
            continue
        c = entry.get("message", {}).get("content", [])
        for blk in c if isinstance(c, list) else []:
            if isinstance(blk, dict) and blk.get("type") == "tool_result" and blk.get("is_error"):
                errored.add(blk.get("tool_use_id"))

    for i in range(last_channel_idx + 1, len(lines)):
        try:
            entry = json.loads(lines[i])
        except Exception:
            continue
        if entry.get("type") != "assistant":
            continue
        content = entry.get("message", {}).get("content", [])
        if not isinstance(content, list):
            continue
        for blk in content:
            if not isinstance(blk, dict):
                continue
            if blk.get("type") == "tool_use" and blk.get("name") == REPLY_TOOL:
                if blk.get("id") in denied or blk.get("id") in errored:
                    log(f"reply tool_use {blk.get('id')} at line {i} was denied or errored: not counted")
                    continue
                passthrough(f"reply tool called at line {i}")

    block(
        f"A Telegram channel message arrived (chat_id={chat_id or 'unknown'}) "
        "but you have NOT called mcp__plugin_telegram_telegram__reply since it. "
        "Plain text in your response does NOT deliver to the user on Telegram. "
        "You MUST call the reply tool now with that chat_id, then end your turn."
    )


if __name__ == "__main__":
    main()
