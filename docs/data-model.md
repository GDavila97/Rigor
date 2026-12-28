# Modelo de datos

Todos los datos viven en PostgreSQL 16 con pgvector ([ADR-0001](adr/0001-postgresql-y-pgvector.md)). Los archivos van en disco, y la base guarda su ruta relativa y su hash. Los nombres en inglés y los valores de cada enumeración están en el [glosario](glossary.md).

La fuente de verdad son las migraciones de `backend/migrations`. Una prueba comprueba que coinciden con los modelos de `backend/src/rigor/adapters/postgres/tables`.

## Convenciones

- Los identificadores son UUID generados por la app. Las excepciones son `setting`, que usa su clave; `login_throttle`, que usa un hash del correo, y `citation_reference`, que usa las dos que relaciona.
- Las fechas y horas llevan zona horaria. `retraction_date` es una fecha de calendario, porque las fuentes la publican sin hora.
- Los valores fijos son enumeraciones de PostgreSQL.
- Los rangos y las combinaciones válidas se comprueban dos veces: en el dominio, con un mensaje claro, y en la base, con restricciones.

## Esquemas

| Esquema | Contenido | Quién lo define |
|---|---|---|
| `public` | Datos de la app | Migración `0001` |
| `eval` | Datos de evaluación, separados de los de uso | Migración `0001` |
| `procrastinate` | Cola de trabajos | Migración `0002`, con una copia del esquema de la librería |

La migración `0003` añade a `public` lo que necesita el acceso: `password_reset`, `login_throttle` y las columnas `user_account.disabled_at`, `invitation.revoked_at` y `session.last_seen_at`. La `0004` añade lo que necesita la [extracción](extraction.md): la ruta del texto extraído y sus avisos, la posición de cada referencia, la confianza y el origen de cada enlace, y las marcas de lo corregido o descartado.

## Entidades y relaciones

### Proyecto, bibliografía y fuentes

```mermaid
erDiagram
    user_account ||--o{ project : posee
    project ||--o{ document_version : tiene
    document_version ||--o{ reference_file : incluye
    document_version ||--o{ analysis_job : procesa
    document_version ||--o{ reference : cita
    reference ||--o| reference_resolution : "se resuelve en"
    reference ||--o{ source_text : obtiene
    shared_file |o--o{ source_text : "se reutiliza en"
    source_text ||--o{ passage : "se divide en"
    model_version |o--o{ passage : "calcula el vector de"
```

### Citas, veredictos y valoraciones

```mermaid
erDiagram
    document_version ||--o{ citation : contiene
    citation ||--o{ citation_reference : señala
    reference ||--o{ citation_reference : aparece
    citation ||--o{ claim : "se separa en"
    citation ||--o| combined_verdict : resume
    claim ||--o{ special_check : comprueba
    claim ||--o{ verdict : recibe
    reference ||--o{ verdict : contrasta
    passage |o--o{ verdict : evidencia
    model_version ||--o{ verdict : produce
    verdict ||--o| verdict_trace : explica
    verdict |o--o{ user_review : valora
    citation |o--o{ user_review : valora
    reference_resolution |o--o{ user_review : valora
    user_account ||--o{ user_review : escribe
```

### Cuentas y evaluación

```mermaid
erDiagram
    user_account ||--o{ external_identity : vincula
    user_account ||--o{ session : inicia
    user_account ||--o{ invitation : crea
    user_account ||--o| password_reset : restablece
    eval_dataset ||--o{ eval_example : contiene
    eval_dataset ||--o{ eval_run : mide
    model_version ||--o{ eval_run : evalúa
```

`external_cache`, `login_throttle`, `setting` y `test_document` no se relacionan con otras tablas.

## Reglas que garantiza la base

| Tabla | Regla |
|---|---|
| `user_account` | El correo es único y se guarda en minúsculas |
| `invitation` | Hay una abierta por correo como máximo, es decir, sin usar ni revocar |
| `password_reset` | Hay uno por cuenta como máximo |
| `document_version` | El número es único dentro del proyecto y empieza en 1 |
| `reference` | La clave es única dentro del documento, y la posición empieza en 1 |
| `citation_reference` | La confianza va de 0 a 1 |
| `reference_resolution` | Hay una por referencia; lleva proveedor si la referencia se encontró |
| `source_text` | Solo las fuentes de acceso abierto pueden usar un `shared_file`; un PDF propio nunca se comparte |
| `passage` | El vector y el modelo que lo calculó se registran juntos |
| `citation` | `is_quotation` se calcula a partir de `quoted_text` |
| `verdict` | Hay uno por afirmación y referencia; la seguridad va de 0 a 1 |
| `user_review` | Tiene exactamente un objetivo; `target_type` se calcula a partir de él |
| `analysis_job` | El progreso va de 0 a 100 |

## Acceso

- `session`, `invitation` y `password_reset` guardan el hash de su token, nunca el token.
- El estado de una invitación (pendiente, usada, revocada o vencida) no se guarda: se deduce de `used_at`, `revoked_at` y `expires_at`.
- `password_reset` se borra al usarlo. `login_throttle` no se relaciona con `user_account`, porque también cuenta los intentos con correos sin cuenta.
- `setting` guarda el hash del código de configuración mientras no hay administrador.

Las reglas de uso están en [cuentas y acceso](auth.md).

## Extracción y correcciones

- El texto del documento, por párrafos, va en un archivo JSON de la carpeta del proyecto. `document_version.extracted_text_path` guarda su ruta. `citation.start_offset` y `end_offset` son posiciones en ese texto, con los párrafos separados por un salto de línea.
- `citation.missing_keys` guarda lo que la cita señala y no está en la bibliografía.
- Lo corregido o descartado por una persona lleva `corrected_at` o `dismissed_at`. Una referencia añadida a mano tiene `data_source` con el valor `user`, y un enlace hecho a mano, `origin` con el valor `user`. Otra extracción no cambia nada de esto ([ADR-0020](adr/0020-las-correcciones-sobreviven-a-otra-extraccion.md)).
- La unicidad de `reference.key` se comprueba al confirmar la transacción, porque una nueva extracción puede intercambiar claves.

## Vectores

`passage.embedding` es un `vector(768)`, la dimensión del primer modelo candidato. Cambiarla exige una migración que cambie el tipo de la columna y vuelva a calcular los vectores. `embedding_model_id` identifica el modelo que produjo cada uno: solo se pueden comparar vectores del mismo modelo.

La búsqueda ordena por distancia coseno y se limita a las fuentes indicadas. Cuando además hay una distancia máxima, ese filtro se aplica fuera de una CTE `MATERIALIZED`, por el motivo descrito en el [ADR-0001](adr/0001-postgresql-y-pgvector.md#notas).

## Índices

| Tabla | Columnas | Para qué |
|---|---|---|
| `passage` | `embedding`, HNSW con distancia coseno | Búsqueda de pasajes parecidos |
| `reference` | `document_version_id`, `key`, único; `doi` | Bibliografía de un documento; búsqueda por DOI |
| `citation` | `document_version_id`, `page` | Citas de un documento, por página |
| `verdict` | `claim_id`, `reference_id`; `label`; `evidence_level` | Veredicto de una afirmación; filtros de resultados |
| `external_cache` | `provider`, `query_key`, único; `expires_at` | Consulta y vencimiento de la caché |
| `analysis_job` | `status`, `started_at` | Trabajos por estado |
| `shared_file` | `sha256`, único | No guardar dos veces la misma fuente |

Todas las llaves foráneas tienen además un índice que empieza por su columna. PostgreSQL no lo crea por sí mismo, y sin él cada borrado en cascada recorrería tablas completas.

## Borrado

Las decisiones están en el [ADR-0017](adr/0017-borrado-por-llaves-foraneas.md).

| Relación | Al borrar | Motivo |
|---|---|---|
| Toda la cadena de un proyecto | `CASCADE` | No debe quedar contenido |
| Cuenta con sus identidades, sesiones, invitaciones, enlace de restablecimiento y valoraciones | `CASCADE` | Son datos de esa persona |
| `project` hacia `user_account` | `RESTRICT` | Los proyectos tienen archivos: se borran antes, desde la app |
| `source_text` hacia `shared_file` | `RESTRICT` | Impide borrar un archivo en uso |
| `passage`, `verdict` y `eval_run` hacia `model_version` | `RESTRICT` | Un resultado siempre conserva el modelo que lo produjo |
| `verdict` hacia su pasaje de evidencia | `SET NULL` | Quitar una fuente no borra el veredicto |

`shared_file.use_count` cuenta los `source_text` que usan el archivo. Cuando llega a cero se borra la fila y, tras confirmar la transacción, el archivo.

`analysis_job.queue_job_id` guarda el identificador del trabajo en la cola, sin llave foránea, porque la cola borra sus filas al terminar cada trabajo.

## Roles

| Rol | Puede | Lo usa |
|---|---|---|
| `rigor_migrations` | Crear y cambiar tablas; es el dueño de los esquemas | Alembic |
| `rigor_app` | Leer y escribir datos | La API y los workers |
| `rigor_readonly` | Leer datos | La exportación y la evaluación |

Ninguno es superusuario ni puede crear roles o bases de datos. `rigor_readonly` no tiene acceso a la cola ni a `user_account`, `external_identity`, `invitation`, `session`, `password_reset`, `login_throttle` y `setting`, porque guardan credenciales o configuración que la exportación no necesita. Cada migración que cree una tabla debe concederle la lectura de forma explícita. `rigor_app` recibe permisos sobre las tablas nuevas automáticamente.

Los roles los crea `infra/postgres/init-roles.sh` con las contraseñas de las variables de entorno. Docker lo ejecuta solo al crear el volumen. El mismo script crea la extensión `vector`, porque pgvector no permite que lo haga un rol sin privilegios de superusuario; la migración comprueba que exista.

Se puede volver a ejecutar, por ejemplo para cambiar las contraseñas. Compose debe recrear antes el contenedor para que reciba los valores nuevos:

```bash
docker compose --env-file .env -f infra/docker-compose.yml --profile dev up -d --wait
docker compose --env-file .env -f infra/docker-compose.yml --profile dev \
  exec postgres /docker-entrypoint-initdb.d/init-roles.sh
```

## Migraciones

Se ejecutan aparte de la app, con el rol `rigor_migrations` y la conexión de `MIGRATIONS_DATABASE_URL`:

```bash
uv run --env-file .env alembic upgrade head      # aplicar las pendientes
uv run --env-file .env alembic downgrade -1      # deshacer la última
uv run --env-file .env alembic check             # comparar los modelos con la base
uv run --env-file .env alembic revision --autogenerate --rev-id 0005 -m "descripción"
```

Deshacer una migración borra los datos de las tablas que elimina.

La migración `0002` aplica una copia fija del esquema de Procrastinate. Al actualizar la librería puede hacer falta otra migración con sus cambios: una prueba falla si el esquema instalado ya no coincide con el aplicado.
