# ADR-0001: PostgreSQL 16 con pgvector

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

Rigor guarda datos relacionales, decenas de miles de vectores por documento y una cola de trabajos. La API y los procesos de análisis escriben al mismo tiempo. La app ya corre con Docker Compose.

## Decisión

Usar PostgreSQL 16 con pgvector, en Docker, para los datos relacionales, los vectores y la cola. Los archivos y los internos del modelo van en disco; la base solo guarda su ruta y su hash.

## Alternativas consideradas

- **SQLite con sqlite-vec.** Es un solo archivo y no necesita servicio, pero admite un solo escritor, su extensión vectorial es joven y dificulta tener la cola en la misma base.
- **PostgreSQL con Qdrant aparte.** Tiene la búsqueda vectorial más potente, a cambio de operar dos servicios.

## Consecuencias

- Datos, vectores y cola quedan en un solo lugar, con escritura concurrente e índices HNSW.
- La base se mantiene ligera, porque los archivos grandes van en disco.
- Hace falta un contenedor más.
- Tras un borrado hay que programar un `VACUUM`, porque PostgreSQL no libera el espacio de los vectores de inmediato.

## Notas

**2026-12-25, versión de pgvector.** Se fija la 1.0.0, publicada el 2026-12-08. No hay datos que migrar. De sus notas de actualización, esto afecta a Rigor:

- Los recorridos iterativos de HNSW quedan activos por defecto. Convienen a las búsquedas filtradas por fuente: si el filtro descarta candidatos, el índice sigue buscando hasta completar los resultados pedidos.
- Pueden volver lentas las consultas que filtran por distancia y usan `LIMIT`. En ese caso, la búsqueda va en una CTE `MATERIALIZED` y el filtro por distancia, fuera de ella.
- La imagen pasa de Debian Bookworm a Trixie. Solo importaría al reutilizar un volumen creado con la imagen anterior.

Los cambios de IVFFlat no aplican, porque el índice elegido es HNSW.

**2026-12-25, permisos y alcance del índice.** Comprobado al implementar el modelo de datos:

- pgvector no se declara como extensión de confianza, así que solo un superusuario puede crearla. La crea el script de roles, y la migración usa `CREATE EXTENSION IF NOT EXISTS`.
- HNSW es aproximado. En una prueba con vectores muy cercanos a un mismo punto pero alejados entre sí, buena parte de los pasajes quedó fuera del alcance del índice, incluso con recorridos iterativos. La calidad de la búsqueda debe medirse (recall@k) con datos reales.
