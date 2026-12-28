import json
from datetime import date, timedelta

# Claude spend, Run step 1, DETERMINISTIC: which day to report (the date asked for, else yesterday in London) and the request
# for the VPS. Test = fixed fiction (1999-01-01).
import re


def main(input):
    test = str(input.get("test") or "").strip().lower() in ("yes", "true", "1")
    today = date.fromisoformat(str(input.get("today") or "")[:10])
    asked = str(input.get("date") or "").strip()
    d = "1999-01-01" if test else asked if re.fullmatch(r"\d{4}-\d{2}-\d{2}", asked) else (today - timedelta(days=1)).isoformat()
    return {"date": d, "day_body_json": json.dumps({"date": d, "test": "yes" if test else "no"})}
