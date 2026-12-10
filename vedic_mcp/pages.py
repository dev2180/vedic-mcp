"""Public pages: /privacy, /help and /support.

The facts on these pages (how long sign-ins last, what is stored, which tools exist) are read from the code that does the
work, so they cannot drift from it. The wording that is the operator's own (name, contact) comes from Space variables:
  OPERATOR_NAME     shown as the operator in the privacy page (default: Dev Sharma)
  SUPPORT_CONTACT   an email address or a web address where people can reach the operator
"""
from __future__ import annotations

import html
import os

UPDATED = "2026-12-10"


def _operator() -> str:
    return html.escape(os.environ.get("OPERATOR_NAME", "").strip() or "Dev Sharma")


def contact_html() -> str:
    raw = os.environ.get("SUPPORT_CONTACT", "").strip()
    if not raw:
        return ""
    safe = html.escape(raw, quote=True)
    if raw.lower().startswith(("http://", "https://")):
        return f"<a href='{safe}' rel='noopener'>{safe}</a>"
    if "@" in raw and " " not in raw and "<" not in raw:
        return f"<a href='mailto:{safe}'>{safe}</a>"
    return safe


def _days(seconds: int) -> str:
    d = seconds / 86400
    return f"{int(d)} day{'s' if int(d) != 1 else ''}" if d >= 1 else f"{max(1, round(seconds / 3600))} hours"


def privacy_inner() -> str:
    from vedic_mcp import account, oauth
    gh = account.github_enabled()
    signin = "GitHub (no permissions beyond your public profile) or ORCID" if gh else "ORCID"
    return f"""<h2>Privacy</h2>
<p class=fine>Last updated {UPDATED}. Vedic MCP is a personal research project run by {_operator()}. It has no
commercial purpose, no ads, no analytics and no tracking, and it never sells or shares data.</p>

<h3>If you only use the tools</h3>
<p>Birth details you pass in a call are used to compute the answer and are <b>not saved</b> by Vedic MCP. Two details:
the server keeps its last few error messages in memory for debugging, and an error message can quote what was passed in;
and the hosting service (Hugging Face) may keep its own ordinary operating logs, which Vedic MCP does not control.</p>

<h3>If you sign in</h3>
<p>You sign in with {signin}. Vedic MCP stores only an identifier: your GitHub numeric account id or your ORCID iD.
It never stores your email address, name, picture or anything else from those services. The GitHub token is used once,
to read that id, and is discarded.</p>
<ul>
<li><b>Sign-in sessions.</b> An access token lasts {_days(oauth.ACCESS_TTL)}. A refresh token lasts
{oauth.REFRESH_TTL_DAYS} days and is replaced each time it is used. Refresh tokens are stored only as hashes.</li>
<li><b>Saved profile (only if you ask for it).</b> When you or your assistant calls <code>save_profile</code>, the birth
moment, birth latitude and longitude, and an optional place name and label are stored so you do not have to repeat them.
Birth details are personal; save them only if you are comfortable with that.</li>
<li><b>Cached results.</b> The updates feed from <code>my_updates</code> keeps a small cache computed from your profile.</li>
<li><b>Problem reports (only if filed).</b> <code>report_issue</code> stores the text it is given, the assistant's name,
your identifier if you are signed in, and the last five server error messages.</li>
</ul>

<h3>Who else sees data</h3>
<ul>
<li><b>Supabase</b> hosts the database (all tables have row-level security; only the server's own key can read them).</li>
<li><b>Hugging Face</b> hosts the server.</li>
<li><b>GitHub or ORCID</b> handle the sign-in screen.</li>
<li><b>YouTube and a transcript service (supadata.ai)</b> are contacted only by the <code>apply_video</code> tool, and
receive only the video link. No birth details are sent.</li>
<li><b>Your AI assistant</b> (Claude, ChatGPT or another) sees what you type and what the tools return, under its own
privacy policy.</li>
</ul>

<h3>Deleting your data</h3>
<p>Ask your assistant to run <code>forget_me</code> with <code>confirm="DELETE"</code>. It erases your profile, cached
results, sign-in sessions, problem reports and your identifier. Reports filed while signed out are not linked to anyone
and cannot be found. Or write to the contact on the <a href='/support'>support page</a>.</p>

<h3>Other</h3>
<p>Connections use HTTPS. Vedic MCP is not meant for children. Readings are for study and entertainment, not medical,
legal or financial advice. If this page changes in a way that matters, the date above changes.</p>"""


def _tool_rows() -> str:
    from vedic_mcp import api_tools, toolmeta
    rows = []
    for fn in api_tools.TOOLS:
        name = fn.__name__
        meta = toolmeta.annotations_for(name)
        guide = toolmeta.GUIDE.get(name, ("", ""))[0] or meta["title"]
        mark = "" if meta["readOnlyHint"] else "<span class=w>changes data</span>"
        rows.append(f"<li><code>{html.escape(name)}</code>{html.escape(guide)}{mark}</li>")
    return "".join(rows)


def _names() -> list:
    from vedic_mcp import api_tools
    return [fn.__name__ for fn in api_tools.TOOLS]


def help_inner() -> str:
    from vedic_mcp import account
    base = account.base_url()
    contact = contact_html()
    return f"""<h2>Vedic MCP: help</h2>
<p>Vedic astrology calculations for AI assistants: sidereal positions (Lahiri), whole-sign houses, divisional charts,
dashas, transits, yogas, strengths and finished chart pictures. Positions come from the Swiss Ephemeris.</p>

<h3>Connect</h3>
<p>Add a custom connector in Claude or ChatGPT with this address, then sign in when asked:</p>
<p class=token>{html.escape(base)}/mcp</p>
<p class=fine>For clients that cannot sign in, <code>{html.escape(base)}/gradio_api/mcp/</code> works without an account:
pass the birth details in every call.</p>

<h3>First use</h3>
<ol>
<li>Ask: <i>"Save my birth details: 2000-01-01 06:30 in New Delhi"</i>. The assistant calls <code>save_profile</code> once
(it needs a UTC offset and coordinates). Or skip this and give the birth moment in each question.</li>
<li>Ask: <i>"Draw my D9 chart"</i>, <i>"What dasha am I in?"</i>, <i>"When does Saturn next change sign?"</i></li>
</ol>

<h3>Tools</h3>
<details><summary>All {len(_names())} tools (only the four marked "changes data" write anything)</summary>
<ul class=tools>{_tool_rows()}</ul></details>

<h3>For directory reviewers</h3>
<ul>
<li>No account is needed to try the tools: use the open address above and pass a made-up birth moment, for example
<code>planet_positions(datetime_iso="2000-01-01T06:30:00+05:30", latitude=28.6139, longitude=77.2090)</code>.</li>
<li>To test sign-in, add <code>{html.escape(base)}/mcp</code> and sign in with any GitHub account (public profile only).
Then call <code>save_profile</code> with the same made-up details, call <code>chart_data</code> with no arguments,
and finish with <code>forget_me(confirm="DELETE")</code>.</li>
<li><code>render_chart_image(chart="D9")</code> returns a PNG. <code>render_chart</code> returns the same drawing as SVG
with the placements.</li>
<li>Only four tools change anything: <code>save_profile</code>, <code>my_updates</code>, <code>report_issue</code> and
<code>forget_me</code> (the only destructive one). Everything else is read-only.</li>
</ul>

<h3>Help and privacy</h3>
<p>{('Contact: ' + contact + '. ') if contact else ''}See <a href='/support'>support</a> and the
<a href='/privacy'>privacy page</a>.</p>"""


def support_inner() -> str:
    contact = contact_html()
    where = (f"<p>Contact the operator: {contact}</p>" if contact else
             "<p>Ask your assistant to call <code>report_issue</code>; it reaches the operator directly.</p>")
    return f"""<h2>Support</h2>{where}
<p>The quickest way to report a wrong or confusing result is to ask your assistant to call <code>report_issue</code> with what
you asked and what came back. Avoid putting birth details in the report unless they are needed.</p>
<p>See <a href='/help'>help</a> for how to connect and the list of tools, and <a href='/privacy'>privacy</a> for what is stored.</p>"""


async def privacy(request):
    from vedic_mcp import account
    return account._page(privacy_inner(), wide=True)


async def help_page(request):
    from vedic_mcp import account
    return account._page(help_inner(), wide=True)


async def support(request):
    from vedic_mcp import account
    return account._page(support_inner(), wide=True)


def routes() -> list:
    from starlette.routing import Route
    return [Route("/privacy", privacy), Route("/help", help_page), Route("/support", support)]
