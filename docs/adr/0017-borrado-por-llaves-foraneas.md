# ADR-0017: Borrado de un proyecto mediante llaves foráneas

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

Al borrar un proyecto no debe quedar nada de su contenido. Dos partes del modelo no encajan con una cascada simple:

- Una valoración (`user_review`) puede referirse a un veredicto, a una resolución o a una cita. Con un tipo y un identificador genéricos no hay llave foránea posible, y sus notas quedarían huérfanas.
- Un archivo de acceso abierto (`shared_file`) puede servir a varios proyectos.

## Decisión

- Toda la cadena de un proyecto usa `ON DELETE CASCADE`.
- `user_review` tiene tres llaves foráneas, `verdict_id`, `reference_resolution_id` y `citation_id`, y una restricción exige exactamente una. `target_type` es una columna calculada a partir de ellas.
- `shared_file` lleva un contador de usos. La app lo actualiza en la misma transacción que crea o borra los textos que lo usan. El archivo se elimina del disco después de confirmar la transacción en la que llegó a cero.
- Un usuario con proyectos no se puede borrar directamente (`ON DELETE RESTRICT`): antes hay que borrar sus proyectos, porque también tienen archivos en disco.

## Alternativas consideradas

- **Tipo e identificador genéricos con triggers.** Es lógica oculta en la base y no impide apuntar a algo inexistente.
- **Tipo e identificador genéricos con limpieza en la app.** Un borrado directo en la base dejaría residuos.
- **Contador de usos con triggers.** Mantendría el contador aun ante borrados directos, pero el archivo en disco seguiría dependiendo de la app.

## Consecuencias

- PostgreSQL garantiza que no quedan filas huérfanas, y una prueba recorre todas las tablas para comprobarlo.
- Un nuevo tipo de objetivo para las valoraciones exige una columna y una migración.
- Borrar proyectos directamente en la base deja mal el contador de los archivos compartidos y sus archivos en disco. El borrado siempre pasa por la app.
- Si el disco falla después de confirmar la transacción, puede quedar un archivo sin dueño. La limpieza periódica prevista los eliminará.
