#!/usr/bin/env python3
"""Asset review (Workato, project Alf Builds), 24 Dec 2026. Step 4 of the asset plan. Planned with the Recipe Recipe
(runs/latest-review.txt in ~/workato/recipe-recipe, 5 steps, 0 AI calls).

  [ALF] REC | Asset register | Weekly review   scheduled Monday 07:00 Europe/London -> calls the Weekly review function
  [ALF] LF  | Asset register | Weekly review   1 read asset_rules, asset_register, asset_findings   2 HTTP x4 GET /api/recipes (50 each, WITH code)
                                               3 Python facts.py x4 (code -> small facts; no code leaves these steps)
                                               4 Python review.py: every enabled rule (playbooks MCP servers / Recipe health / Automations),
                                                 new / still open / fixed; 'accepted' rows are left alone; digest
                                               5 foreach add / update findings (only what changed, WE8)   6 add the review row   7 Build Ledger
  [ALF] API | Asset register | Review now      POST /review -> function async -> 202 (G47)
  [ALF] API | Asset register | Latest review   POST /review/latest -> latest review row + its new high findings (Bob files board items)
No AI: every rule has one right answer (H01). Rule severity, on/off and thresholds live in asset_rules (H05)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_recipe as A
H, BR, ledger, dp, pill = A.H, A.BR, A.ledger, A.dp, A.pill
OUT = A.OUT
RULES = {"zip_name": "asset_rules.workato_db_table.json", "name": "asset_rules", "folder": ""}
FIND = {"zip_name": "asset_findings.workato_db_table.json", "name": "asset_findings", "folder": ""}
REV = {"zip_name": "asset_reviews.workato_db_table.json", "name": "asset_reviews", "folder": ""}
FN, FN_FILE = "[ALF] LF | Asset register | Weekly review", "alf_lf_asset_register_weekly_review.recipe.json"
SCHED, SCHED_FILE = "[ALF] REC | Asset register | Weekly review", "alf_rec_asset_register_weekly_review.recipe.json"
NOW_API, NOW_FILE = "[ALF] API | Asset register | Review now", "alf_api_asset_register_review_now.recipe.json"
LATEST, LATEST_FILE = "[ALF] API | Asset register | Latest review", "alf_api_asset_register_latest_review.recipe.json"
F_ROW = ["finding_key", "rule_id", "severity", "asset_id", "name", "evidence", "fix", "status", "first_seen", "last_seen", "fixed_at", "run_id"]
F_UPD = ["severity", "evidence", "fix", "status", "last_seen", "fixed_at", "run_id"]
RV_OUT = ["ok", "error", "warning", "digest", "n_assets", "n_coded", "n_open", "n_new", "n_fixed", "totals_json", "new_high_json", "steps_json"]


def page(p, n):
    s = A.http_page(p, n)
    s["input"]["request"]["url"] = f"/api/recipes?per_page=50&page={n}"
    s["input"]["request_name"] = f"Recipes with code, page {n}"
    s["comment"] = f"2 ACTION: recipes WITH code, page {n} of 4 (50 each, about 1.5 MB; only small facts leave step 3)"
    return s


def facts_step(p, n):
    s = H.py_step(p, f"facts{n}", f"3 DETERMINISTIC: page {n} code -> facts per recipe (steps, unprotected actions, empty catches, retries, "
                  "AI in loops, token-like strings)", "facts.py", {"page": "=" + dp("rest", f"get_page{n}", "body") + ".to_json"},
                  ["facts_json", "n", "full"])
    return s


def fn_review():
    p = "arw"
    trig = A.fn_trigger(p, ["mode"])
    rv = lambda k: dp("py_eval", "review", "output", k)
    reads = [H.read(p, RULES, "read_rules", 1, "rule on/off, severity, thresholds; edit there, no push"),
             H.read(p, A.REG, "read_register", 1, "every asset row"),
             H.read(p, FIND, "read_findings", 1, "findings so far, to mark new / still open / fixed")]
    pages = [page(p, n) for n in (1, 2, 3, 4)]
    facts = [facts_step(p, n) for n in (1, 2, 3, 4)]
    fx = lambda n: "#{" + dp("py_eval", f"facts{n}", "output", "facts_json") + "}"
    py = H.py_step(p, "review", "4 DETERMINISTIC: run every enabled rule over the register and the code facts; new / still open / fixed; digest",
                   "review.py", {"run_id": ledger.JOB_ID,
                                 "rules_json": "=" + dp("workato_db_table", "read_rules", "records") + ".to_json", "rules_cols": json.dumps(H.cols_rid(RULES)),
                                 "register_json": "=" + dp("workato_db_table", "read_register", "records") + ".to_json",
                                 "register_cols": json.dumps(H.cols_rid(A.REG)),
                                 "register_token": pill("workato_db_table", "read_register", "continuation_token"),
                                 "findings_json": "=" + dp("workato_db_table", "read_findings", "records") + ".to_json",
                                 "findings_cols": json.dumps(H.cols_rid(FIND)),
                                 "findings_token": pill("workato_db_table", "read_findings", "continuation_token"),
                                 "facts1": fx(1), "facts2": fx(2), "facts3": fx(3), "facts4": fx(4),
                                 "last_page_full": "#{" + dp("py_eval", "facts4", "output", "full") + "}"},
                   RV_OUT, arrays=[("to_add", F_ROW), ("to_update", ["record_id"] + F_UPD)])
    adds = H.foreach(p, "each_add", "#{" + rv("to_add") + "}", "5 CONTROL: new findings",
                     [H.add_rec(p, FIND, "add_finding", "5 ACTION: add the finding", {k: H.cur("each_add", k) for k in F_ROW})])
    upds = H.foreach(p, "each_upd", "#{" + rv("to_update") + "}", "5 CONTROL: findings that changed or were fixed",
                     [H.upd_rec(p, FIND, "update_finding", "5 ACTION: update the finding", H.cur("each_upd", "record_id"),
                                {k: H.cur("each_upd", k) for k in F_UPD})])
    rev_row = H.add_rec(p, REV, "add_review", "6 ACTION: save this review (one row)",
                        {"run_id": ledger.JOB_ID, "reviewed_at": "=now.strftime('%Y-%m-%dT%H:%M:%SZ')",
                         "n_assets": "#{" + rv("n_assets") + "}", "n_recipes_coded": "#{" + rv("n_coded") + "}",
                         "n_open": "#{" + rv("n_open") + "}", "n_new": "#{" + rv("n_new") + "}", "n_fixed": "#{" + rv("n_fixed") + "}",
                         "totals_json": "#{" + rv("totals_json") + "}", "digest": "=" + rv("digest") + "[0, 9000]"})
    lg = ledger.ledger_step("asset-register", FN, "#{" + rv("steps_json") + "}", H.uid(p, "ledger"), "7 ACTION: log this job to the Build Ledger (async)")
    ok = H.if_true(p, "if_ok", "#{" + rv("ok") + "}", "CONTROL: review ran cleanly?",
                   [adds, upds, rev_row, lg, A.fn_return(p, "#{" + rv("digest") + "}"),
                    H.els(p, "else_bad", [A.stop_step(p, rv("error"), "Asset review", "stop_bad_input")])])
    steps = reads + pages + facts + [py, ok]
    return {"name": FN, "version": 1, "private": True, "concurrency": 1, "code": A.wrap_fn(p, trig, steps, "Asset review", 2),
            "description": "Asset register: weekly best-practice review. Runs every enabled rule from the three playbooks (MCP servers, Recipe health, "
                           "Automations) over asset_register plus recipe code facts, and keeps asset_findings current (new / open / fixed). 0 AI calls.",
            "config": A.FN_CFG + [ledger.FN_CONFIG, {"account_id": A.CONN, "keyword": "application", "provider": "rest", "skip_validation": False}]}


def scheduled():
    r = A.scheduled()
    p = "arv"
    call = A.call_fn(p, "run_review", FN, FN_FILE, {"mode": "scheduled"}, "1 ACTION: run the weekly review and wait for it", sync=True)
    r["code"]["block"] = [call]
    r["code"]["uuid"] = H.uid(p, "weekly-trigger")
    r["code"]["as"] = "weekly"
    r["code"]["comment"] = "Every Monday at 07:00 Europe/London (timezone set explicitly, G58)"
    r["code"]["input"]["cron_expression"] = "0 7 * * 1"
    call["number"] = 1
    r.update(name=SCHED, description="Asset register: every Monday 07:00 London, run the best-practice review over every asset. 0 AI calls.")
    return r


def latest_api():
    p, T = "arl", "receive_latest"
    resp = ["status", "run_id", "reviewed_at", "digest", "n_open", "n_new", "n_fixed", "new_high_json", "error"]
    trig = H.trigger(p, T, [BR.f("mode", "Mode")], resp)
    lt = lambda k: "#{" + dp("py_eval", "latest", "output", k) + "}"
    reads = [H.read(p, REV, "read_reviews", 1, "review runs"), H.read(p, FIND, "read_findings", 2, "findings")]
    py = H.py_step(p, "latest", "3 DETERMINISTIC: latest review row and the high findings first seen in that run", "latest.py",
                   {"reviews_json": "=" + dp("workato_db_table", "read_reviews", "records") + ".to_json", "reviews_cols": json.dumps(H.cols_rid(REV)),
                    "findings_json": "=" + dp("workato_db_table", "read_findings", "records") + ".to_json", "findings_cols": json.dumps(H.cols_rid(FIND))},
                   [k for k in resp if k not in ("status", "error")])
    ret = H.ret(p, resp, "return_done", {"status": "done", **{k: lt(k) for k in resp if k not in ("status", "error")}}, "4 Return the latest review")
    trig = H.wrap(p, trig, reads + [py, ret], resp)
    return {"name": LATEST, "version": 1, "private": True, "concurrency": 2, "code": trig,
            "description": "Asset register API: POST /review/latest: the latest weekly review and its new high findings (Bob files board items). 0 AI calls.",
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"account_id": None, "keyword": "application", "provider": "py_eval"}]}


if __name__ == "__main__":
    w = lambda n, o: json.dump(o, open(os.path.join(OUT, n), "w"), indent=2)
    w(FN_FILE, fn_review())
    w(SCHED_FILE, scheduled())
    w(NOW_FILE, A.api_async("arz", NOW_API, "receive_review", [BR.f("mode", "Mode")], FN, FN_FILE, {"mode": "api"},
                            "1 ACTION: start the weekly review (async)", "review started; collect it with POST /review/latest"))
    w(LATEST_FILE, latest_api())
    grp = {"folder": "", "name": A.GROUP, "zip_name": A.GROUP_FILE}
    for fn, path, name, rf in [("run_the_review_now.api_endpoint.json", "review", "Run the review now", (NOW_API, NOW_FILE)),
                               ("latest_review.api_endpoint.json", "review/latest", "Latest review", (LATEST, LATEST_FILE))]:
        w(fn, {"api_group_id": grp, "legacy": False, "method": "POST", "name": name, "path": path,
               "recipe_id": {"folder": "", "name": rf[0], "zip_name": rf[1]}, "validate_request": False})
    print("written 4 recipes, 2 endpoints")
