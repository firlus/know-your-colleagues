"""Command line: `kyc login`, `kyc scrape <company>`, `kyc deck <company>`, `kyc run <company>`."""

from __future__ import annotations

import argparse
from pathlib import Path

from . import __version__
from .people import Roster

DEFAULT_OUT = Path("out")
DEFAULT_PROFILE = Path(".browser-profile")


def _add_browser_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--profile-dir", type=Path, default=DEFAULT_PROFILE,
                        help="where the browser keeps your LinkedIn login (default: %(default)s)")
    parser.add_argument("--channel", default="chrome",
                        help="installed browser to use: chrome, msedge, … or '' for bundled Chromium (default: %(default)s)")
    parser.add_argument("--headless", action="store_true",
                        help="hide the browser window (only works once you are logged in)")


def _add_scrape_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--max", type=int, default=300, dest="max_people",
                        help="stop after this many people (default: %(default)s)")
    parser.add_argument("--keywords",
                        help="only people matching these keywords, e.g. a team, title or city")
    parser.add_argument("--delay", type=float, default=2.5,
                        help="average pause between page actions in seconds (default: %(default)s)")
    parser.add_argument("--hires", action="store_true",
                        help="open every profile for a sharper photo (slow, one page view per person)")
    parser.add_argument("--debug", action="store_true",
                        help="save the People page HTML to help fix selectors")


def _add_deck_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--first-name-only", action="store_true",
                        help="put only the first name on the back of the card")
    parser.add_argument("--no-role", action="store_true",
                        help="hide the LinkedIn headline on the back of the card")
    parser.add_argument("--deck-name", help="Anki deck name (default: 'Colleagues – <company>')")
    parser.add_argument("-o", "--output", type=Path,
                        help="output .apkg path (default: out/<company>/<company>.apkg)")


def cmd_login(args: argparse.Namespace) -> None:
    from playwright.sync_api import sync_playwright

    from .scrape import ensure_logged_in, open_browser

    with sync_playwright() as p:
        context = open_browser(p, args.profile_dir, headless=False, channel=args.channel or None)
        page = context.pages[0] if context.pages else context.new_page()
        ensure_logged_in(page)
        print(f"✓ Login saved in {args.profile_dir}/. You can close the browser now.")
        context.close()


def cmd_scrape(args: argparse.Namespace) -> Roster:
    from playwright.sync_api import sync_playwright

    from .scrape import collect_people, company_slug, download_photos, ensure_logged_in, open_browser, upgrade_photo_urls

    roster = Roster.load(company_slug(args.company), args.out)
    with sync_playwright() as p:
        context = open_browser(p, args.profile_dir, headless=args.headless, channel=args.channel or None)
        page = context.pages[0] if context.pages else context.new_page()
        ensure_logged_in(page)
        new = collect_people(page, roster, args.keywords, args.max_people, args.delay, args.debug)
        print(f"✓ {len(roster.people)} people in {roster.json_path} ({new} new)")
        if args.hires:
            print("→ Fetching sharper photos from individual profiles")
            upgrade_photo_urls(page, roster, args.delay)
        download_photos(context, roster, args.delay)
        context.close()

    with_photo = sum(1 for person in roster.people.values() if person.photo_file)
    print(f"✓ {with_photo}/{len(roster.people)} people have a photo")
    return roster


def cmd_deck(args: argparse.Namespace, roster: Roster | None = None) -> None:
    from .deck import build_deck
    from .scrape import company_slug

    roster = roster or Roster.load(company_slug(args.company), args.out)
    if not roster.people:
        raise SystemExit(f"No people saved for '{roster.company}' yet. Run `kyc scrape {roster.company}` first.")
    output = args.output or roster.folder / f"{roster.company}.apkg"
    count = build_deck(
        roster,
        output,
        deck_name=args.deck_name,
        first_name_only=args.first_name_only,
        show_role=not args.no_role,
    )
    print(f"✓ Wrote {count} cards to {output}")
    print("  Import it in Anki via File → Import (or double-click the file).")


def cmd_run(args: argparse.Namespace) -> None:
    cmd_deck(args, cmd_scrape(args))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kyc",
        description="Know Your Colleagues: turn a company's LinkedIn People tab into a photo → name Anki deck.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help="folder for collected data and decks (default: %(default)s)")
    sub = parser.add_subparsers(dest="command", required=True)

    login = sub.add_parser("login", help="open a browser window to log in to LinkedIn once")
    _add_browser_args(login)
    login.set_defaults(func=cmd_login)

    company_help = "LinkedIn company slug or URL, e.g. 'acme' or https://www.linkedin.com/company/acme/"

    scrape = sub.add_parser("scrape", help="collect names and photos from the company's People tab")
    scrape.add_argument("company", help=company_help)
    _add_browser_args(scrape)
    _add_scrape_args(scrape)
    scrape.set_defaults(func=cmd_scrape)

    deck = sub.add_parser("deck", help="build the Anki deck from already collected data")
    deck.add_argument("company", help=company_help)
    _add_deck_args(deck)
    deck.set_defaults(func=cmd_deck)

    run = sub.add_parser("run", help="scrape, then build the deck (the usual choice)")
    run.add_argument("company", help=company_help)
    _add_browser_args(run)
    _add_scrape_args(run)
    _add_deck_args(run)
    run.set_defaults(func=cmd_run)

    return parser


def main() -> None:
    args = build_parser().parse_args()
    try:
        args.func(args)
    except KeyboardInterrupt:
        print("\nStopped. Everything collected so far is saved, so just run the command again to continue.")
