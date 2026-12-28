import pytest

from rigor.domain.bibliography import ReferenceType
from rigor.domain.extraction.entries import (
    find_doi,
    is_bibliography_heading,
    read_entries,
    read_entry,
    split_authors,
)


@pytest.mark.parametrize(
    ("text", "authors", "title", "year", "venue", "volume", "pages"),
    [
        (
            "Moreno, A. B., & Ruiz Soto, P. (2021). Un estudio. Revista de Pruebas, 4(2), 10–20.",
            ("Moreno, A. B.", "Ruiz Soto, P."),
            "Un estudio",
            2021,
            "Revista de Pruebas",
            "4",
            "10-20",
        ),
        (
            "A. B. Moreno and P. Ruiz, “A study,” Test Journal, vol. 4, no. 2, pp. 10–20, 2021.",
            ("Moreno, A. B.", "Ruiz, P."),
            "A study",
            2021,
            "Test Journal",
            "4",
            "10-20",
        ),
        (
            "Moreno AB, Ruiz P, et al. A study of tests. Test Journal. 2021;4(2):10-20.",
            ("Moreno, A. B.", "Ruiz, P."),
            "A study of tests",
            2021,
            "Test Journal",
            "4",
            "10-20",
        ),
    ],
)
def test_common_formats(
    text: str,
    authors: tuple[str, ...],
    title: str,
    year: int,
    venue: str,
    volume: str,
    pages: str,
) -> None:
    entry = read_entry(text, text)

    assert (entry.authors, entry.title, entry.year) == (authors, title, year)
    assert (entry.venue, entry.volume, entry.pages) == (venue, volume, pages)
    assert entry.type is ReferenceType.ARTICLE


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Soto, L. (2019). Un caso [Tesis de maestría]. Universidad Ficticia.",
            ReferenceType.THESIS,
        ),
        ("Soto, L. (2019). Un caso. En P. Ruiz (Eds.), Casos.", ReferenceType.CHAPTER),
        ("Instituto Ficticio. (2019). Informe anual.", ReferenceType.REPORT),
        ("Instituto Ficticio. (2019). Dataset de lluvia.", ReferenceType.DATASET),
        ("Soto, L. (2019). Un software. Editorial.", ReferenceType.SOFTWARE),
        ("Soto, L. (2019). Una página. https://example.org/a.", ReferenceType.WEB),
        ("Soto, L. (2019). Un libro. Editorial Ficticia.", ReferenceType.OTHER),
    ],
)
def test_type(text: str, expected: ReferenceType) -> None:
    assert read_entry(text, text).type is expected


def test_repeated_separators_do_not_create_authors() -> None:
    assert split_authors("Moreno AB, , Ruiz P") == ("Moreno, A. B.", "Ruiz, P.")


def test_the_address_loses_its_final_period() -> None:
    text = "Instituto Ficticio. (2019). Una página. Recuperado de https://example.org/a."

    entry = read_entry(text, text)

    assert (entry.url, entry.authors) == ("https://example.org/a", ("Instituto Ficticio",))


@pytest.mark.parametrize("text", ["Texto suelto", "(2020).", "Sin fecha ni autor conocido aquí"])
def test_entries_that_do_not_follow_any_format_keep_their_text(text: str) -> None:
    assert read_entry(text, text).original_text == text


def test_only_the_start_of_an_endless_entry_is_read() -> None:
    text = "Moreno, A. (2021). Un estudio. Revista, 4, 1-2. " + "A" * 200_000

    entry = read_entry(text, text)

    assert (entry.title, entry.year) == ("Un estudio", 2021)
    assert entry.original_text == text


@pytest.mark.parametrize(
    ("text", "doi"),
    [
        ("https://doi.org/10.1000/ABC.1.", "10.1000/abc.1"),
        ("doi:10.1016/S0140-6736(05)67889-0", "10.1016/s0140-6736(05)67889-0"),
        ("(10.1000/abc)", "10.1000/abc"),
        ("sin identificador", None),
    ],
)
def test_doi(text: str, doi: str | None) -> None:
    assert find_doi(text) == doi


def test_labels_number_the_list_only_if_most_entries_have_one() -> None:
    labelled = read_entries(["[3] Uno.", "[7] Dos.", "Sin número."])
    plain = read_entries(["2021. Una fecha suelta.", "Dos.", "Tres."])

    assert [entry.number for entry in labelled] == [3, 7, 3]
    assert [entry.number for entry in plain] == [1, 2, 3]


@pytest.mark.parametrize(
    "text", ["REFERENCIAS", "5. Bibliografía", "IV References", "Works cited:"]
)
def test_headings(text: str) -> None:
    assert is_bibliography_heading(text)


def test_a_paragraph_about_references_is_not_a_heading() -> None:
    assert not is_bibliography_heading("Referencias al marco legal")
