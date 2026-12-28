"""Escribe citas y entradas de bibliografía como texto, al estilo APA, IEEE y Vancouver."""

from collections.abc import Sequence
from itertools import groupby

from extraction_bank.description import Cite, Description, Style, Work

MAX_LISTED_AUTHORS = 6


def format_marker(cite: Cite, description: Description) -> tuple[str, str]:
    """Lo que va antes de la cita dentro de la frase, y la cita."""
    works = [description.work(key) for key in cite.keys]
    if description.style is not Style.AUTHOR_YEAR:
        numbers = _format_numbers(sorted(description.number(key) for key in cite.keys))
        if description.style is Style.SUPERSCRIPT:
            return "", numbers
        page = f", p. {cite.page}" if cite.page else ""
        name = f"{_names(works[0], description)} " if cite.is_narrative else ""
        return name, f"[{numbers}{page}]"
    page = f", p. {cite.page}" if cite.page else ""
    if cite.is_narrative:
        return f"{_names(works[0], description)} ", f"({works[0].year}{works[0].suffix}{page})"
    entries = "; ".join(f"{_names(work, description)}, {work.year}{work.suffix}" for work in works)
    return "", f"({entries}{page})"


def format_entry(work: Work, description: Description) -> str:
    details = work.text("volume") + (f"({work.text('issue')})" if work.text("issue") else "")
    doi = f"https://doi.org/{work.text('DOI')}"
    venue = work.text("container-title")
    names = work.authors[:MAX_LISTED_AUTHORS]
    more = len(work.authors) > MAX_LISTED_AUTHORS
    match description.style:
        case Style.AUTHOR_YEAR:
            listed = [
                f"{family}, {_initials(given)}" if given else family for family, given in names
            ]
            authors = _join(listed, ", y " if description.language == "es" else ", & ")
            authors += " et al." if more else ""
            return (
                f"{authors} ({work.year}{work.suffix}). {_sentence(work.text('title'))}"
                f" {venue}, {details}, {work.text('page') or '1'}. {doi}"
            )
        case Style.NUMERIC:
            listed = [f"{_initials(given)} {family}".strip() for family, given in names]
            authors = ", ".join(listed) + " et al." if more else _join(listed, " and ")
            issue = f", no. {work.text('issue')}" if work.text("issue") else ""
            title = work.text("title").rstrip(".")
            return (
                f"[{description.number(work.key)}] {authors}, “{title},” {venue},"
                f" vol. {work.text('volume')}{issue}, {work.year}, doi: {work.text('DOI')}."
            )
        case Style.SUPERSCRIPT:
            listed = [
                f"{family} {_initials(given).replace('.', '').replace(' ', '')}".strip()
                for family, given in names
            ]
            authors = ", ".join(listed) + (", et al" if more else "")
            pages = work.text("page") or "1"
            return (
                f"{description.number(work.key)}. {authors}. {_sentence(work.text('title'))}"
                f" {venue}. {work.year};{details}:{pages}. doi: {work.text('DOI')}"
            )


def _names(work: Work, description: Description) -> str:
    families = [family for family, _given in work.authors]
    if len(families) > 2:
        return f"{families[0]} et al."
    return f" {'y' if description.language == 'es' else '&'} ".join(families)


def _format_numbers(numbers: Sequence[int]) -> str:
    """1, 3, 4, 5 se escribe «1, 3–5»."""
    runs = [
        [number for _index, number in run]
        for _key, run in groupby(enumerate(numbers), key=lambda item: item[1] - item[0])
    ]
    return ", ".join(
        f"{run[0]}–{run[-1]}" if len(run) > 2 else ", ".join(map(str, run)) for run in runs
    )


def _initials(given: str) -> str:
    return " ".join(f"{name[0]}." for name in given.replace("-", " ").split())


def _join(names: Sequence[str], last: str) -> str:
    return last.join([", ".join(names[:-1]), names[-1]]) if len(names) > 1 else names[0]


def _sentence(title: str) -> str:
    return title if title.endswith(("?", "!", ".")) else f"{title}."
