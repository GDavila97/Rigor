# ADR-0006: Página pública con Next.js en Vercel

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

La página pública presenta el proyecto con una demostración grabada. No recibe documentos ni tiene cuentas.

## Decisión

Usar Next.js con exportación estática, desplegado a mano en Vercel.

## Alternativas consideradas

- **Astro.** También sirve para sitios estáticos, pero Next.js usa React, igual que la app, y puede compartir los componentes de `packages/ui` sin adaptadores.

## Consecuencias

- La página es estática y no tiene costo.
- La demostración se reproduce desde trazas guardadas, sin GPU.
- No se pueden usar las funciones de Next.js que requieren servidor.
- Cada publicación es un paso manual.
