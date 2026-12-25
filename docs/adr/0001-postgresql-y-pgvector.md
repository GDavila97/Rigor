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
