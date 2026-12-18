"""Walk a company's LinkedIn "People" tab in a real, logged-in browser.

LinkedIn changes its markup often. All selectors and the extraction script live
at the top of this file so they are easy to fix when that happens.
"""

from __future__ import annotations

import random
import re
import time
from pathlib import Path
from urllib.parse import quote_plus

from playwright.sync_api import BrowserContext, Page, Playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from .people import Person, Roster

LOGIN_CHECK_URL = "https://www.linkedin.com/feed/"
PEOPLE_URL = "https://www.linkedin.com/company/{slug}/people/"

SHOW_MORE_SELECTORS = [
    "button.scaffold-finite-scroll__load-button",
    "main button:has-text('Show more results')",
    "main button:has-text('Weitere Ergebnisse anzeigen')",
]

# Runs in the page. Returns one entry per people card found under <main>.
EXTRACT_JS = r"""
() => {
  const main = document.querySelector('main') || document.body;
  const cards = new Map();
  for (const a of main.querySelectorAll('a[href*="/in/"]')) {
    const url = a.href.split('?')[0].replace(/\/$/, '') + '/';
    const card = a.closest('li') || a.closest('[class*="profile-card"]') || a.parentElement;
    if (!card || cards.has(url)) continue;
    const text = (sel) => {
      const el = card.querySelector(sel);
      return el ? el.innerText.trim() : '';
    };
    const name =
      text('.artdeco-entity-lockup__title') ||
      text('[class*="lockup__title"]') ||
      (a.innerText || '').trim().split('\n')[0];
    const headline =
      text('.artdeco-entity-lockup__subtitle') ||
      text('[class*="lockup__subtitle"]');
    let photo = '';
    for (const img of card.querySelectorAll('img')) {
      const src = img.currentSrc || img.src || '';
      if (src.includes('profile-displayphoto') || src.includes('/dms/image/')) {
        photo = src;
        break;
      }
    }
    cards.set(url, { profile_url: url, name, headline, photo_url: photo });
  }
  return [...cards.values()];
}
"""

HIRES_PHOTO_SELECTORS = [
    "img.pv-top-card-profile-picture__image--show",
    "img.pv-top-card-profile-picture__image",
    "main section img[src*='profile-displayphoto']",
]

HIDDEN_NAMES = {"linkedin member", "linkedin-mitglied"}


def company_slug(company: str) -> str:
    """Accept a slug ('acme') or any company URL ('https://www.linkedin.com/company/acme/about/')."""
    match = re.search(r"linkedin\.com/company/([^/?#]+)", company)
    return (match.group(1) if match else company).strip("/ ").lower()


def pause(base: float) -> None:
    """Sleep for a human-ish, randomized amount of time."""
    time.sleep(base * random.uniform(0.7, 1.6))


def open_browser(p: Playwright, profile_dir: Path, headless: bool, channel: str | None) -> BrowserContext:
    profile_dir.mkdir(parents=True, exist_ok=True)
    kwargs = dict(
        user_data_dir=str(profile_dir),
        headless=headless,
        viewport={"width": 1280, "height": 900},
    )
    if channel:
        try:
            return p.chromium.launch_persistent_context(channel=channel, **kwargs)
        except Exception as exc:  # channel not installed: fall back to bundled Chromium
            print(f"! Could not start browser channel '{channel}' ({exc.__class__.__name__}), using bundled Chromium.")
    return p.chromium.launch_persistent_context(**kwargs)


def ensure_logged_in(page: Page, timeout_s: int = 300) -> None:
    """Open LinkedIn and wait until the user is logged in (they log in by hand)."""
    page.goto(LOGIN_CHECK_URL, wait_until="domcontentloaded")
    if _logged_in(page):
        return
    print("→ Please log in to LinkedIn in the browser window. Waiting up to 5 minutes …")
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        time.sleep(2)
        if _logged_in(page):
            print("✓ Logged in.")
            return
    raise SystemExit("Timed out waiting for LinkedIn login.")


def _logged_in(page: Page) -> bool:
    # LinkedIn's session cookie is `li_at`. It only exists once you are logged in.
    cookies = page.context.cookies("https://www.linkedin.com")
    return any(c["name"] == "li_at" for c in cookies) and "/login" not in page.url and "checkpoint" not in page.url


def _click_show_more(page: Page) -> bool:
    for selector in SHOW_MORE_SELECTORS:
        button = page.locator(selector).first
        try:
            if button.is_visible(timeout=500):
                button.scroll_into_view_if_needed()
                button.click()
                return True
        except PlaywrightTimeout:
            continue
        except Exception:
            continue
    return False


def collect_people(
    page: Page,
    roster: Roster,
    keywords: str | None,
    max_people: int,
    delay: float,
    debug: bool = False,
) -> int:
    """Scroll through the People tab, adding everyone to the roster. Returns # of new people."""
    url = PEOPLE_URL.format(slug=roster.company)
    if keywords:
        url += f"?keywords={quote_plus(keywords)}"
    print(f"→ Opening {url}")
    page.goto(url, wait_until="domcontentloaded")
    pause(delay * 2)

    if "/login" in page.url or "authwall" in page.url:
        raise SystemExit("LinkedIn asked for a login again. Run `kyc login` first.")

    new_total, seen, stale_rounds = 0, set(), 0
    while stale_rounds < 4 and len(seen) < max_people:
        found = page.evaluate(EXTRACT_JS)
        before = len(seen)
        for raw in found:
            person = Person(**raw)
            if not person.name or person.name.lower() in HIDDEN_NAMES:
                continue
            if person.profile_url in seen:
                continue
            seen.add(person.profile_url)
            if roster.add(person):
                new_total += 1
            if len(seen) >= max_people:
                break
        print(f"  … {len(seen)} people so far")
        stale_rounds = stale_rounds + 1 if len(seen) == before else 0
        roster.save()

        page.mouse.wheel(0, random.randint(1800, 3200))
        pause(delay)
        if _click_show_more(page):
            pause(delay)

    if debug:
        dump = roster.folder / "debug-people-page.html"
        dump.write_text(page.content(), encoding="utf-8")
        print(f"  (debug) Saved page HTML to {dump}")
    if not seen:
        print("! Found nobody. Is the company slug right, and can you see its People tab when logged in?")
    return new_total


def upgrade_photo_urls(page: Page, roster: Roster, delay: float) -> None:
    """Optional: open each profile to grab a larger photo than the People tab thumbnail."""
    todo = [p for p in roster.people.values() if not p.photo_file]
    for i, person in enumerate(todo, 1):
        print(f"  [{i}/{len(todo)}] {person.clean_name}")
        try:
            page.goto(person.profile_url, wait_until="domcontentloaded")
            pause(delay * 1.5)
            for selector in HIRES_PHOTO_SELECTORS:
                img = page.locator(selector).first
                if img.count():
                    src = img.get_attribute("src") or ""
                    if "/dms/image/" in src:
                        person.photo_url = src
                        break
        except Exception as exc:
            print(f"    ! skipped ({exc.__class__.__name__})")
        roster.save()


def download_photos(context: BrowserContext, roster: Roster, delay: float) -> None:
    """Download every missing photo with the logged-in browser's cookies."""
    roster.photos_dir.mkdir(parents=True, exist_ok=True)
    todo = [p for p in roster.people.values() if p.photo_url and not p.photo_file]
    print(f"→ Downloading {len(todo)} photos")
    for person in todo:
        try:
            response = context.request.get(person.photo_url)
        except Exception as exc:
            print(f"  ! {person.clean_name}: {exc.__class__.__name__}")
            continue
        if not response.ok:
            print(f"  ! {person.clean_name}: HTTP {response.status}")
            continue
        ext = ".png" if "png" in response.headers.get("content-type", "") else ".jpg"
        rel = f"photos/{person.id}{ext}"
        (roster.folder / rel).write_bytes(response.body())
        person.photo_file = rel
        roster.save()
        pause(delay / 4)
