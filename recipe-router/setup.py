#!/usr/bin/env python3
"""One-off setup for the Recipe Router (28 Dec 2026): two data tables in Alf Builds (G19). Re-running skips any that exist.
recipe_routing: one row per routed request. recipe_routing_outcomes: one row per outcome Bob reports. Both append-only: whether a
verdict was followed is derived by joining on correlation_id in Python (G39, the house pattern), never by updating rows."""
import json, os
import wkapi
HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = int(os.environ["WORKATO_FOLDER_ID"])   # the project folder the tables go in
TABLES = {"recipe_routing": ["correlation_id", "ts", "source", "text", "verdict", "recipe", "reason", "model_verdict", "model_recipe",
                             "downgraded", "ms", "job_id"],
          "recipe_routing_outcomes": ["correlation_id", "ts", "followed", "override_reason", "source", "job_id"]}
for name, cols in TABLES.items():
    f = os.path.join(HERE, name + "_created.json")
    if os.path.exists(f):
        print("exists", name)
        continue
    s, r = wkapi.call("POST", "/api/data_tables", {"name": name, "folder_id": FOLDER,
                                                    "schema": [{"type": "string", "name": n, "optional": n != cols[0]} for n in cols]})
    print(name, s, r["data"]["id"] if s < 300 else r)
    if s < 300:
        json.dump(r, open(f, "w"), indent=1)
