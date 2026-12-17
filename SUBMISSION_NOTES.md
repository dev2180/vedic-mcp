# Directory submission notes (Vedic MCP)

Use these for the Claude Connectors Directory (claude.ai/directory/manage) and the ChatGPT plugin portal.

**What it is.** A Vedic (Jyotish) astrology calculator for AI assistants: birth charts, divisional charts, dashas, transits,
panchanga, yogas, strength, and transit and prashna readings. Calculations use Swiss Ephemeris (Lahiri ayanamsha, whole-sign
houses). It is a research and learning tool, not predictive advice, medical, legal or financial guidance.

**Endpoints.** Connector URL: `https://dev2180-vedic-mcp-space.hf.space/mcp` (OAuth sign-in with GitHub).
Reviewer endpoint without sign-in: `https://dev2180-vedic-mcp-space.hf.space/gradio_api/mcp/` (same tools, no saved profile).

**Data.** Birth details are sent per call and not stored unless the user signs in and saves a profile. Privacy page: `/privacy`,
support page: `/support`.

**Tools.** 56 tools. 52 are read-only. The four that write are `save_profile`, `my_updates` (advances saved progress),
`forget_me` (permanent erase, asks for confirmation) and `report_issue`; they only touch the signed-in user's own saved
profile or issue log. Every tool has a title and read/write hints.

**Suggested test prompts**
1. "Show my birth chart for 15 Aug 1995, 10:30, Delhi" (card: `show_chart`).
2. "What yogas are forming in the sky this week?" (`transit_yogas`).
3. "Animate Saturn and Jupiter transits over the next 120 days" (card: `show_transits`).
4. "Rotate the chart to the 7th house and bhavat bhavam" (`show_scene`).
5. "I have no chart. What is on my mind right now?" (`recursive_prashna`; needs a location).
6. "Show my current dasha periods" (card: `show_dasha`).

**Known limits.** Cards render in ChatGPT and Claude; clients that cannot show cards get a text summary and the data.
