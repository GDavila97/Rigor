# ADR-0012: Despliegue local con Docker Compose y túnel bajo demanda

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

El documento no debe salir del equipo, y el proyecto debe operar sin costo.

## Decisión

Desplegar la app con Docker Compose en la máquina con GPU. Cloudflare Tunnel se enciende solo cuando se quiere acceso remoto. La página pública va en Vercel.

## Alternativas consideradas

- **Nube con GPU.** Tiene costo y obliga a sacar los documentos del equipo.

## Consecuencias

- La privacidad no depende de un tercero y no hay costo de operación.
- Cada persona instala su propia copia y necesita equipo suficiente. Sin GPU funciona en CPU, más lento.
- Durante el acceso remoto, el tráfico pasa por Cloudflare.
- La disponibilidad depende de que la máquina esté encendida.
