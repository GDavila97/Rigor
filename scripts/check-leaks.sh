#!/usr/bin/env bash
# Busca secretos, rutas personales e IP privadas en los cambios preparados y en el historial.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

if ! command -v gitleaks >/dev/null; then
  echo "Falta gitleaks. Instrucciones: docs/leak-checks.md" >&2
  exit 1
fi

options=(--config .gitleaks.toml --no-banner --redact --verbose)
status=0

echo "Cambios preparados:"
gitleaks git --staged "${options[@]}" . || status=1

echo "Historial:"
gitleaks git "${options[@]}" . || status=1

if ((status)); then
  echo "Hay posibles fugas. No se debe hacer el commit ni el push." >&2
else
  echo "Sin fugas."
fi
exit "$status"
