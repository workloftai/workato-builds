#!/usr/bin/env python3
"""(Re)seed data table recipe_guidance (your Workato project) from guidance_*.json. Upserts by rule_id; rows added in the UI are left alone.
Usage: python3 seed.py [--wipe]"""
import glob, json, os, sys
import wkapi
HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = json.load(open(os.path.join(HERE, "table_created.json")))["data"]["id"]
BASE = f"https://data-tables.workato.com/api/v1/tables/{TABLE}"
existing = {r[1][0]: r[0][0] for r in wkapi.call("POST", BASE + "/query", {"limit": 200})[1].get("data", [])}
if "--wipe" in sys.argv:
    for rid in existing.values():
        wkapi.call("DELETE", f"{BASE}/records/{rid}")
    existing = {}
for f in sorted(glob.glob(os.path.join(HERE, "guidance_*.json"))):
    for item in json.load(open(f)):
        item.setdefault("active", True)
        rid = existing.get(item["rule_id"])
        s, r = wkapi.call("PUT", f"{BASE}/records/{rid}", {"document": item}) if rid else wkapi.call("POST", BASE + "/records", {"document": item})
        print("updated" if rid else "created", item["rule_id"], s if s >= 300 else "", r if s >= 300 else "")
