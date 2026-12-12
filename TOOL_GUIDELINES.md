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

## Tools that return a picture

`render_chart_image` is the pattern. A tool that returns an image instead of JSON text:

- returns a PIL image and sets `fn.image_output = True`, so the web form shows an image and the tests judge it by PNG size
  (`PNG_LIMIT` in `tests/test_budgets.py`) instead of JSON size;
- reports failure by raising `gr.Error(message)` (the MCP client gets `isError` and the message), never by returning
  a half-picture;
- draws through the same checked pipeline as the SVG tool, with the bundled font in `vedic_mcp/fonts/` (system fonts are
  ignored on purpose, so the picture is identical on every machine);
- never leaves a link to the file on the server: `toolmeta.install()` removes Gradio's "Image URL:" text, and the app
  deletes temporary files after 10 minutes. A chart is built from someone's birth data, so it must not be fetchable later.

## Directory readiness

`python scripts/directory_check.py` starts the app on this machine and checks what the Claude and ChatGPT directories ask
for: titles and read-only/destructive hints on every tool, tool-list size, described parameters, the sign-in endpoints
(PKCE, client registration, 401 with metadata), the privacy, help and support pages, the icon, and that no tool defaults
to a real birth date. Run it before any push that changes tools or pages. After a deploy, run it from a machine that can
open the Space: `python scripts/directory_check.py --url https://dev2180-vedic-mcp-space.hf.space`. It also prints the
steps only a person can do (paid plan, logo rights, submission, custom domain).

## Chart card (show_chart)

`show_chart` draws a chart as a card inside the chat. ChatGPT does not display image results from MCP tools, so a picture
(`render_chart_image`) never appears there; a card does.

- The tool is linked to a page through `_meta.ui.resourceUri` (and ChatGPT's alias `openai/outputTemplate`). The page is
  `vedic_mcp/chart_card.html`, served as `text/html;profile=mcp-app` from `resources/read` (`vedic_mcp/widget.py`).
- A call returns text for the model (placements, plus a note that the chart is already drawn) and the drawing and table as
  `structuredContent` for the page. A failed call is an ordinary tool error.
- The page makes no outside requests. It cleans the SVG against an allow-list before showing it. Changing the page means
  bumping `CHART_URI` (hosts cache pages by address) and, in ChatGPT, refreshing the connector.
- `tests/test_widget.py` covers the payload, the MCP wire format and the page in headless Chrome (host messages,
  `window.openai`, a hostile drawing). It skips the browser part if Chrome or Playwright is missing.
- Keep `render_chart_image` for clients that do show images; use `render_chart` when the model needs the raw SVG.

### More cards

Four more card tools follow the same pattern (`vedic_mcp/cards.py` builds the data, `widget.CARDS` is the registry):
`show_transits` (animation; the bulk frame data travels in page-only `_meta["vedic/heavy"]`, not in the model's text),
`show_dasha` (timeline), `show_today` (panchanga + planets against the birth chart) and `show_strength` (shadbala and
ashtakavarga bars). To add one: write the page (`<!--BASE-->` and `<!--BRIDGE-->` are filled in), a `*_payload` builder, the
tool with `_mcp_meta = widget.tool_meta(name)`, an entry in `widget.CARDS`, `toolmeta.TABLE`/`GUIDE`, and a line in
`tests/test_cards.py`. The `view` the model sees must stay small (tests enforce it).

### Scenes (show_scene) and chart rotation

`show_scene` lets the AI direct a sequence: it writes a JSON script, `vedic_mcp/scenes.py` expands it into frames (every frame is a
chart drawn and checked by `chartkit.render`), and `scene_card.html` plays them with transitions, zoom, captions and controls.
Steps: `chart`, `rotate` (refs), `compare` (charts), `sweep` (from/to), `dasha` (maha/antar), `reveal`, `pause`. Any step takes
`caption`, `seconds`, `transition` (fade, slide, flip, zoom, none), `highlight` and `zoom` (planet, `transit:Planet`, `house:N`,
`sign:Name`). Options: `theme` (midnight, parchment, mono, neon), `colors`, `style`, `speed`. Limits: 24 frames, 20 steps, 12,000
characters. The SVGs travel page-only (`vedic/heavy`); the model sees a short summary.

`reference` on every chart tool accepts `lagna`, `moon`, `sun`, a planet, `house:N` or `bhavat:N` (see `chartkit.parse_reference`);
`bhavat_bhavam` gives the sign, lord and occupants for each house and the house it points to.
