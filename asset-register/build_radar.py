#!/usr/bin/env python3
"""Practice radar (Workato, project Alf Builds), 24 Dec 2026. Step 3 of the asset plan. Planned with the Recipe Recipe
(runs/latest-radar.txt in ~/workato/recipe-recipe, 8 steps, 1 AI call). Same shape as CIO radar.

  [ALF] API | Practice radar | Judge (sync): POST /asset-register-v1/radar {run_id, items_json, mode live|dry}
      1 ACTION    read build_settings, rows build=practice-radar (prompt, model route, caps; Alf edits here, H05)
      2 ACTION    read practice_radar_seen (12-week dedupe) and asset_register (the only asset ids the model may name)
      3 WORKFLOW  Python radar_prepare.py: validate, drop seen items, cap 30, ONE gateway request with our live assets
      IF valid: IF anything new:
        4 AI      Model Gateway: relevance 0-3, which of our assets should change and how (JSON)
        5 WORKFLOW Python radar_finish.py: only items we sent, only assets that exist, top 5, digest, seen rows
        IF parsed: IF live: 6 foreach add seen rows, 7 add run row   8 Build Ledger (async)   9 return 200 done
      else 200 failed + error; catch: 200 failed (G29)
Items are collected on Bob's box (~/ops/asset-register/practice_collect.py, cron Monday): GitHub releases and advisories for
the MCP spec and SDKs, Claude Code releases, the Workato product changelog. Bob files the digest as one board item.
Model Gateway first, AI by Workato if it fails (ai_fallback, 16 Dec 2026)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.expanduser("~/workato/lib"))
import build_recipe as A
H, BR, ledger, dp, pill = A.H, A.BR, A.ledger, A.dp, A.pill
OUT = A.OUT
ST = {"zip_name": "Common/build_settings.workato_db_table.json", "name": "build_settings", "folder": "Common", "folder_full_path": "Home/Common"}   # shared (H07), rows build=practice-radar
SN = {"zip_name": "practice_radar_seen.workato_db_table.json", "name": "practice_radar_seen", "folder": ""}
RN = {"zip_name": "practice_radar_runs.workato_db_table.json", "name": "practice_radar_runs", "folder": ""}
JUDGE, JUDGE_FILE = "[ALF] API | Practice radar | Judge", "alf_api_practice_radar_judge.recipe.json"
RESP = ["status", "top5_json", "digest", "n_in", "n_new", "n_dupes", "error"]
SEEN = ["item_id", "source", "title", "url", "item_date", "relevance", "assets", "change", "run_id", "first_seen"]


def judge():
    p, T = "prj", "receive_radar"
    rq = lambda k: pill("workato_api_platform", T, "request", k)
    pr = lambda k: dp("py_eval", "prepare", "output", k)
    fi = lambda k: dp("py_eval", "finish", "output", k)
    trig = H.trigger(p, T, [BR.f("run_id", "Run ID", optional=False), BR.f("items_json", "Items JSON", optional=False), BR.f("mode", "Mode (live or dry)")], RESP)
    prep = H.py_step(p, "prepare", "3 DETERMINISTIC: validate, drop items judged in the last 12 weeks, cap, build the ONE gateway request with our live assets",
                     "radar_prepare.py", {"items_json": rq("items_json"),
                                          "settings_json": "=" + dp("workato_db_table", "read_settings", "records") + ".to_json", "settings_cols": json.dumps(H.cols_rid(ST)),
                                          "seen_json": "=" + dp("workato_db_table", "read_seen", "records") + ".to_json", "seen_cols": json.dumps(H.cols_rid(SN)),
                                          "register_json": "=" + dp("workato_db_table", "read_register", "records") + ".to_json",
                                          "register_cols": json.dumps(H.cols_rid(A.REG))},
                     ["ok", "error", "has_new", "body_json", "new_json", "assets_json", "n_in", "n_new", "n_dupes"])
    gw = H.gateway_step(p, pr("body_json"))
    gw["comment"] = "4 JUDGEMENT ONLY: Model Gateway judges each item: relevance 0-3, which of our assets should change and how"
    gw["input"]["request_name"] = "Judge practice items (Model Gateway)"
    fin = H.py_step(p, "finish", "5 DETERMINISTIC: only items we sent and assets that exist; top 5; digest; one seen row per item",
                    "radar_finish.py", {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json", "new_json": "#{" + pr("new_json") + "}",
                                        "assets_json": "#{" + pr("assets_json") + "}", "mode": rq("mode"), "run_id": rq("run_id"),
                                        "now": "=now.strftime('%Y-%m-%dT%H:%M:%SZ')"},
                    ["ok", "error", "write", "top5_json", "digest", "steps_json"], arrays=[("to_seen", SEEN)])
    adds = H.foreach(p, "each_seen", "#{" + fi("to_seen") + "}", "6 CONTROL: remember every judged item for the 12-week dedupe",
                     [H.add_rec(p, SN, "add_seen", "6 ACTION: add the item to practice_radar_seen", {k: H.cur("each_seen", k) for k in SEEN})])
    run = H.add_rec(p, RN, "add_run", "7 ACTION: save this week's run", {
        "run_id": rq("run_id"), "run_date": "=now.strftime('%Y-%m-%d')", "n_in": "#{" + pr("n_in") + "}", "n_new": "#{" + pr("n_new") + "}",
        "n_dupes": "#{" + pr("n_dupes") + "}", "top5_json": "=" + fi("top5_json") + "[0, 9000]", "digest": "=" + fi("digest") + "[0, 9000]",
        "created_at": "=now.strftime('%Y-%m-%dT%H:%M:%SZ')"})
    lg = ledger.ledger_step("asset-register", JUDGE, "#{" + fi("steps_json") + "}", H.uid(p, "ledger"),
                            "8 ACTION: log this job to the Build Ledger (async): WORKFLOW / AI / ACTION steps and the real AI tokens")
    cnt = {k: "#{" + pr(k) + "}" for k in ("n_in", "n_new", "n_dupes")}
    done = H.ret(p, RESP, "return_done", {"status": "done", **cnt, **{k: "#{" + fi(k) + "}" for k in ("top5_json", "digest")}}, "9 Return the top 5")
    unparsed = H.ret(p, RESP, "return_unparsed", {"status": "failed", **cnt, "error": "#{" + fi("error") + "}"}, "Judgement unusable: nothing saved, say why")
    nothing = H.ret(p, RESP, "return_nothing_new", {"status": "no_new", **cnt}, "Everything already judged: nothing to do")
    invalid = H.ret(p, RESP, "return_invalid", {"status": "failed", "error": "#{" + pr("error") + "}"}, "Bad request: say why")
    judged = [gw, fin, H.if_true(p, "if_parsed", "#{" + fi("ok") + "}", "CONTROL: judgement parsed with real items and assets?",
                                 [H.if_true(p, "if_live", "#{" + fi("write") + "}", "CONTROL: live saves; dry only judges", [adds, run]),
                                  lg, done, H.els(p, "else_unparsed", [unparsed])])]
    steps = [H.read(p, ST, "read_settings", 1, "prompt, model route, caps; edit there, no push"),
             H.read(p, SN, "read_seen", 2, "items already judged, for the 12-week dedupe"),
             H.read(p, A.REG, "read_register", 2, "our assets: the only ids the model may name"), prep,
             H.if_true(p, "if_valid", "#{" + pr("ok") + "}", "CONTROL: request valid? (checked in Python)",
                       [H.if_true(p, "if_new", "#{" + pr("has_new") + "}", "CONTROL: anything new this week?", judged + [H.els(p, "else_nothing", [nothing])]),
                        H.els(p, "else_invalid", [invalid])])]
    trig = H.wrap(p, trig, steps, RESP)
    return {"name": JUDGE, "version": 1, "private": True, "concurrency": 1, "code": trig,
            "description": "Practice radar, Judge. Weekly: practice changes (MCP spec/SDK releases and advisories, Claude Code, Workato changelog) come "
                           "in from Bob's box; ONE Model Gateway call says which of OUR assets (asset_register) should change and how; Python keeps only "
                           "items we sent and assets that exist. Settings in build_settings (build=practice-radar). Source: ~/workato/asset-register.",
            "config": H.CFG_BASE + [{"account_id": H.GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False}]}


if __name__ == "__main__":
    import ai_fallback as AIF
    json.dump(AIF.wrap(judge()), open(os.path.join(OUT, JUDGE_FILE), "w"), indent=2)
    json.dump({"api_group_id": {"folder": "", "name": A.GROUP, "zip_name": A.GROUP_FILE}, "legacy": False, "method": "POST",
               "name": "Practice radar", "path": "radar", "recipe_id": {"folder": "", "name": JUDGE, "zip_name": JUDGE_FILE},
               "validate_request": False}, open(os.path.join(OUT, "practice_radar.api_endpoint.json"), "w"), indent=2)
    print("written", JUDGE_FILE)
