import sqlite3
import zipfile

from know_your_colleagues.deck import build_deck
from know_your_colleagues.people import Person, Roster


def test_deck_has_one_card_per_person_with_photo(tmp_path):
    roster = Roster.load("acme", tmp_path)
    roster.photos_dir.mkdir(parents=True)
    for i, name in enumerate(["Jane Doe", "Max Müller"]):
        person = Person(f"https://www.linkedin.com/in/p{i}/", name, "Engineer")
        (roster.folder / f"photos/{person.id}.jpg").write_bytes(b"fake")
        person.photo_file = f"photos/{person.id}.jpg"
        roster.add(person)
    roster.add(Person("https://www.linkedin.com/in/nophoto/", "No Photo"))

    out = tmp_path / "acme.apkg"
    assert build_deck(roster, out, first_name_only=True) == 2

    with zipfile.ZipFile(out) as z:
        z.extract("collection.anki2", tmp_path)
    db = sqlite3.connect(tmp_path / "collection.anki2")
    # One card per note: photo → name only, never name → photo.
    assert db.execute("select count(*) from notes").fetchone()[0] == 2
    assert db.execute("select count(*) from cards").fetchone()[0] == 2
    fields = [row[0].split("\x1f") for row in db.execute("select flds from notes")]
    assert all(f[2] == "" for f in fields)  # last name hidden
