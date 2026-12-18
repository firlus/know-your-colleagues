# Know Your Colleagues

Starting a new job and bad with names? **Know Your Colleagues** walks through the LinkedIn *People* tab of your new employer and turns everyone listed there into an [Anki](https://apps.ankiweb.net/) deck.

- **Front:** their profile photo. *Who is this?*
- **Back:** first name (large), last name, and their LinkedIn headline as a hint.

The cards only go one way, from face to name, because that's what you need at the coffee machine on day one.

It runs in a real browser on your machine, using your own LinkedIn login. Nothing is uploaded anywhere.

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs the right Python for you)
- Google Chrome. Without Chrome, run `uv run playwright install chromium` once and pass `--channel ""`.
- A LinkedIn account
- Anki, to study the deck

## Quick start

```bash
git clone https://github.com/<you>/know-your-colleagues.git
cd know-your-colleagues
uv sync

# 1. Log in once. A browser window opens; log in to LinkedIn there.
uv run kyc login

# 2. Collect people + photos and build the deck.
uv run kyc run https://www.linkedin.com/company/<your-new-employer>/
```

This leaves `out/<company>/<company>.apkg`. Double-click it or use **File → Import** in Anki.

You can pass the company as a full URL or just its slug (the part after `/company/`).

## Commands

| Command | What it does |
| --- | --- |
| `kyc login` | Opens a browser so you can log in. The session is kept in `.browser-profile/`. |
| `kyc scrape <company>` | Collects names, headlines and photos into `out/<company>/`. |
| `kyc deck <company>` | Builds the `.apkg` from what has been collected. It doesn't open a browser. |
| `kyc run <company>` | Runs `scrape`, then `deck`. |

Useful options:

- `--max 150` stops after 150 people (default 300).
- `--keywords "Munich"` only includes people matching a team, title or city. Small offices of big companies need this.
- `--first-name-only` keeps the last name off the card.
- `--no-role` hides the LinkedIn headline.
- `--hires` opens every profile for a sharper photo. It's slower and means many more page views.
- `--delay 4` waits longer between actions (default 2.5 s, randomized).
- `--headless` hides the browser window after you have logged in once.
- `--debug` saves the People page HTML, to help when LinkedIn changes its layout.
- `--out <dir>` (before the command) changes where data goes. The default is `out/`.

Runs are resumable. Everything is cached in `out/<company>/people.json` and `photos/`. If you stop with Ctrl+C, run the same command again to continue.

Re-importing an updated deck later adds new hires without duplicating anyone, and your review progress is kept.

## Things to know

- **Only what you can see.** The tool reads the *People* tab exactly as your account sees it. LinkedIn hides some members ("LinkedIn Member") and caps long lists, and the tool skips anyone without a profile photo.
- **LinkedIn's Terms of Service forbid automated scraping.** This tool is meant for one person preparing for their own job. It works slowly and at human pace, but your account can still be rate-limited or flagged. Keep `--max` reasonable, don't run it in a loop, and use it at your own risk.
- **Privacy (GDPR and similar).** Names and photos are personal data. Keep the deck to yourself. Don't share it, publish it or upload it to AnkiWeb's shared decks, and delete `out/` once you know everyone. `.gitignore` already keeps `out/`, `*.apkg` and your browser profile out of git.
- **LinkedIn changes its markup.** If the tool finds nobody, run it with `--debug` and adjust the selectors at the top of `src/know_your_colleagues/scrape.py`. PRs welcome.

## Development

```bash
uv sync
uv run pytest
```

## License

MIT
