# ADR-0009: Un solo worker de GPU

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

El equipo de referencia tiene una GPU NVIDIA con 8 GB de VRAM o más. El modelo propio, los embeddings y el reordenador suman unos 2.5 GB. Un LLM de 4B ocupa cerca de 4 GB y uno de 8B, cerca de 6 GB.

## Decisión

Usar un solo worker de GPU que ejecuta un trabajo a la vez. Con un LLM de 4B, todos los modelos se mantienen cargados. Con uno de 8B se cargan por turnos: primero el LLM procesa todas las afirmaciones, se descarga y después corren los demás por lotes.

## Alternativas consideradas

- **Varios servicios de modelos simultáneos.** No caben con seguridad en 8 GB.

## Consecuencias

- El uso de memoria es predecible.
- El orden de las etapas sirve para los dos casos.
- Los análisis simultáneos esperan su turno.
