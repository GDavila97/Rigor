# ADR-0020: Las correcciones sobreviven a otra extracción

- **Estado:** Aceptada
- **Fecha:** 2026-12-27

## Contexto

Una persona corrige lo detectado y después puede repetir la extracción, por ejemplo cuando mejora un lector. Borrar todo y volver a empezar perdería su trabajo. Tampoco basta con comparar claves: una referencia numerada como «3» puede ser otra obra en la nueva lectura.

## Decisión

Cada extracción se une con lo guardado, en lugar de sustituirlo:

- Lo detectado se empareja con lo existente mediante reglas de más a menos estrictas. En las referencias: texto original, DOI, título con año y, por último, clave. En las citas: posición, marca y frase.
- Lo que una persona añadió, editó, enlazó o descartó no cambia. Las referencias que usan sus citas tampoco se borran.
- El resto se actualiza, y conserva su identificador si sigue presente.
- El origen se deduce de los datos: `data_source` con el valor `user`, `corrected_at` y `dismissed_at`, y `origin` en cada enlace.
- Descartar no borra. Así, la misma detección falsa no reaparece y se puede deshacer.

## Alternativas consideradas

- **Reemplazar todo.** Es más simple, pero pierde las correcciones.
- **Guardar las correcciones aparte y aplicarlas encima.** Conserva el historial, pero toda consulta tendría que combinar dos fuentes.
- **Impedir otra extracción tras corregir.** Obliga a elegir entre las correcciones y un lector mejor.

## Consecuencias

- La unión es una función pura del dominio, con sus propias pruebas.
- Si la nueva lectura separa o junta frases, una cita corregida puede quedar junto a otra detectada que equivale a ella. Se resuelve descartando una.
- No se guarda el valor anterior a una corrección, salvo el texto original de la referencia.
