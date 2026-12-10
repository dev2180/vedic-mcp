# Adding a tool to Vedic MCP

A tool is a plain function in `vedic_mcp/api_tools.py` that returns a JSON string and is listed in `TOOLS`.
`tests/test_tool_rules.py` and `tests/test_toolmeta.py` fail until every rule below is met, so a half-finished tool cannot ship.

## 1. Name (the model reads this first)
- `snake_case`, at most 40 characters, a clear noun or verb phrase (`saturn_cycles`, `save_profile`).
- Do not put `vedic`, `mcp` or `tool` in it. The client already shows which app the tool belongs to.
- Avoid a name that ends with another tool's name where you can (`dasha_outlook` next to `outlook` already exists and
  is handled, but it reads ambiguously). Never rename a live tool just for style: clients and saved chats use the name.

## 2. Description (the docstring is the description the model sees)
- First paragraph: what it returns, in one or two sentences. Facts, not marketing.
- Say when NOT to use it if a neighbour tool is the better pick ("for X use `other_tool`").
- Every parameter is listed under `Args:`, with units, allowed values and the default's meaning.
- Examples use made-up data only. Use `2000-01-01T06:30:00+05:30`, never a real person's birth details.

## 3. Birth details
- Tools that need a chart take `natal_datetime_iso`, `natal_latitude`, `natal_longitude` and get them from
  `account.resolve_birth(...)`: explicit values win, otherwise the signed-in user's saved profile, otherwise a clear error.
- Never add a default birth date or place, to the function or to `DEFAULTS`. A call that omits them must not compute
  anyone's built-in chart.
- Accept `token` and `request` and pass them through, like the existing tools.

## 4. Register it in `vedic_mcp/toolmeta.py`
- `TABLE`: a short human title and the kind: `read` (calculation only), `write` (saves or changes data) or
  `destructive` (erases data). Add `{"open": True}` if it calls something outside the server, such as a website.
  Be honest: clients decide what to ask the user about from this, and a wrong `read` is a safety bug.
- `GUIDE`: one line on when to use it (160 characters or fewer, and what to use instead) and one example call.
  The example must use real parameter names; a test parses it. Leave birth details out of examples.

## 5. Output and errors
- Keep a normal response under 20,000 characters (it is paid for in the user's context); `tests/test_budgets.py` enforces this, and the whole tool list must stay under its budget too. If a result can be
  large, add a window or limit parameter and say so in the description. `transit_animation_data` is the cautionary example.
- Raise `ValueError` with a message that says what to do next. `core.envelope` turns it into `status: failed`.
  Never return tracebacks or secrets.
- If it needs storage, fail with a clear message when the database is not configured. Do not crash.

## 6. Before you push
1. `python tests/run_all.py` passes.
2. If the tool belongs in the main chart flow, add it to the agreement checks in `tests/test_golden.py`,
   then `python tests/test_golden.py --update` and read the diff.
3. Push a branch, check the Space, then merge to `main`. Pushing to `main` redeploys the Space.
