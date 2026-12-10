# vedic-mcp

A Vedic astrology (Jyotish) MCP server for Claude, ChatGPT and other MCP clients.
Lahiri ayanamsa, whole-sign houses, Swiss Ephemeris. It gives an AI assistant the
tools; the assistant does the reading.

## Install and run

```bash
pip install vedic-mcp
vedic-mcp            # UI at http://127.0.0.1:7860
```

MCP endpoint (streamable HTTP): `http://127.0.0.1:7860/gradio_api/mcp/`

Add it to a client as a custom connector pointing at that URL. Hosted clients
(claude.ai, ChatGPT) need a public URL, so use a tunnel or the hosted
instance; desktop clients can use the local one.

## What is in it

- Positions, houses, nakshatras, 19 divisional charts (D1 to D60)
- Vimshottari dasha, transits, Ashtakavarga, strength, yogas
- Chart rendering: North diamond, South grid, wheel; PNG images; and cards that draw charts, transit animations, dasha timelines,
  today's panchanga and strength bars inside ChatGPT and Claude (`show_chart`, `show_transits`, `show_dasha`, `show_today`, `show_strength`)
- `report_issue` / `issue_log` tools so an assistant can file its own complaints

## Licence

AGPL-3.0-or-later, because it depends on pyswisseph (Swiss Ephemeris, AGPL).
If you run a modified version as a network service you must offer its source.
