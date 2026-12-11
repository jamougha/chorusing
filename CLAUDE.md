# Notes for Claude

- Read README.md first: it has the file layout, the commands and the design decisions (trimming rule, pitch tracking, why it isn't an artifact).
- After any change to `app.html`: run `python3 build.py`, then `python3 tests/e2e.py`, and commit the rebuilt `index.html` together with the source.
- Workflow: branch from `main`, open a pull request, and merge it yourself once the e2e test passes (the user said on 2026-12-11 that Claude may merge its own pull requests).
- Keep the page a single self-contained file. GitHub Pages serves `index.html` from `main`.
- Never commit API keys. The ElevenLabs key comes from `ELEVENLABS_API_KEY` at run time.
- The user is learning Spanish (peninsular target) and may want a Mandarin version later; for Mandarin the Pitch tab matters most.
