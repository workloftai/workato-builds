import json
import re

# Diagram Builder, Start step 1, DETERMINISTIC: validate the request, make the run id (from the job id, so it is unique),
# and the body for VPS /diagram/start (which records the run and refuses a redraft of a redraft).
KEYS = ("brief", "audience", "brand", "format", "redraft_of", "redraft_notes", "test")


def main(input):
    brief = " ".join(str(input.get("brief") or "").split())
    jid = re.sub(r"[^A-Za-z0-9-]", "", str(input.get("job_id") or ""))
    if len(brief) < 10:
        return {"ok": "no", "error": "brief is empty or too short", "run_id": "", "start_json": ""}
    rid = "dg-" + (jid[-20:] or "nojob")
    body = {k: str(input.get(k) or "") for k in KEYS}
    body.update(run_id=rid, brief=brief[:1500])
    return {"ok": "yes", "error": "", "run_id": rid, "start_json": json.dumps(body)}
