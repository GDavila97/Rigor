# ADR-0014: Lista de hosts permitidos y prueba automática de no fuga

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

La promesa central es que el texto del documento nunca sale del equipo. Los workers sí necesitan consultar fuentes abiertas.

## Decisión

Permitir que los workers se conecten solo a una lista de hosts. Una prueba en el CI analiza un documento con marcas únicas y falla si alguna aparece en una petición saliente.

## Alternativas consideradas

- **Confiar en la revisión de código.** Un descuido pasaría inadvertido.

## Consecuencias

- La promesa de privacidad se demuestra con una prueba.
- Añadir una fuente exige actualizar la lista.
- La prueba debe cubrir toda función nueva que se conecte a Internet.
