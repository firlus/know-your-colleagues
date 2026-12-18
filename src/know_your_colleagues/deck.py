"""Build a one-way (photo → name) Anki deck from a Roster."""

from __future__ import annotations

import hashlib
import html
import shutil
import tempfile
from pathlib import Path

import genanki

from .people import Roster

# Fixed IDs so re-imports update the same note type instead of creating copies.
MODEL_ID = 1_734_533_771

CSS = """
.card { font-family: system-ui, sans-serif; text-align: center; background: #fafafa; color: #222; }
.photo img { max-width: 320px; max-height: 320px; border-radius: 50%; object-fit: cover; }
.prompt { margin-top: .8em; color: #888; font-size: .9em; }
.first { font-size: 2.2em; font-weight: 600; margin-top: .4em; }
.last { font-size: 1.3em; color: #555; }
.role { margin-top: .6em; font-size: .85em; color: #777; }
.nightMode .card, .night_mode .card { background: #1e1e1e; color: #eee; }
"""

FRONT = """
<div class="photo">{{Photo}}</div>
<div class="prompt">Who is this?</div>
"""

BACK = """
{{FrontSide}}
<hr id="answer">
<div class="first">{{FirstName}}</div>
{{#LastName}}<div class="last">{{LastName}}</div>{{/LastName}}
{{#Role}}<div class="role">{{Role}}</div>{{/Role}}
"""

MODEL = genanki.Model(
    MODEL_ID,
    "Know Your Colleagues (photo → name)",
    fields=[
        {"name": "Photo"},
        {"name": "FirstName"},
        {"name": "LastName"},
        {"name": "Role"},
        {"name": "ProfileUrl"},
    ],
    # A single template means a single card per person: photo → name, never the reverse.
    templates=[{"name": "Photo → Name", "qfmt": FRONT, "afmt": BACK}],
    css=CSS,
    sort_field_index=1,
)


def _deck_id(company: str) -> int:
    return int(hashlib.sha1(f"kyc:{company}".encode()).hexdigest()[:8], 16)


def build_deck(
    roster: Roster,
    output: Path,
    deck_name: str | None = None,
    first_name_only: bool = False,
    show_role: bool = True,
) -> int:
    """Write an .apkg file. Returns the number of cards. People without a photo are skipped."""
    deck = genanki.Deck(_deck_id(roster.company), deck_name or f"Colleagues – {roster.company}")
    media: list[str] = []

    with tempfile.TemporaryDirectory(prefix="kyc-") as tmp:
        for person in sorted(roster.people.values(), key=lambda p: p.clean_name.lower()):
            source = roster.folder / person.photo_file if person.photo_file else None
            if not source or not source.exists():
                continue
            # Anki stores all media in one flat folder, so prefix with the company.
            media_name = f"kyc_{roster.company}_{source.name}"
            target = Path(tmp) / media_name
            shutil.copyfile(source, target)
            media.append(str(target))

            note = genanki.Note(
                model=MODEL,
                fields=[
                    f'<img src="{html.escape(media_name)}">',
                    html.escape(person.first_name),
                    "" if first_name_only else html.escape(person.last_name),
                    html.escape(person.headline) if show_role else "",
                    html.escape(person.profile_url),
                ],
                # Stable GUID: re-importing an updated deck adds new hires, no duplicates.
                guid=genanki.guid_for("kyc", person.profile_url),
                tags=["know-your-colleagues", roster.company],
            )
            deck.add_note(note)

        output.parent.mkdir(parents=True, exist_ok=True)
        package = genanki.Package(deck)
        package.media_files = media
        package.write_to_file(str(output))

    return len(deck.notes)
