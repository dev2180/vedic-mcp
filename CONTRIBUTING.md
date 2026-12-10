# Contributing

Thanks for looking. This is a research and learning project, so small, well-tested changes are the
easiest to merge.

## Set up and test

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pytest
python tests/run_all.py
```

All tests must pass. Chart changes need a test that checks the planet positions against an
independent source, not only against this code's own output.

## Rules for tools

Read [TOOL_GUIDELINES.md](TOOL_GUIDELINES.md) before adding or changing a tool. In short: a clear
name and title, a "WHEN TO USE" description, read-only and destructive hints set correctly, every
parameter described, and no built-in birth data in any default.

## Pull requests

- One change per pull request, with the reason in the description.
- Do not commit secrets, tokens, or other people's birth details. Use made-up data in new tests.
- Security problems go through [SECURITY.md](SECURITY.md), not a public pull request or issue.

## Licence

The project is AGPL-3.0-or-later. By sending a change you agree it is released under that licence.
