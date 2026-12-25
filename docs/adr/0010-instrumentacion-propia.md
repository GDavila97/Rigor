# ADR-0010: Instrumentación propia del modelo

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

Mostrar cómo decidió el modelo es uno de los diferenciadores de Rigor.

## Decisión

Escribir la instrumentación: hooks de PyTorch para la atención y los estados ocultos, lente de logits para la decisión capa por capa y gradientes integrados para las palabras más importantes.

## Alternativas consideradas

- **Usar solo BertViz o Captum.** Dejaría en manos de terceros una parte central del producto.

## Consecuencias

- Se controla qué se captura y cómo se guarda, lo que permite reproducir un análisis sin GPU.
- Captum se usa en las pruebas para validar la implementación.
- Hay más código propio que mantener, ligado a la arquitectura del modelo.
