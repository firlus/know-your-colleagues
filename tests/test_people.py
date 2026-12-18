import pytest

from know_your_colleagues.people import Person
from know_your_colleagues.scrape import company_slug


@pytest.mark.parametrize(
    ("raw", "first", "last"),
    [
        ("Jane Doe", "Jane", "Doe"),
        ("Jane Doe, PhD", "Jane", "Doe"),
        ("Dr. Anna Schmidt", "Anna", "Schmidt"),
        ("Prof. Dr. Max Mustermann, MBA", "Max", "Mustermann"),
        ("Anna (Annie) van der Berg", "Anna", "van der Berg"),
        ("Max Müller 🚀", "Max", "Müller"),
        ("Tom Lee | Hiring!", "Tom", "Lee"),
        ("Drew Barry", "Drew", "Barry"),
        ("Cher", "Cher", ""),
    ],
)
def test_name_cleanup(raw, first, last):
    person = Person("https://www.linkedin.com/in/x/", raw)
    assert (person.first_name, person.last_name) == (first, last)


def test_id_from_profile_url():
    assert Person("https://www.linkedin.com/in/jane-doe-123/", "Jane").id == "jane-doe-123"


@pytest.mark.parametrize(
    ("company", "slug"),
    [
        ("acme", "acme"),
        ("https://www.linkedin.com/company/Acme-GmbH/about/", "acme-gmbh"),
        ("linkedin.com/company/foo?trk=bar", "foo"),
    ],
)
def test_company_slug(company, slug):
    assert company_slug(company) == slug
