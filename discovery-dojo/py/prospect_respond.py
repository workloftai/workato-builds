import json

# Disco Dojo, recipe 1 step 7, DETERMINISTIC: one answer for the caller from whichever step stopped the run.


def main(input):
    vps = input.get("vps_result_json") or "{}"
    for _ in range(4):   # the VPS answer arrives JSON-encoded once or twice (body.to_json of a string body); unwrap to a dict
        if isinstance(vps, dict) and isinstance(vps.get("result_json"), str) and vps.get("result_json"):
            vps = vps["result_json"]
        if not isinstance(vps, str):
            break
        try:
            vps = json.loads(vps)
        except Exception:
            vps = {}
    vps = vps if isinstance(vps, dict) else {}
    if input.get("prep_ok") != "yes":
        return {"status": "failed", "error": input.get("prep_error") or "invalid request", "talk_url": ""}
    if input.get("fin_ok") != "yes":
        return {"status": "failed", "error": input.get("fin_error") or "persona not usable", "talk_url": ""}
    if vps.get("status") != "ok":
        return {"status": "failed", "error": "voice agent not updated: " + str(vps.get("error") or "no answer from the VPS")[:300],
                "talk_url": ""}
    # 17 Dec v2: the call pack (brief, prep, call map, notes in Alf's large format) is rendered on the VPS and sent to `chat`
    pack = json.dumps({"prospect_id": input.get("prospect_id") or "", "chat": str(input.get("chat") or "").strip()})
    return {"status": "ok", "error": "", "talk_url": str(vps.get("talk_url") or ""), "pack_body_json": pack}
