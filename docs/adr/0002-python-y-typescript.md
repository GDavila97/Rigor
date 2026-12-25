# ADR-0002: Python en backend y ML, TypeScript en el frontend

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

El núcleo de Rigor es entrenar, evaluar e interpretar modelos, y ese ecosistema está en Python. La interfaz es web.

## Decisión

Usar Python para el backend y el ML, y TypeScript para el frontend. Rust, a través de PyO3, solo entra si una medición demuestra un cuello de botella, y con su propio ADR.

## Alternativas consideradas

- **Rust en el backend.** Alejaría el backend del ecosistema de entrenamiento e interpretabilidad.

## Consecuencias

- La API, los workers y el ML comparten lenguaje.
- La arquitectura hexagonal permite reescribir un módulo en Rust sin tocar el núcleo.
- El repositorio mantiene dos cadenas de herramientas: uv y pnpm.
