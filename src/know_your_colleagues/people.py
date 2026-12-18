"""Person records and their on-disk cache (out/<company>/people.json + photos/)."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Things people append to their LinkedIn name that you would not say out loud.
_NAME_SUFFIX = re.compile(r"\s*(,|\||\s[-–]\s).*$")
_PARENS = re.compile(r"\([^)]*\)")
_TITLE_PREFIX = re.compile(r"^((Dr|Prof|Dipl\.-\w+|Mag|Ing|Mr|Mrs|Ms)\.?\s+)+", re.I)
_EMOJI = re.compile(
    "[\U0001f300-\U0001faff\U00002600-\U000027bf\U0001f000-\U0001f2ff\ufe0f\u200d]+"
)


@dataclass
class Person:
    profile_url: str
    name: str
    headline: str = ""
    photo_url: str = ""
    photo_file: str = ""  # relative to the company folder, e.g. photos/jane-doe.jpg

    @property
    def id(self) -> str:
        match = re.search(r"/in/([^/?#]+)", self.profile_url)
        return match.group(1) if match else re.sub(r"\W+", "-", self.name.lower())

    @property
    def clean_name(self) -> str:
        name = _EMOJI.sub("", self.name)
        name = _NAME_SUFFIX.sub("", _PARENS.sub("", name))
        name = _TITLE_PREFIX.sub("", name.strip())
        return " ".join(name.split())

    @property
    def first_name(self) -> str:
        parts = self.clean_name.split(" ")
        return parts[0] if parts else ""

    @property
    def last_name(self) -> str:
        return " ".join(self.clean_name.split(" ")[1:])


@dataclass
class Roster:
    """All people collected for one company, persisted as JSON so runs can resume."""

    company: str
    folder: Path
    people: dict[str, Person] = field(default_factory=dict)

    @property
    def json_path(self) -> Path:
        return self.folder / "people.json"

    @property
    def photos_dir(self) -> Path:
        return self.folder / "photos"

    @classmethod
    def load(cls, company: str, out_dir: Path) -> "Roster":
        folder = out_dir / company
        roster = cls(company=company, folder=folder)
        if roster.json_path.exists():
            data = json.loads(roster.json_path.read_text(encoding="utf-8"))
            for raw in data.get("people", []):
                person = Person(**raw)
                roster.people[person.profile_url] = person
        return roster

    def add(self, person: Person) -> bool:
        """Add or update a person. Returns True if they were new."""
        existing = self.people.get(person.profile_url)
        if existing:
            existing.name = person.name or existing.name
            existing.headline = person.headline or existing.headline
            existing.photo_url = person.photo_url or existing.photo_url
            return False
        self.people[person.profile_url] = person
        return True

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        payload = {
            "company": self.company,
            "people": [asdict(p) for p in self.people.values()],
        }
        self.json_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
