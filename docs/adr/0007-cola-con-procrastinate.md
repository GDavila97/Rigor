# ADR-0007: Cola de trabajos con Procrastinate

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

El análisis se procesa en segundo plano, con reintentos, reanudación y colas separadas para CPU y GPU. PostgreSQL ya forma parte del sistema.

## Decisión

Usar Procrastinate sobre PostgreSQL.

## Alternativas consideradas

- **Celery con Redis** o **Dramatiq con Redis.** Añaden un servicio más.

## Consecuencias

- No hace falta un servicio extra.
- Los reintentos y la reanudación se apoyan en la misma base que los datos.
- Procrastinate ofrece colas por nombre, candados y modo asíncrono.
- La cola depende de PostgreSQL 15 o posterior.

## Notas

**2026-12-25, implementación.**

- Las tablas de Procrastinate van en su propio esquema, con una copia fija de su SQL en las migraciones.
- El trabajo se encola en la misma transacción que crea su `analysis_job`: existen los dos o ninguno.
- El estado y el punto de control viven en `analysis_job`. Las filas de la cola se borran al terminar cada trabajo.
- Un candado limita la cola `gpu` a un trabajo a la vez, aunque haya más de un worker.
