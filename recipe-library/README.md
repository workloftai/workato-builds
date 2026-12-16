# Recipe library

Every request goes through the Recipe library before anything gets made. One API call (`POST /find {text, audience?}`) answers:
which of our recipes makes this, who is the audience, and what would make them say wow (the "dazzle check").

- `build_recipe.py` generates the recipe JSON (pushed with Workato's `wk` CLI).
- `py/match.py`: deterministic keyword match against the library (a Workato data table: slug, name, what it's for, how to run it, best format).
- `py/resolve.py`: takes the one AI answer (pick + dazzle check) and accepts the pick only if it is a real library recipe; otherwise the keyword match wins.
- `prompts.py`: the prompt for the single AI call.

Since 16 Dec 2026 it is also a tool on an MCP server (see `lib/mcp_sync.py`), so any MCP client can call it.
Personal build, not official Workato content. The library rows themselves are private (they name real work).
