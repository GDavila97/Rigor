# ADR-0003: Monorepo

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

Rigor tiene una app web, una página pública, un backend y código de ML. Un cambio puede afectar a varios de ellos a la vez.

## Decisión

Mantener todo en un solo repositorio, con workspaces de pnpm para la parte web y proyectos de uv para Python.

## Alternativas consideradas

- **Un repositorio por componente.** Obligaría a coordinar versiones y a mantener varios CI.

## Consecuencias

- Hay un solo CI, y la app y la página pública comparten tokens de diseño.
- Un cambio que cruza componentes cabe en un solo commit.
- El CI ejecuta las comprobaciones de todos los componentes en cada push.
