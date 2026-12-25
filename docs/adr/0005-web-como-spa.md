# ADR-0005: App web como SPA con React y Vite

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

La app se sirve en local, y su contenido es privado de cada instalación.

## Decisión

Construir la app como SPA con React y Vite, y servirla como archivos estáticos.

## Alternativas consideradas

- **Next.js.** Aporta renderizado en el servidor, que una app local no necesita.

## Consecuencias

- Hay menos superficie de ataque y el despliegue en Docker es más simple.
- Todo el acceso a datos pasa por la API.
- La app y la página pública usan herramientas distintas y comparten `packages/ui`.
