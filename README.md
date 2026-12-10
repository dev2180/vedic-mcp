---
title: Vedic MCP
emoji: 🪐
colorFrom: indigo
colorTo: purple
sdk: gradio
app_file: app.py
pinned: false
---

# Vedic MCP

A Vedic astrology (Jyotish) server for Claude, ChatGPT and other MCP clients. It gives an AI assistant the calculations
and drawings; the assistant does the reading. Lahiri sidereal, whole-sign houses, Swiss Ephemeris. A hobby and research
project, built to learn.

**Hosted connector:** `https://dev2180-vedic-mcp-space.hf.space/mcp` (sign in with GitHub, once).
Without sign-in: `https://dev2180-vedic-mcp-space.hf.space/gradio_api/mcp/` (pass your birth details in each call).

## What it does

About 50 read-only tools. A few examples of what you can ask an assistant that has it connected:

| Ask | Tool | What you get |
| --- | --- | --- |
| "Show my D9 chart" | `show_chart` | The chart drawn as a card in the chat, with a placements table |
| "Animate Saturn and Jupiter for 2 years" | `show_transits` | A playable transit animation on your chart |
| "Show my dasha" | `show_dasha` | A timeline of mahadashas and antardashas, today marked |
| "How is today?" | `show_today` | Panchanga (tithi, nakshatra, Rahu kaala) and the planets against your chart |
| "Show my planet strength" | `show_strength` | Shadbala and ashtakavarga as bars |
| "What is coming up for me?" | `outlook` | A broad look at the next months |

Underneath: planet positions, houses and nakshatras, 19 divisional charts (D1 to D60), Vimshottari dasha, transits and
events, eclipses, Sade Sati, yogas, arudha padas, panchanga, muhurta, prashna, and chart images (PNG) for apps that show
them. Every drawn chart passes logic checks (house-to-sign mapping and planet coordinates) before it is returned. Results
state their conventions; `ambiguity_report` says where a chart depends on a choice (for example birth-time sensitivity).

ChatGPT does not display images from tools, so the cards are what draw charts there. Claude can show both.

## Connect it

- **ChatGPT:** Settings, Apps (developer mode), add a custom connector with the URL above. After the server adds tools,
  refresh the connector or re-add it, then start a new chat.
- **Claude:** Settings, Connectors, add a custom connector with the URL above.
- **Local or desktop clients:** run it yourself (below) and point the client at `http://127.0.0.1:7860/gradio_api/mcp/`.

The first time, the assistant can save your birth details to your account (`save_profile`) so later questions need none.
You can erase them any time (`forget_me`). See `/privacy` on the hosted server.

## Run it yourself

```bash
pip install vedic-mcp
vedic-mcp            # UI at http://127.0.0.1:7860
```

From a checkout: `pip install -r requirements.txt && python app.py`.

## Accuracy

Positions come from the Swiss Ephemeris (Moshier mode; no ephemeris files needed), checked against outside references in
`tests/`. Defaults: Lahiri ayanamsa, mean node, whole-sign houses, Parashara divisional scheme, Julian 365.25-day dasha
years. Birth time and place decide a lot, and results are only as good as those inputs. This is software for study, not
advice.

## Development

```bash
python tests/run_all.py          # about 350 tests, including cards drawn in headless Chrome
python scripts/directory_check.py
```

See `TOOL_GUIDELINES.md` for how tools and cards are written, `CONTRIBUTING.md` to help, `SECURITY.md` to report a
problem. Pushing to `main` runs the tests and deploys to the Hugging Face Space.

## Licence

AGPL-3.0-or-later, because it depends on pyswisseph (Swiss Ephemeris, AGPL). If you run a modified version as a network
service you must offer its source. Source: https://github.com/dev2180/vedic-mcp
