# Security policy

Vedic MCP is a personal research project run by one person. Security reports are welcome and taken
seriously, but there is no company behind it and no guaranteed response time. Expect a reply within
about a week.

## Reporting a vulnerability

Please do not open a public issue for a security problem.

1. Use GitHub's private route: open the **Security** tab of this repository and choose
   **Report a vulnerability**.
2. If that button is not there, open a public issue titled "Security contact request" with no
   details in it, and the maintainer will arrange a private channel.

Helpful details: what you did, what you expected, what happened, the tool name or page involved, and
whether it needs a signed-in account. Do not include other people's birth details or tokens.

## What is in scope

- The sign-in flow (OAuth with ORCID or GitHub, token issue, refresh and revoke) and the `/mcp` gate.
- Reading or changing another user's saved profile, update feed or problem reports.
- Anything that leaks a secret, a token, or stored birth details.
- Server-side request or file-access problems in the tools (for example the video transcript tool).
- The hosted Space at `dev2180-vedic-mcp-space.hf.space` and the `vedic-mcp` package on PyPI.

## Out of scope

- Astrological correctness or interpretation. Wrong chart output is a bug, not a vulnerability: use
  the issue tracker or the `report_issue` tool.
- Findings that need a stolen token or physical access to a device.
- Volume-based denial of service against a free hosted Space.
- Automated scanner output with no demonstrated impact.

## What the service stores

Only what a signed-in user chooses to save: an account id (an ORCID iD or a GitHub numeric id),
hashed tokens, optional saved birth details, and problem reports they send. Access tokens last
7 days, refresh tokens 90 days and are replaced each time they are used. Users can erase everything
with the `forget_me` tool. See the `/privacy` page of the hosted service for the full statement.

## How secrets are handled

- No secret is kept in this repository. Keys live in the Hugging Face Space settings and the
  database project, and are typed in by the maintainer.
- Releases to PyPI use trusted publishing, so no upload token exists.
- The Space is deployed from GitHub Actions with a short-lived identity token, not a stored key.
- Database tables have row-level security turned on.

## Supported versions

Only the latest release on PyPI and the current `main` branch receive fixes.
