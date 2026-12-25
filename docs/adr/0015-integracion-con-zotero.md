# ADR-0015: Zotero: API local primero y Web API como respaldo

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

Zotero es el gestor de referencias principal. Su API local entrega datos, PDF y texto sin autenticación, pero solo en el mismo equipo. Su Web API funciona entre equipos distintos y requiere una clave.

## Decisión

Intentar primero la API local y, si no responde, ofrecer la Web API con una clave de solo lectura que se guarda cifrada.

## Alternativas consideradas

- **OAuth 1.0a.** Es lo que Zotero recomienda para apps de terceros, pero en una app local la clave pegada por el usuario es más simple e igual de segura.
- **Leer la base SQLite de Zotero.** Es frágil y no está soportado.

## Consecuencias

- Funciona con Zotero en el mismo equipo o en otro.
- Hay dos caminos que mantener y probar.
- Rigor debe respetar los límites de Zotero: unas 4 peticiones simultáneas y pausas ante `Backoff` o `429`.
- La API local no tiene autenticación, así que Rigor nunca la expone ni la reenvía.
- Por la Web API, los PDF solo están disponibles si el usuario los sincroniza con Zotero.
