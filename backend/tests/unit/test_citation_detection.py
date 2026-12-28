"""Citas y enlaces en documentos que no traen sus datos incrustados."""

import pytest

from rigor.domain.citations import CitationStyle
from rigor.domain.extraction.assembly import assemble
from rigor.domain.extraction.linking import CERTAIN, DOUBTFUL, PROBABLE
from rigor.domain.extraction.model import (
    Anchor,
    CitationHint,
    DetectedReference,
    ParagraphKind,
    RawDocument,
    RawParagraph,
)
from rigor.domain.projects import DocumentFormat, ExtractionWarning
from rigor.domain.values import TextSpan
from support.documents import detect, full_text, linked

APA = [
    "Brown, R., & Allison, D. (2014). Unscientific beliefs. Nutrition Reviews, 3, 10–12.",
    "García López, M., Ruiz, P., & Soto, L. (2019). Un título de prueba. Revista, 7(2), 1–9.",
    "Instituto Nacional de Estadística y Geografía. (2020). Encuesta anual. https://example.org/e",
    "Moreno, A. (2020a). Primer estudio. Revista, 1, 1–2.",
    "Moreno, A. (2020b). Segundo estudio. Revista, 2, 3–4.",
    "Müller, K. (2018). Ein Versuch. Zeitschrift, 5, 6–7.",
]
NUMBERED = [
    f"[{number}] A. Autor{number}, “Título número {number},” Revista, vol. 1, 2020."
    for number in range(1, 10)
]


def test_every_marker_is_the_text_at_its_position() -> None:
    extraction = detect(
        "Primero (Müller, 2018). Después, Moreno (2020a) lo repite.",
        "Otro párrafo (Brown y Allison, 2014).",
        references=APA,
    )

    text = full_text(extraction)
    assert len(extraction.citations) == 3
    for citation in extraction.citations:
        assert text[citation.span.start : citation.span.end] == citation.marker


@pytest.mark.parametrize(
    ("text", "keys"),
    [
        ("Se confirmó (Müller, 2018).", ["muller2018"]),
        ("Se confirmó (Muller, 2018).", ["muller2018"]),
        ("Como señala Müller (2018), sí.", ["muller2018"]),
        ("According to Müller’s (2018) work, yes.", ["muller2018"]),
        ("Brown & Allison (2014) lo discuten.", ["brown2014"]),
        ("Se discute (Brown and Allison, 2014).", ["brown2014"]),
        ("Hay datos (García López et al., 2019).", ["garcialopez2019"]),
        ("Hay datos (García et al., 2019).", ["garcialopez2019"]),
        ("Hay datos (véase García López, Ruiz y Soto, 2019).", ["garcialopez2019"]),
        ("Hay datos (Müller, 2018; Brown y Allison, 2014).", ["muller2018", "brown2014"]),
        ("Dos estudios (Moreno, 2020a, 2020b).", ["moreno2020a", "moreno2020b"]),
        ("Dos estudios (Moreno, 2020a, b).", ["moreno2020a", "moreno2020b"]),
        (
            "Oficial (Instituto Nacional de Estadística y Geografía, 2020).",
            ["institutonacionaldeestadisticaygeografia2020"],
        ),
        ("Oficial (INEG, 2020).", ["institutonacionaldeestadisticaygeografia2020"]),
        ("Hay datos (Brown y colaboradores, 2014; ver también 2014).", ["brown2014"]),
    ],
)
def test_author_and_year(text: str, keys: list[str]) -> None:
    [citation] = detect(text, references=APA).citations

    assert linked(citation) == keys
    assert citation.style is CitationStyle.AUTHOR_YEAR
    assert citation.missing_keys == ()
    assert {link.confidence for link in citation.links} == {CERTAIN}


def test_what_looks_like_a_date_is_not_a_citation() -> None:
    extraction = detect(
        "En marzo (Enero, 2019) hubo 12 casos (2018) y (Figura 2, 2020).",
        "Rige la norma (del 3 de mayo de 2018) y el valor (n = 2018).",
        "Según (2018) y (Según, 2018) no nombran a nadie.",
        "Hubo 3 Casos (ver el Anexo 4 Bis, 2018) y (durante 2018).",
        references=APA,
    )

    assert extraction.citations == ()


def test_ambiguous_citations_are_not_guessed() -> None:
    [citation] = detect("Hay un estudio (Moreno, 2020).", references=APA).citations

    assert citation.links == ()
    assert citation.missing_keys == ("Moreno, 2020",)


def test_letters_missing_from_the_bibliography_follow_the_title() -> None:
    references = [
        "Moreno, A. (2020). Zonas de estudio. Revista, 1, 1–2.",
        "Moreno, A. (2020). Aulas abiertas. Revista, 2, 3–4.",
    ]

    [citation] = detect("Hay un estudio (Moreno, 2020b).", references=references).citations

    assert linked(citation) == ["moreno2020"]
    assert citation.links[0].confidence == PROBABLE


@pytest.mark.parametrize(
    ("text", "confidence"),
    [
        # La bibliografía dice 2018 y el texto, 2019.
        ("Hay datos (Müller, 2019).", DOUBTFUL),
        # Falta un autor.
        ("Hay datos (Brown, 2014).", DOUBTFUL),
        # Sobra la letra.
        ("Hay datos (Müller, 2018a).", PROBABLE),
    ],
)
def test_doubtful_links_have_low_confidence(text: str, confidence: float) -> None:
    [citation] = detect(text, references=APA).citations

    [link] = citation.links
    assert link.confidence == confidence


@pytest.mark.parametrize(
    "text", ["Hay datos (Villaseca, 2018).", "Hay datos (Müller, 2003).", "Datos (Müller, s. f.)."]
)
def test_citations_without_a_reference_are_kept(text: str) -> None:
    [citation] = detect(text, references=APA).citations

    assert citation.links == ()
    assert len(citation.missing_keys) == 1


def test_undated_works() -> None:
    references = [*APA, "Pérez, J. (s. f.). Un folleto. Editorial Ficticia."]

    first, second = detect(
        "Un folleto lo dice (Pérez, s. f.). Otro también (Pérez, s. f., b).", references=references
    ).citations

    assert linked(first) == linked(second) == ["perez"]


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("Se sabe [2].", ["2"]),
        ("Se sabe [1, 3].", ["1", "3"]),
        ("Se sabe [3–7].", ["3", "4", "5", "6", "7"]),
        ("Se sabe [3-5, 8].", ["3", "4", "5", "8"]),
        ("Se sabe [1], [2], [4].", ["1", "2", "4"]),
        ("Se sabe [1]–[3].", ["1", "2", "3"]),
        ("Se sabe [7–3].", ["7", "3"]),
    ],
)
def test_numbers_and_ranges(text: str, numbers: list[str]) -> None:
    [citation] = detect(text, references=NUMBERED).citations

    assert linked(citation) == numbers
    assert citation.style is CitationStyle.NUMERIC


def test_numbers_outside_the_bibliography() -> None:
    extraction = detect("Un intervalo [0, 1] no es una cita. Esto sí [2, 40].", references=NUMBERED)

    [citation] = extraction.citations
    assert linked(citation) == ["2"]
    assert citation.missing_keys == ("40",)


def test_numbers_in_parentheses_only_without_another_style() -> None:
    vancouver = [text.replace("[", "").replace("]", ".", 1) for text in NUMBERED]

    [citation] = detect("Se sabe (2, 3). Faltan datos (40).", references=vancouver).citations

    assert linked(citation) == ["2", "3"]


def test_dates_in_parentheses_do_not_cite_in_latex_with_commands() -> None:
    text = "Se sabe \\cite{a}. Fue antes (Rivas, 1999) y después (Müller, 2018)."
    raw = RawDocument(
        format=DocumentFormat.LATEX,
        paragraphs=(
            RawParagraph(text=text, hints=(CitationHint(span=TextSpan(8, 16), keys=("a",)),)),
        ),
        references=(
            DetectedReference(key="a", authors=("Müller, K.",), year=2018),
            DetectedReference(key="b", doi="10.1000/b"),
        ),
    )

    extraction = assemble(raw)

    assert [item.marker for item in extraction.citations] == ["\\cite{a}", "(Müller, 2018)"]
    assert [linked(item) for item in extraction.citations] == [["a"], ["a"]]


def test_superscripts() -> None:
    raised = RawParagraph(
        text="Es un hecho.1,2 Mide 10 m2 y pesa poco3–5.",
        superscripts=(TextSpan(12, 14), TextSpan(14, 15), TextSpan(25, 26), TextSpan(38, 41)),
    )

    first, second = detect(raised, references=NUMBERED).citations

    assert (linked(first), linked(second)) == (["1", "2"], ["3", "4", "5"])
    assert first.style is CitationStyle.SUPERSCRIPT
    assert first.sentence == "Es un hecho.1,2"


def test_unicode_superscripts() -> None:
    [citation] = detect("Es un hecho²⁻⁴ en 10 m².", references=NUMBERED).citations

    assert linked(citation) == ["2", "3", "4"]


def test_a_numbered_list_wins_over_a_few_dates() -> None:
    extraction = detect(
        "Moreno (2021) y Ruiz (2020) lo midieron. Se confirmó [3].", references=NUMBERED
    )

    assert [citation.marker for citation in extraction.citations] == ["[3]"]


@pytest.mark.parametrize(
    ("text", "quoted_text", "cited_page"),
    [
        (
            "Afirma que «el efecto fue moderado» (Müller, 2018, p. 14).",
            "el efecto fue moderado",
            "14",
        ),
        ("Müller (2018) dice: “el efecto fue muy leve”.", "el efecto fue muy leve", None),
        ('It is "a rather small effect" (Müller, 2018, pp. 3–5).', "a rather small effect", "3-5"),
        ("Es «moderado» (Müller, 2018, pág. 14).", "moderado", "14"),
        ("Müller (2018) dice «uno dos tres» y «cuatro cinco seis».", "uno dos tres", None),
        ("El llamado «efecto» se repite (Müller, 2018).", None, None),
        ("Es leve (Müller, 2018: 14).", None, "14"),
    ],
)
def test_quotations(text: str, quoted_text: str | None, cited_page: str | None) -> None:
    [citation] = detect(text, references=APA).citations

    assert (citation.quoted_text, citation.cited_page) == (quoted_text, cited_page)


def test_a_quotation_belongs_to_one_citation() -> None:
    first, second = detect(
        "Se dijo «el efecto fue moderado» (Müller, 2018) y luego se negó (Moreno, 2020a).",
        references=APA,
    ).citations

    assert first.quoted_text == "el efecto fue moderado"
    assert second.quoted_text is None


@pytest.mark.parametrize(
    ("before", "sentence", "after"),
    [
        ("Uno. ", "El Dr. Soto midió 3.5 cm (Müller, 2018).", " Tres."),
        ("Uno. ", "¿Es así (Müller, 2018)?", " Tres."),
        ("Uno. ", "Dice «Basta. Ya.» y calla (Müller, 2018).", " Tres."),
        ("Uno. ", "Sigue así. (Müller, 2018).", " Tres."),
        ("Uno. ", "(Müller, 2018) lo dice.", ""),
        ("Uno... ", "Y así sigue (Müller, 2018)", ""),
        ("", "Según A. Soto y J. Ruiz, sí (Müller, 2018).", ""),
    ],
)
def test_the_sentence_of_a_citation(before: str, sentence: str, after: str) -> None:
    [citation] = detect(f"{before}{sentence}{after}", references=APA).citations

    assert citation.sentence == sentence


def test_a_note_that_only_cites_supports_the_sentence_that_calls_it() -> None:
    body = RawParagraph(text="El efecto es leve. Nadie lo discute.", page=3)
    note = RawParagraph(
        text="Müller (2018).", kind=ParagraphKind.FOOTNOTE, anchor=Anchor(0, 18), page=3
    )
    comment = RawParagraph(
        text="Otra lectura es posible, según Müller (2018).",
        kind=ParagraphKind.FOOTNOTE,
        anchor=Anchor(0, 36),
    )

    first, second = detect(body, note, comment, references=APA).citations

    assert first.style is second.style is CitationStyle.FOOTNOTE
    assert (first.sentence, first.page) == ("El efecto es leve.", 3)
    assert second.sentence == comment.text


def test_a_document_without_a_bibliography() -> None:
    extraction = detect("Se sabe (Müller, 2018).")

    assert extraction.references == ()
    assert extraction.warnings == {ExtractionWarning.BIBLIOGRAPHY_NOT_FOUND}
    assert extraction.citations[0].missing_keys == ("Müller, 2018",)


def test_the_bibliography_ends_at_the_next_heading() -> None:
    extraction = detect(
        "Se sabe (Müller, 2018).",
        RawParagraph(text="5. Bibliografía"),
        RawParagraph(text=APA[-1]),
        RawParagraph(text="Una tabla", kind=ParagraphKind.TABLE),
        RawParagraph(text="Anexo", kind=ParagraphKind.HEADING),
        RawParagraph(text="Más datos (Moreno, 2020a)."),
    )

    assert [reference.key for reference in extraction.references] == ["muller2018"]
    assert len(extraction.citations) == 2


def test_references_with_the_same_name_get_different_keys() -> None:
    references = [APA[-1], APA[-1].replace("Ein Versuch", "Noch ein Versuch")]

    extraction = detect("Texto.", references=references)

    assert [item.key for item in extraction.references] == ["muller2018", "muller2018-2"]


def suggest(
    text: str, *hints: tuple[str, str], references: tuple[DetectedReference, ...]
) -> list[str]:
    """Las claves enlazadas cuando el lector del PDF sugiere qué cita cada marca."""
    found = tuple(
        CitationHint(
            span=TextSpan(text.index(marker), text.index(marker) + len(marker)),
            keys=(key,) if key else (),
            is_exact=False,
            page=7,
        )
        for marker, key in hints
    )
    raw = RawDocument(
        format=DocumentFormat.PDF,
        paragraphs=(RawParagraph(text=text, hints=found),),
        references=references,
    )
    extraction = assemble(raw)
    assert all(citation.page == 7 for citation in extraction.citations)
    return [f"{citation.marker}→{','.join(linked(citation))}" for citation in extraction.citations]


def test_suggestions_of_the_pdf_reader() -> None:
    numbered = tuple(
        DetectedReference(key=f"b{number}", number=number, authors=(f"Autor{number}, A.",))
        for number in range(1, 9)
    )
    dated = (
        DetectedReference(key="b0", authors=("Soto, L.",), year=2015),
        DetectedReference(key="b1", authors=("Ruiz, P.",), year=2016),
    )

    split = suggest(
        "Se sabe [1,[3][4][5]8] bien.",
        ("[1,", "b1"),
        ("[3]", "b3"),
        ("[4]", ""),
        ("[5]", ""),
        ("8]", "b8"),
        references=numbered,
    )
    covered = suggest("Se sabe (Sotto, 2015).", ("(Sotto, 2015)", "b0"), references=dated)
    alone = suggest("Lo dice (Ruiz en prensa).", ("(Ruiz en prensa)", "b1"), references=dated)
    number = suggest("Lo dice (16) y [ 16 ].", ("(16)", "b1"), ("[ 16 ]", "b1"), references=dated)

    assert split == ["[1,[3][4][5]8]→3,4,5,1,8"]
    assert covered == ["(Sotto, 2015)→soto2015"]
    assert alone == ["(Ruiz en prensa)→ruiz2016"]
    assert number == ["(16)→ruiz2016", "[ 16 ]→ruiz2016"]
