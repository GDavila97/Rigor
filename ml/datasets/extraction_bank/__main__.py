"""Genera el banco y mide la extracción. Las instrucciones están en README.md."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from extraction_bank.report import format_report
from extraction_bank.variants import Variant, build_variants, measure, write_bank
from rigor.adapters.documents.grobid import GrobidClient

OUTPUT = Path(__file__).parents[1] / "data" / "extraction-bank"
GROBID_TIMEOUT_SECONDS = 180


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="extraction_bank", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("generate", help="escribe los documentos y sus respuestas")
    generate.add_argument("--output", type=Path, default=OUTPUT)
    evaluate = commands.add_parser("evaluate", help="extrae los documentos y compara")
    evaluate.add_argument("--grobid-url", help="sin esta opción, los PDF no se evalúan")
    options = parser.parse_args(arguments)
    if options.command == "generate":
        write_bank(options.output)
        sys.stdout.write(f"Banco generado en {options.output}\n")
        return
    service = (
        GrobidClient(options.grobid_url, timeout_seconds=GROBID_TIMEOUT_SECONDS)
        if options.grobid_url
        else None
    )
    variants = [item for item in build_variants() if service or item.kind is not Variant.PDF]
    sys.stdout.write(format_report([(item, measure(item, service)) for item in variants]))


if __name__ == "__main__":
    main()
