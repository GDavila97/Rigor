from collections.abc import Sequence
from dataclasses import fields

from extraction_bank.evaluation import Result, Score
from extraction_bank.variants import BankDocument

LABELS = {
    "citations": "citas",
    "references": "referencias",
    "links": "enlaces",
    "quotations": "textuales",
}


def format_report(results: Sequence[tuple[BankDocument, Result]]) -> str:
    """Una tabla en Markdown con «precisión / exhaustividad» de cada documento y formato."""
    header = ["documento", "formato", *LABELS.values()]
    rows = [[item.name, item.kind.value, *_cells(result)] for item, result in results]
    totals: dict[str, Result] = {}
    for item, result in results:
        kind = item.kind.value
        totals[kind] = totals[kind] + result if kind in totals else result
    rows += [["total", kind, *_cells(result)] for kind, result in totals.items()]
    lines = [header, ["---"] * len(header), *rows]
    return "".join(f"| {' | '.join(line)} |\n" for line in lines)


def _cells(result: Result) -> list[str]:
    return [_cell(getattr(result, field.name)) for field in fields(result)]


def _cell(score: Score) -> str:
    return (
        f"{score.precision:.2f} / {score.recall:.2f}"
        f" ({score.correct} de {score.expected}, {score.found} halladas)"
    )
