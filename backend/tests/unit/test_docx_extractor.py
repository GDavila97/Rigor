import base64
from collections.abc import Mapping

import pytest

from rigor.adapters.documents.docx import DocxExtractor
from rigor.domain.bibliography import ReferenceDataSource, ReferenceType
from rigor.domain.citations import CitationStyle
from rigor.domain.extraction.linking import EXACT
from rigor.domain.extraction.model import Extraction, ParagraphKind
from rigor.domain.projects import ExtractionWarning
from rigor.ports.extractor import ExtractionError, ExtractionFailure
from rigor.ports.file_storage import FileExtension
from support.documents import (
    MORENO,
    citation_data,
    extract,
    field_run,
    linked,
    make_docx,
    make_footnotes,
    make_styles,
    make_zip,
    paragraph,
    superscript,
    text_run,
    zotero,
)

RUIZ: Mapping[str, object] = {
    "id": 2,
    "type": "book",
    "title": "Un libro de prueba",
    "author": [{"literal": "Instituto Ficticio"}, "dañado"],
    "issued": {"raw": "2019-03"},
    "publisher": "Editorial Ficticia",
}
RELATIONSHIPS = (
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="r1" Type="http://example.org/{kind}" Target="{target}"'
    ' TargetMode="External"/></Relationships>'
)


def read(body: str, parts: Mapping[str, str | bytes] | None = None) -> Extraction:
    return extract(DocxExtractor(), make_docx(body, parts), FileExtension.DOCX)


def bibliography(*entries: str) -> str:
    return paragraph("Referencias") + "".join(paragraph(entry) for entry in entries)


def test_zotero_fields_are_exact() -> None:
    extraction = read(
        paragraph("Se confirmó ", zotero("(Moreno, 2021, p. 12)", MORENO, locator="12"), ".")
    )

    [citation] = extraction.citations
    [reference] = extraction.references
    assert citation.marker == "(Moreno, 2021, p. 12)"
    assert citation.sentence == "Se confirmó (Moreno, 2021, p. 12)."
    assert (citation.cited_page, citation.style) == ("12", CitationStyle.AUTHOR_YEAR)
    assert [(link.key, link.confidence) for link in citation.links] == [("moreno2021", EXACT)]
    assert reference.key == "moreno2021"
    assert (reference.title, reference.authors, reference.year) == (
        "Un estudio de prueba",
        ("Moreno, Ana",),
        2021,
    )
    assert (reference.doi, reference.type) == ("10.0000/prueba", ReferenceType.ARTICLE)
    assert reference.data_source is ReferenceDataSource.REFERENCE_MANAGER


def test_a_zotero_field_with_several_works() -> None:
    extraction = read(
        paragraph("Uno ", zotero("(Moreno, 2021; Instituto Ficticio, 2019)", MORENO, RUIZ), "."),
    )

    assert linked(extraction.citations[0]) == ["moreno2021", "institutoficticio2019"]
    assert extraction.references[1].venue == "Editorial Ficticia"


def test_embedded_data_is_combined_with_the_written_list() -> None:
    entry = "Moreno, A. (2021). Un estudio de prueba. Revista de Pruebas, 4, 10–20."
    extraction = read(
        paragraph("Se confirmó ", zotero("(Moreno, 2021)", MORENO), " y (Soto, 2015).")
        + paragraph("Referencias")
        + paragraph(field_run(" ADDIN ZOTERO_BIBL {} CSL_BIBLIOGRAPHY ", entry))
        + paragraph("Soto, L. (2015). Escrita a mano. Revista, 1, 1–2.")
    )

    keys = [reference.key for reference in extraction.references]
    assert "moreno2021" in keys
    assert extraction.references[keys.index("moreno2021")].original_text == entry


@pytest.mark.parametrize(
    "instruction",
    ["ADDIN CSL_CITATION {data}", "ADDIN Mendeley Citation{{1}} CSL_CITATION {data}"],
)
def test_mendeley_fields(instruction: str) -> None:
    data = citation_data(MORENO)

    extraction = read(
        paragraph("Se confirmó ", field_run(instruction.replace("{data}", data), "[1]"), ".")
    )

    [citation] = extraction.citations
    assert (citation.marker, citation.style) == ("[1]", CitationStyle.NUMERIC)
    assert citation.links[0].confidence == EXACT


def mendeley_control(tag: str, result: str) -> str:
    return (
        f'<w:sdt><w:sdtPr><w:tag w:val="{tag}"/></w:sdtPr>'
        f"<w:sdtContent>{result}</w:sdtContent></w:sdt>"
    )


def test_mendeley_cite_controls() -> None:
    encoded = base64.b64encode(citation_data(MORENO).encode()).decode().rstrip("=")
    extraction = read(
        paragraph(
            "Se confirmó ",
            mendeley_control(f"MENDELEY_CITATION_v3_{encoded}", text_run("(Moreno, 2021)")),
            ".",
        )
        + mendeley_control(
            "MENDELEY_BIBLIOGRAPHY",
            paragraph("Moreno, A. (2021). Un estudio de prueba. Revista, 4, 10–20."),
        )
    )

    assert linked(extraction.citations[0]) == ["moreno2021"]
    assert extraction.paragraphs[-1].kind is ParagraphKind.REFERENCE


@pytest.mark.parametrize(
    "citation",
    [
        field_run("ADDIN ZOTERO_ITEM CSL_CITATION sin datos", "(Moreno, 2021)"),
        field_run("ADDIN ZOTERO_ITEM CSL_CITATION {dañado", "(Moreno, 2021)"),
        field_run(
            'ADDIN ZOTERO_ITEM CSL_CITATION {"citationItems": [1, {"id": 2}]}', "(Moreno, 2021)"
        ),
        field_run('ADDIN ZOTERO_ITEM CSL_CITATION {"citationItems": 3}', "(Moreno, 2021)"),
        mendeley_control("MENDELEY_CITATION_v3_a", text_run("(Moreno, 2021)")),
        mendeley_control("MENDELEY_CITATION_v3_/w==", text_run("(Moreno, 2021)")),
        mendeley_control("otro", text_run("(Moreno, 2021)")),
    ],
)
def test_damaged_embedded_data_falls_back_to_the_text(citation: str) -> None:
    extraction = read(
        paragraph("Se confirmó ", citation, ".")
        + bibliography("Moreno, A. (2021). Un estudio. Revista, 4, 10–20.")
    )

    [found] = extraction.citations
    assert linked(found) == ["moreno2021"]
    assert found.links[0].confidence < EXACT


def test_embedded_and_written_works_match_by_doi() -> None:
    entry = "Moreno, A. (2021). Otro título. Revista, 4, 10–20. https://doi.org/10.0000/prueba"

    extraction = read(
        paragraph("Se confirmó ", zotero("(Moreno, 2021)", {**MORENO, "DOI": "10.1000/abc"}), ".")
        + bibliography(entry.replace("10.0000/prueba", "10.1000/abc"))
    )

    assert len(extraction.references) == 1


def test_embedded_works_without_usable_data() -> None:
    work = {"id": 9, "author": "?", "issued": {"date-parts": []}, "title": ["x"], "DOI": None}
    undated = {"id": 10, "author": [{"given": "Ana"}], "issued": "2020"}

    extraction = read(paragraph("Uno ", zotero("(Anónimo)", work, undated), "."))

    assert [reference.key for reference in extraction.references] == ["ref", "ref-2"]


def test_a_citation_without_uris_uses_its_identifier() -> None:
    data = 'ADDIN CSL_CITATION {"citationItems": [{"itemData": {"id": "A1", "title": "T"}}]}'

    extraction = read(paragraph("Uno ", field_run(data, "(T)"), "."))

    assert len(extraction.references) == 1


def test_a_document_without_embedded_citations() -> None:
    extraction = read(
        paragraph("Se confirmó (Moreno, 2021).")
        + bibliography("Moreno, A. (2021). Un estudio. Revista, 4, 10–20.")
    )

    assert linked(extraction.citations[0]) == ["moreno2021"]
    assert extraction.warnings == frozenset()


def test_superscripts_and_automatic_lists() -> None:
    raised = '<w:style w:styleId="Cita"><w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style>'
    numbered = '<w:numPr><w:numId w:val="1"/></w:numPr>'
    extraction = read(
        paragraph("Se sabe", superscript("1,"), superscript("2"), ".")
        + paragraph("Otra vez", text_run("3", '<w:rStyle w:val="Cita"/>'), ".")
        + paragraph("Bibliografía")
        + "".join(
            paragraph(
                f"Autor{number} A. Un título largo. Revista. 2020;1:1-2.", properties=numbered
            )
            for number in range(1, 4)
        ),
        {"word/styles.xml": make_styles(raised)},
    )

    assert [linked(citation) for citation in extraction.citations] == [["1", "2"], ["3"]]


def test_headings_tables_notes_and_pages() -> None:
    styles = make_styles(
        '<w:style w:styleId="T1"><w:name w:val="heading 1"/></w:style><w:style w:styleId="N"/>'
    )
    call = '<w:r><w:footnoteReference w:id="2"/></w:r>'
    page_break = "<w:r><w:lastRenderedPageBreak/></w:r>"
    extraction = read(
        paragraph("Introducción", properties='<w:pStyle w:val="T1"/>')
        + paragraph("Sección", properties='<w:outlineLvl w:val="1"/>')
        + paragraph("El efecto es leve", call, "<w:r><w:tab/><w:t>y</w:t><w:noBreakHyphen/></w:r>")
        + f"<w:tbl><w:tr><w:tc>{paragraph('Celda (Moreno, 2021)')}</w:tc></w:tr></w:tbl>"
        + paragraph(page_break, "Segunda página.", page_break, "Tercera.")
        + paragraph("Sigue la tercera.")
        + bibliography("Moreno, A. (2021). Un estudio de prueba. Revista, 4, 10–20."),
        {
            "word/styles.xml": styles,
            "word/footnotes.xml": make_footnotes(
                {
                    0: paragraph("Separador"),
                    2: paragraph("Moreno (2021) y ", zotero("(Moreno, 2021)", MORENO), "."),
                }
            ),
        },
    )

    kinds = [item.kind for item in extraction.paragraphs[:4]]
    assert kinds == [
        ParagraphKind.HEADING,
        ParagraphKind.HEADING,
        ParagraphKind.BODY,
        ParagraphKind.TABLE,
    ]
    assert [item.page for item in extraction.paragraphs[2:6]] == [1, 1, 2, 3]
    in_table, in_note, embedded = extraction.citations
    assert in_note.style is embedded.style is CitationStyle.FOOTNOTE
    assert in_note.sentence == "El efecto es leve y-"
    assert linked(in_table) == linked(in_note) == ["moreno2021"]
    assert "Separador" not in [item.text for item in extraction.paragraphs]


def test_simple_fields_and_text_that_word_hides() -> None:
    simple = f'<w:fldSimple w:instr="PAGE">{text_run("7")}</w:fldSimple>'
    deleted = f"<w:del>{text_run('borrado')}</w:del>"
    hidden = (
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText>REF</w:instrText></w:r>'
        + text_run("oculto")
        + '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        + text_run("visible")
        + '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
    )
    stray = '<w:r><w:fldChar w:fldCharType="end"/><w:fldChar w:fldCharType="separate"/></w:r>'
    empty_control = "<w:sdt><w:sdtPr/></w:sdt>"

    extraction = read(
        paragraph("Página ", simple, ", ", deleted, hidden, stray, empty_control, ".")
        + f'<w:fldSimple w:instr="X">{paragraph("Dentro")}</w:fldSimple>'
    )

    assert [item.text for item in extraction.paragraphs] == ["Página 7, visible.", "Dentro"]


def test_macros_and_external_relationships_are_not_followed() -> None:
    settings = RELATIONSHIPS.format(kind="attachedTemplate", target="http://192.0.2.1/plantilla")
    extraction = read(
        paragraph("Texto."),
        {"word/_rels/settings.xml.rels": settings, "word/vbaProject.bin": b"\xd0\xcf macro"},
    )

    assert {
        ExtractionWarning.EXTERNAL_CONTENT_IGNORED,
        ExtractionWarning.MACROS_IGNORED,
    } <= extraction.warnings


def test_a_hyperlink_is_not_external_content() -> None:
    links = RELATIONSHIPS.format(kind="hyperlink", target="https://example.org")

    extraction = read(paragraph("Texto."), {"word/_rels/document.xml.rels": links})

    assert ExtractionWarning.EXTERNAL_CONTENT_IGNORED not in extraction.warnings


ENTITIES = (
    '<!DOCTYPE d [<!ENTITY x SYSTEM "file:///etc/hosts">]><d>&x;</d>',
    '<!DOCTYPE d [<!ENTITY a "ja"><!ENTITY b "&a;&a;">]><d>&b;</d>',
    '<!DOCTYPE d SYSTEM "http://192.0.2.1/d.dtd"><d/>',
    "<d>sin cerrar",
)


@pytest.mark.parametrize("document", ENTITIES)
def test_xml_with_entities_or_damaged_is_rejected(document: str) -> None:
    content = make_zip({"word/document.xml": document})

    with pytest.raises(ExtractionError) as error:
        extract(DocxExtractor(), content, FileExtension.DOCX)

    assert error.value.failure is ExtractionFailure.UNREADABLE


@pytest.mark.parametrize(
    ("content", "failure"),
    [
        (b"PK\x03\x04", ExtractionFailure.UNREADABLE),
        (make_docx(paragraph("")), ExtractionFailure.NO_TEXT),
        (make_docx("<w:p>" * 5_000 + "</w:p>" * 5_000), ExtractionFailure.TOO_COMPLEX),
    ],
)
def test_documents_that_cannot_be_read(content: bytes, failure: ExtractionFailure) -> None:
    with pytest.raises(ExtractionError) as error:
        extract(DocxExtractor(), content, FileExtension.DOCX)

    assert error.value.failure is failure
    assert error.value.is_permanent


def test_a_huge_part_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("rigor.adapters.documents.docx.MAX_PART_BYTES", 100)

    with pytest.raises(ExtractionError) as error:
        read(paragraph("Texto largo. " * 20))

    assert error.value.failure is ExtractionFailure.TOO_COMPLEX
