import json
import random
import re
from datetime import datetime, timezone

# Disco Dojo, recipe 1 step 1, DETERMINISTIC: check the request and build the ONE Model Gateway request that invents a
# FICTIONAL prospect. Product context is public-docs level only (no customers, no internal material, no pricing).
# 17 Dec v2 (call map, ~/workato/discovery-framework/CALL-MAP.md): the buyer is an executive or a practitioner (picked here, at
# random), and carries a hidden buying context (mandate, team, reporting line, decision history, budget path, others who care,
# why now, what they tried) that the seller has to earn with indirect questions.
TRACKS = {
    "executive": "a C-level or SVP executive (CIO, CTO, Chief Digital Officer, SVP Technology). Time-poor and strategic: thinks in "
                 "business outcomes, budgets and risk, not tools",
    "practitioner": "a hands-on senior practitioner (enterprise architect, head of integration, platform lead, head of AI engineering). "
                    "Knows the systems in detail; influences the decision but does not sign it",
}
PRODUCTS = {
    "enterprise mcp": "Workato Enterprise MCP: hosts MCP servers that publish governed tools (recipes, skills, connector actions) to AI "
                      "agents such as Claude, ChatGPT or Copilot, with access control, user identity and logging in one place.",
    "model gateway": "Workato Model Gateway: one endpoint in front of several LLM providers, with routes, access keys, rate and token "
                     "limits, usage monitoring and failover.",
    "ai control plane": "An AI control plane on Workato: one place to see where AI and agents run, what they can reach, what they cost "
                        "and who can stop them.",
    "agent studio": "Workato Agent Studio (Genies): business agents built on Workato skills and recipes, with knowledge bases and "
                    "human-in-the-loop steps.",
}
ALIASES = {"mcp": "enterprise mcp", "gateway": "model gateway", "ai gateway": "model gateway", "control plane": "ai control plane",
           "genie": "agent studio", "genies": "agent studio", "agents": "agent studio"}
LEVELS = {
    "easy": "Friendly and open. Shares pains readily once asked a reasonable open question. Few objections.",
    "medium": "Polite but busy. Gives short answers to closed questions. Reveals a hidden pain only to a good open question on that "
              "area. One or two objections.",
    "hard": "Sceptical and time-poor. Pushes back on any early pitch, answers closed questions with yes or no only, and reveals a "
            "hidden pain only when the seller asks a sharp open question and lets the silence work. Several objections.",
}


def main(input):
    product = re.sub(r"\s+", " ", str(input.get("product") or "").strip().lower())
    product = ALIASES.get(product, product)
    industry = re.sub(r"\s+", " ", str(input.get("industry") or "").strip())[:60] or "manufacturing"
    difficulty = str(input.get("difficulty") or "medium").strip().lower()
    language = str(input.get("language") or "en").strip().lower()[:2] or "en"
    out = {"ok": "no", "error": "", "request_json": "", "product": product, "industry": industry, "difficulty": difficulty,
           "language": language, "prospect_id": "", "created": "", "track": ""}
    if product not in PRODUCTS:
        out["error"] = "product must be one of: " + ", ".join(sorted(PRODUCTS)) + " (or mcp, gateway, control plane, genie)"
        return out
    if difficulty not in LEVELS:
        out["error"] = "difficulty must be easy, medium or hard"
        return out
    if language != "en":
        out["error"] = "only English for now (de and sv are planned)"
        return out
    track = str(input.get("track") or "").strip().lower()
    track = track if track in TRACKS else random.choice(sorted(TRACKS))
    out["track"] = track
    now = datetime.now(timezone.utc)
    out["created"] = now.strftime("%Y-%m-%d %H:%M")
    out["prospect_id"] = "p-" + now.strftime("%Y%m%d-%H%M%S")
    system = (
        "You design FICTIONAL buyer personas for a sales discovery practice call. The seller sells this product: " + PRODUCTS[product] + " "
        "Invent a believable mid-size or large European company in the " + industry + " industry with a made-up name (never a real "
        "company, never a real person). The buyer is " + TRACKS[track] + ". "
        "Difficulty: " + LEVELS[difficulty] + " "
        "Return ONLY a JSON object, no code fences, with these keys: "
        "level (exactly: " + track + "), company (made-up name), country, size (one short phrase), persona_name (made-up first and last name), gender (male or female), "
        "role (job title), systems (list of 3 to 6 named systems they run, e.g. SAP S/4HANA, Salesforce, ServiceNow), "
        "context (2 sentences on what the company is doing with AI today), "
        "hidden_pains (list of exactly 3 objects with keys pain (one sentence, in the buyer's own words), area (2 to 4 words), "
        "unlocked_by (the kind of open question that would get the buyer to say it)), "
        "objections (list of 2 or 3 short objections the buyer might raise), "
        "listen_for (list of 3 to 5 short phrases the buyer may say that signal the pain), "
        "good_bridge (one line a good seller could use to move to a demo once the pain is out), "
        "buying_context (object; facts the seller must EARN with indirect questions, each one short sentence in the buyer's own words: "
        "mandate (what they are on the hook for this year), team (how their team is set up, rough size), reports_to (who they take "
        "big decisions to, by role), decision_history (how the last big platform decision was made), budget_path (how something "
        "like this would be funded or approved, including a realistic constraint), others_who_care (1 or 2 other roles who feel the "
        "pain, by role), why_now (a dated or near-term event that makes this matter), tried_before (what they already tried and why "
        "it fell short)), "
        "desired_state (one sentence: what good looks like a year out, as a BUSINESS outcome with a rough number), "
        "opening_line (the buyer's first words when the call starts, natural and short), "
        "brief (exactly 3 short lines the SELLER knows before the call: who, the company, one public fact; NOT the hidden pains). "
        "British English, no em-dashes.")
    user = (f"Product focus: {product}. Industry: {industry}. Difficulty: {difficulty}. Buyer level: {track}. Make the hidden pains "
            f"specific to that product area, and tie each one to revenue, cost, risk or compliance.")
    req = {"model": "alf-builds", "max_tokens": 4000, "reasoning_effort": "low",
           "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    out["request_json"] = json.dumps(req)
    out["ok"] = "yes"
    return out
