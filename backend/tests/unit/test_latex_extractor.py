import subprocess
from io import BytesIO
from pathlib import Path

import pytest

from rigor.adapters.documents import latex_source
from rigor.adapters.documents.latex import LatexExtractor
from rigor.domain.bibliography import ReferenceType
from rigor.domain.citations import CitationStyle
from rigor.domain.extraction.assembly import assemble
from rigor.domain.extraction.model import Extraction, ParagraphKind
from rigor.domain.projects import ExtractionWarning
from rigor.ports.extractor import ExtractionError, ExtractionFailure, SourceDocument
from rigor.ports.file_storage import FileExtension
from support.documents import extract, linked, make_zip

BIB = """
@string{rev = "Revista de Pruebas"}
@comment{nada}
@article{moreno2021,
  author = {Moreno, Ana and Luis Ruiz and {Instituto Ficticio} and others},
  title = {Un {E}studio de la acentuaci{\\'o}n},
  journal = rev # " II", volume = 4, pages = {10--20}, year = 2021,
  doi = {10.1000/ABC\\_1}, url = "https://example.org/a~b",
}
@book{soto2015, editor = "L. van der Soto", title = {Un libro}, publisher = {Editorial},
  date = {2015-02-01}}
@misc{sinusar, title = {Nadie la cita}}
@article{moreno2021, title = {Repetida}}
"""


def wrap(body: str, preamble: str = "") -> str:
    return f"\\documentclass{{article}}{preamble}\\begin{{document}}{body}\\end{{document}}"


def read_tex(source: str, *bibliographies: str) -> Extraction:
    document = SourceDocument(
        BytesIO(source.encode()), FileExtension.TEX, [item.encode() for item in bibliographies]
    )
    return assemble(LatexExtractor().read(document))


def read_zip(files: dict[str, str | bytes]) -> Extraction:
    return extract(LatexExtractor(), make_zip(files), FileExtension.ZIP)


def texts(extraction: Extraction) -> list[str]:
    return [item.text for item in extraction.paragraphs]


@pytest.mark.parametrize(
    ("command", "keys", "page"),
    [
        ("\\cite{moreno2021}", ["moreno2021"], None),
        ("\\cite{moreno2021, soto2015}", ["moreno2021", "soto2015"], None),
        ("\\citep[p.~14]{moreno2021}", ["moreno2021"], "14"),
        ("\\citep[véase][pp. 3--5]{moreno2021}", ["moreno2021"], "3-5"),
        ("\\citet*{moreno2021}", ["moreno2021"], None),
        ("\\Citealt{moreno2021}", ["moreno2021"], None),
        ("\\parencite[14]{moreno2021}", ["moreno2021"], "14"),
        ("\\textcite{moreno2021}", ["moreno2021"], None),
        ("\\autocite[véase][]{moreno2021}", ["moreno2021"], None),
        ("\\footcite{moreno2021}", ["moreno2021"], None),
        ("\\parencites[3]{moreno2021}[7]{soto2015}", ["moreno2021", "soto2015"], "3; 7"),
        ("\\cite\n  {moreno2021}", ["moreno2021"], None),
    ],
)
def test_citation_commands(command: str, keys: list[str], page: str | None) -> None:
    extraction = read_tex(wrap(f"Se sabe {command}."), BIB)

    [citation] = extraction.citations
    assert linked(citation) == keys
    assert (citation.cited_page, citation.style) == (page, CitationStyle.LATEX)
    assert citation.marker.split() == command.split()


def test_commands_without_keys_do_not_cite() -> None:
    assert read_tex(wrap("Nada \\cite{} ni \\cite{,} ni \\cite.")).citations == ()


def test_the_author_and_the_year_apart_are_one_citation() -> None:
    together = read_tex(wrap("\\citeauthor{soto2015} (\\citeyear{soto2015}) lo dice."), BIB)
    alone = read_tex(wrap("\\citeauthor{soto2015} lo dice."), BIB)

    assert [item.marker for item in together.citations] == ["\\citeyear{soto2015}"]
    assert [item.marker for item in alone.citations] == ["\\citeauthor{soto2015}"]


def test_fields_of_a_bib_file() -> None:
    extraction = read_tex(wrap("Se sabe \\cite{moreno2021,soto2015}."), BIB)

    article, book = extraction.references
    assert article.authors == ("Moreno, Ana", "Ruiz, Luis", "Instituto Ficticio")
    assert article.title == "Un Estudio de la acentuación"
    assert (article.venue, article.volume, article.pages) == ("Revista de Pruebas II", "4", "10-20")
    assert (article.doi, article.url) == ("10.1000/abc_1", "https://example.org/a~b")
    assert (book.authors, book.year, book.type) == (("van der Soto, L.",), 2015, ReferenceType.BOOK)


def test_only_what_the_document_lists_is_a_reference() -> None:
    cited = read_tex(wrap("Uno \\cite{soto2015}."), BIB)
    listed = read_tex(wrap("Uno \\cite{soto2015}. \\nocite{sinusar}"), BIB)
    everything = read_tex(wrap("Uno \\cite{soto2015}. \\nocite{*}"), BIB)

    assert [len(item.references) for item in (cited, listed, everything)] == [1, 2, 3]


def test_keys_missing_from_the_bibliography_are_marked() -> None:
    [citation] = read_tex(wrap("Uno \\cite{soto2015,falta}."), BIB).citations

    assert linked(citation) == ["soto2015"]
    assert citation.missing_keys == ("falta",)


@pytest.mark.parametrize(
    "entry",
    [
        "@article{sin cerrar",
        "@article{}",
        "@article{x, title = }",
        "@article{x, title = , year}",
        "@article{x, title}",
    ],
)
def test_damaged_bib_entries_do_not_stop_the_rest(entry: str) -> None:
    extraction = read_tex(wrap("Uno \\cite{soto2015}."), BIB + entry)

    assert [reference.key for reference in extraction.references] == ["soto2015"]


def test_an_unclosed_entry_is_not_a_reference() -> None:
    endless = "@article{" + "a" * 5_000 + "}"

    extraction = read_tex(wrap("Uno \\cite{soto2015}. \\nocite{*}"), BIB + endless)

    assert max(len(reference.key) for reference in extraction.references) < 50


def test_the_list_written_in_the_document() -> None:
    extraction = read_tex(
        wrap(
            "Se sabe \\cite{a}. \\begin{thebibliography}{9}"
            "\\bibitem{a} Moreno, A. (2021). Un estudio. \\emph{Revista}, 4, 10--20."
            "\\bibitem[Soto(2015)]{b} Soto, L. (2015). Otro estudio. Revista, 5, 1--2."
            "\\bibitem sin clave \\bibitem{c}"
            "\\end{thebibliography}"
        )
    )

    assert [reference.key for reference in extraction.references] == ["a", "b"]
    assert extraction.references[0].authors == ("Moreno, A.",)
    assert linked(extraction.citations[0]) == ["a"]


def test_the_compiled_bibliography_is_the_last_resort() -> None:
    bibtex = "\\begin{thebibliography}{1}\\bibitem{a} Moreno, A. (2021). Uno.\\end{thebibliography}"
    biblatex = (
        "\\entry{a}{article}{}\\name{author}{2}{}{{{hash=1}{family={Moreno},given={Ana}}}"
        "{{hash=2}{family={Ruiz}}}}\\field{title}{Un estudio}\\field{year}{2021}"
        "\\verb{doi}\n\\verb 10.1000/abc\n\\endverb\\endentry"
        "\\entry{b}{book}{}\\field{title}\\field{year}{2020}\\endentry"
        "\\entry{c}{book}{}\\name{editor}{1}{}{{{given={Ana},family={Soto}}}}\\endentry"
    )
    main = wrap("Se sabe \\cite{a}.")

    from_bibtex = read_zip({"main.tex": main, "main.bbl": bibtex, "otro.bbl": ""})
    from_biblatex = read_zip({"tesis.tex": main, "salida.bbl": biblatex})
    unknown = read_zip({"tesis.tex": main, "a.bbl": bibtex, "b.bbl": bibtex})

    assert from_bibtex.references[0].title == "Uno"
    assert from_biblatex.references[0].authors == ("Moreno, Ana", "Ruiz")
    assert from_biblatex.references[0].doi == "10.1000/abc"
    assert [item.authors for item in from_biblatex.references[1:]] == [(), ("Soto",)]
    assert unknown.references == ()
    assert unknown.warnings == {ExtractionWarning.BIBLIOGRAPHY_NOT_FOUND}


@pytest.mark.parametrize(
    ("compiled", "keys"),
    [
        ("", []),
        ("\\begin{thebibliography}{}\\end{thebibliography}", []),
        ("\\entry{a}{book}{}\\field{title}{Uno}\\entry{b}{book}{}\\endentry", ["a", "b"]),
    ],
)
def test_an_empty_or_unfinished_compiled_bibliography(compiled: str, keys: list[str]) -> None:
    extraction = read_zip({"main.tex": wrap("Se sabe \\cite{a}."), "main.bbl": compiled})

    assert [reference.key for reference in extraction.references] == keys


def test_a_project_with_several_files() -> None:
    extraction = read_zip(
        {
            "__MACOSX/main.tex": "basura",
            "figura.png": b"\x89PNG",
            "tesis/main.tex": wrap(
                "\\input{cap/uno}\\include{cap/dos.tex}\\input cap/tres\n\\bibliography{datos/refs}"
            ),
            "tesis/cap/uno.tex": "Uno \\cite{soto2015}.",
            "tesis/cap/dos.tex": "Dos \\cite{moreno2021}. \\endinput Esto no.",
            "tesis/cap/tres.tex": "Tres.",
            "tesis/datos/refs.bib": BIB,
            "tesis/borrador.tex": wrap("Otra versión."),
        }
    )

    assert texts(extraction) == ["Uno \\cite{soto2015}.", "Dos \\cite{moreno2021}.", "Tres."]
    assert len(extraction.references) == 2
    assert extraction.warnings == frozenset()


@pytest.mark.parametrize(
    "path",
    [
        "../secreto",
        "cap/../../secreto",
        "/etc/passwd",
        "~/secreto",
        "C:/secreto",
        "|id",
        '"|id"',
        "\\jobname",
    ],
)
def test_includes_outside_the_project_are_rejected(path: str) -> None:
    extraction = read_zip(
        {"main.tex": wrap(f"Antes.\n\n\\input{{{path}}} Después."), "secreto.tex": "SECRETO"}
    )

    assert ExtractionWarning.INCLUDE_OUTSIDE_PROJECT in extraction.warnings
    assert "SECRETO" not in " ".join(texts(extraction))
    assert "Después." in texts(extraction)


def test_a_parent_folder_inside_the_project_is_allowed() -> None:
    extraction = read_zip(
        {"tesis/main.tex": wrap("\\input{../comun/uno}"), "comun/uno.tex": "Capítulo común."}
    )

    assert texts(extraction) == ["Capítulo común."]


def test_an_include_that_does_not_exist_is_noted() -> None:
    extraction = read_tex(wrap("Uno. \\input{falta} \\bibliography{tampoco}"))

    assert ExtractionWarning.INCLUDE_NOT_FOUND in extraction.warnings


def test_include_loops_stop() -> None:
    loop = read_zip(
        {"main.tex": wrap("\\input{a}"), "a.tex": "A. \\input{b}", "b.tex": "B. \\input{a}"}
    )
    itself = read_tex(wrap("Uno. \\input{main}"))

    assert texts(loop) == ["A. B."]
    assert loop.warnings >= {ExtractionWarning.INCLUDE_LOOP}
    assert itself.warnings >= {ExtractionWarning.INCLUDE_LOOP}


def test_the_depth_of_includes_is_limited() -> None:
    files: dict[str, str | bytes] = {
        f"n{level}.tex": f"Nivel {level}. \\input{{n{level + 1}}}" for level in range(20)
    }

    extraction = read_zip({"main.tex": wrap("\\input{n0}"), "n20.tex": "Fondo.", **files})

    [text] = texts(extraction)
    assert text.endswith(f"Nivel {latex_source.MAX_DEPTH - 2}.")
    assert ExtractionWarning.INCLUDE_LOOP in extraction.warnings


def test_a_project_that_multiplies_itself_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    files: dict[str, str | bytes] = {
        f"n{level}.tex": f"\\input{{n{level + 1}}}" * 10 for level in range(6)
    }
    project = {"main.tex": wrap("\\input{n0}"), "n6.tex": "Fin. ", **files}

    with pytest.raises(ExtractionError) as by_count:
        read_zip(project)
    monkeypatch.setattr(latex_source, "MAX_SOURCE_LENGTH", 100)
    with pytest.raises(ExtractionError) as by_length:
        read_zip(project)

    assert by_count.value.failure is by_length.value.failure is ExtractionFailure.TOO_COMPLEX


def test_the_total_size_of_the_sources_is_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("rigor.adapters.documents.latex.MAX_SOURCE_LENGTH", 100)

    with pytest.raises(ExtractionError) as error:
        read_zip({"main.tex": wrap("a" * 80), "b.tex": "b" * 80})

    assert error.value.failure is ExtractionFailure.TOO_COMPLEX


def test_nothing_is_executed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def refuse(*_arguments: object, **_options: object) -> None:
        raise AssertionError

    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr("os.system", refuse)
    target = tmp_path / "creado"

    extraction = read_tex(
        wrap(
            f'Antes. \\immediate\\write18{{touch {target}}} \\input|"touch {target}" '
            f"\\directlua{{os.execute('touch {target}')}} \\newwrite\\f"
            f"\\openout\\f={target}\\immediate\\write\\f{{x}} Después \\cite{{a}}."
        )
    )

    assert not target.exists()
    assert len(extraction.citations) == 1
    assert "touch" not in " ".join(texts(extraction))


def test_custom_commands_are_not_expanded() -> None:
    extraction = read_tex(
        wrap(
            "Uno \\micita{a}. \\repite",
            "\\newcommand{\\micita}[1]{\\cite{#1}}\\def\\repite#1{\\repite\\repite}",
        )
    )

    assert extraction.citations == ()
    assert ExtractionWarning.CUSTOM_COMMANDS_IGNORED in extraction.warnings


def test_comments_and_literal_text_do_not_cite() -> None:
    extraction = read_tex(
        wrap(
            "Al 50\\% de todos.% \\cite{a}\nSigue. % \\cite{b}\n\n"
            "\\begin{verbatim}\\cite{c}\\end{verbatim}\\verb|\\cite{d}| Fin."
        )
    )

    assert extraction.citations == ()
    assert texts(extraction) == ["Al 50% de todos.Sigue.", "Fin."]


def test_plain_text() -> None:
    extraction = read_tex(
        wrap(
            "\\section{Introducci\\'on}\n"
            "La \\textbf{se\\~{n}al} de \\'{\\i}ndice \\c{c}, \\\"u y \\'\\i; ``cita'' --- 3~km, "
            "\\guillemotleft s\\'i\\guillemotright{} \\ldots{} fin \\'{} \\' 1 "
            "\\'{demasiado largo para un acento}"
            "\\footnote{Una nota.}\n\n"
            "\\begin{itemize}\\item Uno \\& dos \\item $x^{2}\\,$ y \\(y\\) \\end{itemize}"
            "\\begin{equation}E=mc^2\\end{equation}$$z$$\\[w\\] "
            "\\enquote{uno \\emph{dos}} \\textquote[\\cite{a}]{tres cuatro} \\enquote "
            "\\href{https://example.org}{enlace} & celda \\\\[2pt] fila \\label{x}"
        )
    )

    assert texts(extraction)[0] == "Introducción"
    assert extraction.paragraphs[0].kind is ParagraphKind.HEADING
    assert "La señal de índice ç, ü y í; “cita” — 3 km, «sí»" in texts(extraction)[1]
    assert texts(extraction)[2:4] == ["Uno & dos", "x^2 y y"]
    assert "“uno dos” “tres cuatro” \\cite{a}" in " ".join(texts(extraction))
    assert "enlace celda fila" in " ".join(texts(extraction))
    assert "E=mc" not in " ".join(texts(extraction))
    assert extraction.paragraphs[-1].kind is ParagraphKind.FOOTNOTE


def test_tables_and_captions() -> None:
    extraction = read_tex(
        wrap(
            "\\begin{table}\\caption[corta]{Una tabla \\cite{a}.}"
            "\\begin{tabular}{l|r}Uno & Dos \\cite{b} \\\\ Tres \\tabularnewline Cuatro"
            "\\end{tabular}"
            "\\end{table}\\begin{minipage}{3cm}Caja\\end{minipage}"
        )
    )

    kinds = [item.kind for item in extraction.paragraphs]
    assert texts(extraction)[1:5] == ["Uno", "Dos \\cite{b}", "Tres", "Cuatro"]
    assert kinds == [ParagraphKind.BODY, *[ParagraphKind.TABLE] * 4, ParagraphKind.BODY]
    assert len(extraction.citations) == 2


def test_a_note_cites_for_the_sentence_that_calls_it() -> None:
    extraction = read_tex(wrap("El efecto es leve.\\footnote{\\cite{a}} Nadie lo discute."))

    assert extraction.citations[0].sentence == "El efecto es leve."


@pytest.mark.parametrize(
    "source",
    [
        "\\section", "\\footnote", "\\begin", "\\end", "\\caption", "$", "$\n\n$", "\\(",
        "\\def\\x", "\\begin{equation} x",
        "\\newcommand", "\\newcommand\\x[1]", "{", "}", "\\", "\\cite[", "[",
        "\\cite[a{b]c}]", "\\begin{verbatim}", "\\textquote[x", "$a\\$b$", "\\footnote{}",
    ],
)  # fmt: skip
def test_incomplete_sources_do_not_fail(source: str) -> None:
    assert texts(read_tex(wrap(f"Texto inicial. {source}")))[0].startswith("Texto inicial.")


def test_a_fragment_without_a_preamble_is_read_whole() -> None:
    extraction = read_tex("Solo un capítulo \\cite{a}.")

    assert len(extraction.citations) == 1


def test_old_encodings() -> None:
    content = wrap("Una canción.").encode("latin-1")

    extraction = extract(LatexExtractor(), content, FileExtension.TEX)

    assert texts(extraction) == ["Una canción."]


@pytest.mark.parametrize(
    ("content", "extension", "failure"),
    [
        (b"PK\x03\x04", FileExtension.ZIP, ExtractionFailure.UNREADABLE),
        (make_zip({"notas.txt": "x"}), FileExtension.ZIP, ExtractionFailure.UNREADABLE),
        (make_zip({"a.tex": "Sin documento"}), FileExtension.ZIP, ExtractionFailure.UNREADABLE),
        (wrap(" ").encode(), FileExtension.TEX, ExtractionFailure.NO_TEXT),
        (
            wrap("\\footnote{" * 5_000 + "x" + "}" * 5_000).encode(),
            FileExtension.TEX,
            ExtractionFailure.TOO_COMPLEX,
        ),
    ],
)
def test_projects_that_cannot_be_read(
    content: bytes, extension: FileExtension, failure: ExtractionFailure
) -> None:
    with pytest.raises(ExtractionError) as error:
        extract(LatexExtractor(), content, extension)

    assert error.value.failure is failure
