# Workato recipe-building best practices for the "Recipe Recipe"
Date: 2026-12-05 · Brief: standardised pre-build rules for an AI builder (Claude Code + wk CLI) optimising task cost, speed, LLM spend, reliability, maintainability · Rhea

## 1. Verdict
The brief is sound: Workato's own docs give enough hard, checkable rules (what counts as a task, trigger behaviour, retry and timeout limits, naming, secrets) to make a standard pre-build checklist worth having. The biggest cost levers are documented and simple: triggers, IF/loops/error handlers and Stop job are free; every action step, every loop iteration and every recipe-function call is a task; AI by Workato steps cost more than one task. The biggest caveat is that Workato does not publish an exact task multiplier for AI by Workato ("refer to your contract"), and most docs pages carry no visible date, so cost rules for LLM steps are directional, not priced. A second caveat: the Labs toolchain (wk, recipe-lint, recipe-skills) is "experimental, no SLA" and its skill files disagree with the main docs in at least one place (retry count), so the Recipe Recipe should defer to docs.workato.com where they conflict.

## 2. Key findings
1. Task metering: action steps = 1 task each; actions inside a loop = 1 task per iteration; bulk/batch action = 1 task regardless of record count; triggers and control flow (IF, loops, Stop job, Handle errors) are not counted; a failed action that succeeds on retry counts once; recipe-function calls cost 1 task per call plus the function's own steps; mocked test actions count; AI by Workato steps count "more than one Task each" [1].
2. Workato's own optimisation levers: longer poll intervals, Scheduler instead of 5-minute polls, batch/bulk (illustrative "100 record batches (counts as 1 task)" = 100x reduction), streaming for files, and declaring multiple variables in one step [2].
3. Trigger conditions are evaluated after fetch, and filtered-out events do not create jobs; on batch triggers conditions only check the first record in each batch, so filter at source instead [3]. The "pick up events from" date can be set only once [3]. Default polling is 5 min (Professional+) or 10 min (Community/Base) [4].
4. Match batch triggers with batch actions; Salesforce batch trigger default size is 100 [5].
5. Error handling: Handle errors step = Monitor + On error; up to 3 retries, interval 1 to 10 seconds; 8 error datapills (type, message, retry count, UUID, step number, app, action, inner message); notify with Recipe URL / Job URL datapills [6].
6. Limits: standard job timeout 90 min; max 1,000 steps per recipe; trigger payload 50 MB; recipe-function queue 10,000; webhook steady rate 20 events/s, burst 9,000 [7]. API platform: job timeout 30 s default, 240 s max, Test request always 30 s; payload 5 MB [8]. Python step 90 s / 256 MB / 1 MB code; Ruby and JavaScript 30 s / 256 MB; DB connectors 50,000 rows / 500 s; CSV parse 50,000 rows [9].
7. Concurrency default 1; raise only for high-volume use cases; long actions break strict ordering even at concurrency 1 [10]. API endpoints queue requests over the concurrency quota by default (queue size 1 to 100) or reject [11].
8. Lookup tables: max 100,000 rows, 10 columns, 10 KB per cell; `lookup()` formula performs the lookup inside an input field, no separate Lookup entry step [12]. Data tables: up to 1,000,000 rows [13].
9. Environment properties: 1,000 per environment, value max 1,024 chars, frozen at job start; Workato "no longer recommend[s] storing sensitive data in environment properties or project properties"; use a secrets manager; never hardcode tokens in steps; use data masking for sensitive steps [14][15][16].
10. Recipe functions replaced callable recipes on 3 Dec 2021; new callable recipes cannot be created [17]. Workato's design guidance: idempotence via upsert or search-then-update, avoid self-triggering loops via a dedicated integration user filter, reuse via functions, standardise error handling (July 2021 Product Hub, older than 18 months, principles still consistent with current docs) [18].
11. Naming: `PROJECT_CODE ASSET_CODE | SEQ NAME` with asset codes REC / GF / LF / API; connections `APP_NAME (USERNAME)` without dev/prod in the name; no quotes or emojis [19].
12. AI: AI by Workato has 7 pre-configured actions (analyse image/text, categorise, draft email, parse, summarise, translate); rate limit 60 req/min direct customer workspaces, 10 embedded, 5 self-service; 10,000 tokens per request in self-service; enabling it gives all collaborators access [20][7]. Model Gateway is "available to select customers" (limited availability), offers per-key token/rate policies [21]. Genie skills: one skill per user intent, atomic, business identifiers as inputs, lean filtered outputs, structured errors [22]. Genie usage is metered per prompt [23].
13. Labs tooling: workflow is agent writes with skills, human inspects in Visualizer, `wk lint`, `wk push`; experimental, no SLA [24][25]. wk 1.1.0 (30 Oct 2026) changed JSON output field names for six commands; recipe-lint 1.2.0 adds `ACTION_NAME_UNVERIFIED`; skills templates now require `optional: true` on return fields a block does not populate [26].

## 3. Proof points
| Claim | Number | Tag | Source | Date | Safe for outbound? |
|---|---|---|---|---|---|
| Batch action counts as one task regardless of records | 1 task | doc | [1] | undated, checked 2026-12-05 | Yes |
| Batching 100 records cuts tasks by factor of 100 | 100x | illustrative (vendor example) | [2] | undated | Yes, as Workato's example |
| AI by Workato step costs more than one task | >1, contract-specific | doc | [1] | undated | Yes, without a number |
| Max retries in Handle errors | 3, interval 1 to 10 s | doc | [6] | undated | Yes |
| API endpoint job timeout | 30 s default, 240 s max | doc | [8] | undated | Yes |
| Standard job timeout | 90 min | doc | [7] | undated | Yes |
| Python code step limits | 90 s, 256 MB, 1 MB code | doc | [9] | undated | Yes |
| Lookup table limits | 100,000 rows, 10 cols | doc | [12] | enforced from 3 Jun 2025 | Yes |
| AI by Workato rate limit, direct customers | 60 req/min | doc | [7] | undated | Yes |
| Default recipe concurrency | 1 | doc | [10] | undated | Yes |

## 4. Gaps, risks and counter-evidence
- **Retry count conflict.** Docs say up to 3 retries, 1 to 10 s [6]. The local recipe-skills try-catch file says `max_retry_count` 0 to 5 ("typically 5"). Treat 3 as the ceiling until verified in a live push. [unverified which the import accepts]
- **AI task multiplier not published.** "Refer to your contract" [1]. Any rule that says "AI step = N tasks" would be fabrication.
- **`lookup()` is task-free** is an [inference]: the doc says it performs the lookup "within input fields" with no step [12], and only action steps are metered [1]; no doc states "lookup() costs 0 tasks" explicitly.
- **Variables and Logger task status** not stated in the tasks page. The optimisation page implies variable steps count (it recommends declaring many in one step to cut tasks) [2]. Logger by Workato: not found whether it is metered. Treat both as 1 task each [inference].
- **Naming vs linter tension.** Workato's naming convention uses brackets and pipes [19]; recipe-lint `FILENAME_MATCH` warns unless the name matches the lowercase filename. Pick one: follow the docs convention and set `FILENAME_MATCH` off in `.wklintrc.json`, or accept the warning.
- **Callable vs recipe function.** The local skill file is named "callable-recipe" but uses the `workato_recipe_function` provider, so it is the current construct; the naming is just legacy.
- **Concurrency maximum** is plan-dependent [7][10]; a search snippet claimed 30, which I could not confirm on the fetched page. Not used.
- **Dates.** Almost no docs.workato.com page shows a date; all were fetched 2026-12-05 and treated as current. Product Hub design guide is July 2021 [18] (stale, principles only).
- **Webhook signature verification** guidance found only for the Connector SDK, not for the generic Webhooks trigger. Not turned into a rule.
- **Credit model.** Some plans meter in Business actions or credits rather than Tasks [1][23]; task rules still drive cost but the unit name varies by contract.

## 5. Hooks / recommendations
The rule set (Section 5a) is for the internal Recipe Recipe only. All rules rest on docs except those tagged `observed` (from local build notes) or marked [inference].

### 5a. The rules (35)

**A. Trigger choice**
| # | Rule | Why | When it applies | Source | Tag |
|---|---|---|---|---|---|
| T1 | Prefer a real-time (webhook) trigger when the app offers one; else polling; use Scheduler only for time-based work. | Webhooks fire only on events; polling burns cycles; scheduled triggers can re-return already-seen events. | trigger, polling, webhook, real-time, schedule | [3][4] | doc |
| T2 | Set the poll interval to the slowest the business tolerates, not the default 5 min. | Fewer jobs and tasks. | polling, cost, "every 5 minutes" | [2][4] | doc |
| T3 | For high volume with little per-record logic, use a batch trigger paired with batch/bulk actions. | 1 task per batch action instead of per record. | bulk, batch, sync, >100 records, ETL | [1][2][5] | doc |
| T4 | Filter at the source (trigger input filters, SOQL/JQL WHERE) rather than in trigger conditions on batch triggers. | Batch trigger conditions only test the first record of each batch. | batch, trigger condition, filter | [3] | doc |
| T5 | Use trigger conditions on single-record triggers to drop irrelevant events. | Filtered events create no job, so no tasks. | trigger condition, noise, updated-record trigger | [3] | doc |
| T6 | Decide the "pick up events from" date before first test or start. | It can be set once only. | polling, backfill, first run, since | [3] | doc |
| T7 | Exclude events made by the integration user (dedicated account + trigger filter). | Prevents the recipe re-triggering itself in an infinite loop. | updated-record trigger, bidirectional sync, write-back | [18] | doc (2021) |
| T8 | Use an API Platform endpoint only for sub-30-second synchronous work; push longer work to an async recipe function. | API job timeout 30 s default, 240 s max; Test request fixed at 30 s. | API, endpoint, synchronous, request/response | [8] | doc |

**B. Task efficiency**
| # | Rule | Why | When it applies | Source | Tag |
|---|---|---|---|---|---|
| E1 | Count tasks before building: each action = 1, each action in a loop = 1 per iteration; IF, loops, Stop job, Handle errors and the trigger are free. | Makes cost a design input, not a surprise. | every recipe, cost estimate | [1] | doc |
| E2 | Never put a per-record action inside a foreach when a batch/bulk or list-input action exists. | Loop iterations multiply tasks. | foreach, repeat, list, loop | [1][5] | doc |
| E3 | Do transformations in formulas (formula mode, allowlisted methods) inside the field that needs them, not in separate steps. | Formulas are not action steps. | transform, format, concat, date, string | [1][27] | doc + [inference] |
| E4 | Use the `lookup()` formula for static cross-references instead of a Lookup entry action. | Inline lookup, no extra step. | mapping, code translation, cross-reference | [12] | doc + [inference on 0 tasks] |
| E5 | Declare all variables in one Create variables step. | Workato names this as a task saver. | variables, lists, counters | [2] | doc |
| E6 | Use streaming actions for large file transfer. | Avoids splitting into many jobs. | file, CSV, SFTP, S3, large payload | [2] | doc |
| E7 | Call a recipe function only when reuse is real; inline single-use logic. | Each call costs 1 task plus the function's own steps. | recipe function, modular, reuse | [1] | doc |
| E8 | Use upsert (or search-then-update) rather than create, and skip writes when nothing changed. | Idempotence: no duplicates, no wasted writes on re-runs. | create, sync, retries, re-run | [18] | doc (2021) |
| E9 | Minimise calls per app to stay under its rate limits. | Workato's first remedy for rate-limit errors is fewer actions. | rate limit, 429, API quota | [28] | doc |

**C. Data handling**
| # | Rule | Why | When it applies | Source | Tag |
|---|---|---|---|---|---|
| D1 | Use lookup tables for small static reference data (≤100,000 rows, ≤10 columns, ≤10 KB cell); use data tables for larger or relational state (≤1,000,000 rows). | Hard limits; lookup tables are not a database. | config, mapping, cache, state, storage | [12][13] | doc |
| D2 | Keep any SQL/DB read under 50,000 rows per action and paginate otherwise. | Database connectors return max 50,000 rows, 500 s timeout. | SQL, database, Snowflake, query | [9] | doc |
| D3 | Prefer formulas over code steps; use Python only when formulas cannot express the logic, and keep it under 90 s and 256 MB (Ruby/JS 30 s). | Code steps are action steps and have tight limits. | python, ruby, javascript, code, complex transform | [1][9] | doc |
| D4 | Keep API endpoint payloads ≤5 MB and trigger payloads ≤50 MB; chunk otherwise. | Platform limits. | API, webhook, payload, attachment | [7][8] | doc |
| D5 | Set concurrency to 1 when order matters; raise it only for high volume, and avoid long actions if strict order is required. | Default 1; long actions unblock the next job even at 1. | ordering, sequential, throughput, concurrency | [10] | doc |

**D. AI / LLM usage**
| # | Rule | Why | When it applies | Source | Tag |
|---|---|---|---|---|---|
| A1 | Use an LLM step only when deterministic logic (formulas, IF, lookup) cannot do the job. | AI by Workato steps cost more than 1 task each. | AI, LLM, classify, summarise, parse | [1] | doc |
| A2 | Make one AI call per job (or per batch), not one per loop iteration. | Rate limit 60/min (10 embedded, 5 self-service) and multi-task cost per call. | AI in foreach, bulk classification | [7][1] | doc |
| A3 | Prefer the pre-configured AI by Workato actions (categorise, parse, summarise, etc.) over custom prompts where they fit. | No prompt to build or maintain. | AI by Workato, extraction, routing | [20] | doc |
| A4 | Pre-trim the text sent to the model (only needed fields), and respect 10,000 tokens per request on self-service. | Token cap and spend. | AI, long text, email body, documents | [7] | doc + [inference on spend] |
| A5 | Route external LLM calls via Model Gateway where the workspace has it, with a per-key token/rate policy. | Central cost caps and logging; limited availability. | OpenAI, Anthropic, Bedrock, LLM cost control | [21] | doc (limited availability) |
| A6 | For genie skills: one skill per user intent, business identifiers in, lean filtered output, structured errors out. | Most skill failures are design failures, not LLM failures. | genie, Agent Studio, skill, MCP | [22] | doc |

**E. Error handling**
| # | Rule | Why | When it applies | Source | Tag |
|---|---|---|---|---|---|
| R1 | Wrap external calls in Handle errors (Monitor / On error); retries ≤3, interval 1 to 10 s, only for transient errors. | Doc ceiling; retried success costs 1 task. | HTTP, API call, flaky app, timeout | [6][1] | doc |
| R2 | In On error, log and notify with Recipe URL, Job URL and error datapills, then Stop job with error (do not swallow). | Failure stays visible and re-runnable. | catch, alerting, monitoring | [6] | doc |
| R3 | Make every return path (success and catch) populate all required response fields; mark fields a block does not populate `optional: true`. | Linter `ALL_PATHS_RETURN`/`CATCH_RETURNS_ALL_FIELDS`; skills template fix. | API endpoint, recipe function, genie skill, return response | [24][26] | doc (Labs) |
| R4 | Centralise repeated error handling in one recipe function. | Consistency across recipes. | many recipes, shared alerting | [18] | doc (2021) |

**F. Structure / maintainability**
| # | Rule | Why | When it applies | Source | Tag |
|---|---|---|---|---|---|
| S1 | Name recipes `PROJECT_CODE ASSET_CODE \| SEQ Name` (REC, GF, LF, API); connections `APP (USERNAME)` with no dev/prod label; no quotes or emojis. | Searchable, deployable across environments. | new recipe, new connection, naming | [19] | doc |
| S2 | Build new reusable logic as recipe functions, never callable recipes. | Callable recipes cannot be created since Dec 2021. | reuse, function, callable | [17] | doc |
| S3 | Run `wk lint --skills-path <skills> --profile strict` and `wk push --dry-run` before every push; check `wk version` and parse JSON by field names. | Deterministic checks agents cannot self-do; wk 1.1.0 changed JSON fields. | every build, CI, agent loop | [24][26] | doc (Labs, experimental) |
| S4 | Keep recipes small (well under the 1,000-step cap) and split by function. | Readability and limit headroom. | large recipe, many branches | [7] | doc + [inference] |

**G. Security / config**
| # | Rule | Why | When it applies | Source | Tag |
|---|---|---|---|---|---|
| C1 | Never hardcode tokens or personal data in steps; use connections or a secrets manager, not environment/project properties. | Workato no longer recommends properties for secrets. | auth, token, API key, PII | [15] | doc |
| C2 | Put non-secret config (IDs, thresholds, channel IDs) in environment or project properties (value ≤1,024 chars); use lookup tables if values must change mid-run. | Values are frozen at job start. | config, placeholders, per-environment values | [14] | doc |
| C3 | Turn on data masking for steps handling sensitive data. | Inputs/outputs not stored in job history or audit stream. | PII, HR, finance, health, credentials | [16] | doc |

## 6. Next steps (priority order)
1. Live-test the retry ceiling: push a recipe with `max_retry_count` 3 and 5 to the sandbox project and record which imports (resolves the docs vs skills conflict).
2. Ask the Workato account team for the AI by Workato task multiplier on Alfred's workspace plan, so rule A1 can carry a number.
3. Upgrade local wk from v1.0.3 to 1.1.x and recipe-lint to 1.2.0; update any agent parsing of `wk diff/status --json` field names.
4. Add a `.wklintrc.json` decision on `FILENAME_MATCH` vs the docs naming convention.
5. Turn Section 5a into the Recipe Recipe checklist, keyed by the "When it applies" keywords.

## Sources
[1] Tasks usage, Workato Docs, undated (checked 2026-12-05), https://docs.workato.com/en/recipes/tasks.md (fetched: yes)
[2] Optimizing task usage, Workato Docs, undated, https://docs.workato.com/en/recipes/optimizing-task-usage.html (fetched: yes)
[3] Triggers, Workato Docs, undated, https://docs.workato.com/en/recipes/triggers.md (fetched: yes)
[4] Polling intervals, Workato Docs, undated, https://docs.workato.com/en/recipes/polling-intervals.html (fetched: yes)
[5] Batch processing, Workato Docs, undated, https://docs.workato.com/en/features/batch-processing (fetched: yes)
[6] Error handling and monitoring, Workato Docs, undated, https://docs.workato.com/en/recipes/best-practices-error-handling.md (fetched: yes)
[7] Platform quotas, Workato Docs, undated, https://docs.workato.com/en/limits.md and https://docs.workato.com/en/recipes/limits.md (fetched: yes)
[8] API platform quotas, Workato Docs, undated, https://docs.workato.com/en/api-mgmt/limits (fetched: yes)
[9] Connector limits, Workato Docs, undated, https://docs.workato.com/en/connectors/limits.html (fetched: yes)
[10] Recipe settings, Workato Docs, undated, https://docs.workato.com/en/recipes/settings.md (fetched: yes)
[11] API concurrency, Workato Docs, undated, https://docs.workato.com/en/api-mgmt/api-concurrency (fetched: yes)
[12] Lookup tables, Workato Docs, undated, https://docs.workato.com/en/features/lookup-tables.html (fetched: yes)
[13] Data table limits, Workato Docs, undated, https://docs.workato.com/en/data-tables/data-table-limits (fetched: no, figure from search result only; treat 1,000,000 as [unverified])
[14] Environment properties, Workato Docs, undated, https://docs.workato.com/en/features/account-properties.md (fetched: yes)
[15] Security best practices for recipes, Workato Docs, undated, https://docs.workato.com/en/recipes/recipe-security (fetched: yes)
[16] Data masking, Workato Docs, undated, https://docs.workato.com/en/features/data-masking (fetched: no, search summary only; masking behaviour also confirmed in [15])
[17] Recipe Functions FAQ, Workato Docs, undated, https://docs.workato.com/en/features/callable-recipes/recipe-functions-faq.html (fetched: yes)
[18] Best Practices for Recipe Design, Workato Product Hub, July 2021, https://www.workato.com/product-hub/best-practices-for-recipe-design/ (fetched: yes; older than 18 months)
[19] Naming conventions, Workato Docs, undated, https://docs.workato.com/en/recipes/naming-conventions.html (fetched: yes)
[20] AI by Workato, Workato Docs, undated, https://docs.workato.com/en/connectors/ai-by-workato.md (fetched: yes)
[21] Model Gateway, Workato Docs, undated, https://docs.workato.com/en/ai-gateway (fetched: yes)
[22] Skill design best practices, Workato Docs, undated, https://docs.workato.com/en/agentic/skills/skill-design-best-practices (fetched: yes)
[23] Understand usage, Workato Docs, undated, https://docs.workato.com/en/pricing/usage-metrics.md (fetched: yes)
[24] Workato Labs hub, Workato, 2026, https://workato-devs.github.io/labs/ (fetched: yes)
[25] Workato Labs tools, Workato Docs, undated, https://docs.workato.com/en/wk-cli (fetched: yes)
[26] Workato Labs release roundup: wk 1.1.0, The Connector (Workato), 2026-10-30, https://www.workato.com/the-connector/workato-labs-release-roundup-wk-1-1-0/ (fetched: yes)
[27] Formula mode, Workato Docs, undated, https://docs.workato.com/en/formulas/formula-mode (fetched: no, search summary only)
[28] Rate limiting, Workato Docs, undated, https://docs.workato.com/en/recipes/rate-limiting (fetched: yes)
