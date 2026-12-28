# Rigor

**Verificación transparente de citas para tesis, artículos y otros documentos académicos.**

Rigor comprueba que cada fuente citada exista y que diga lo que el texto afirma. Trabaja en español, contrasta afirmaciones con fuentes en otros idiomas y muestra cómo llegó el modelo a cada veredicto, para que se pueda decidir si confiar en él. El documento nunca sale del equipo donde se analiza.

Revisa tres cosas:

1. **La bibliografía:** que cada referencia exista, que sus datos sean correctos y que no esté retractada.
2. **Cada frase con cita:** si la fuente la respalda, la respalda en parte, no la respalda o la contradice, con el pasaje exacto como evidencia.
3. **Su propio razonamiento:** una traza del proceso y una vista del interior del modelo.

## Estado

En desarrollo, fase F3: extracción del documento. Todavía no se comprueba ninguna cita: las tres revisiones anteriores son el objetivo. Hoy existen:

- el modelo de datos completo, el almacén de archivos y la cola de trabajos con sus dos workers,
- una API con cuentas, sesiones, invitaciones y proyectos privados,
- la extracción de citas, referencias y sus enlaces desde DOCX, LaTeX y PDF, con una API para corregirla y confirmarla,
- una pantalla de inicio y un sitio de una página.

La app web todavía no tiene pantallas para entrar, administrar cuentas ni subir documentos: por ahora se usan la API y la consola.

## Stack

| Parte | Tecnología |
|---|---|
| App | React, TypeScript y Vite |
| Sitio público | Next.js con exportación estática |
| API y workers | Python, FastAPI, Pydantic, SQLAlchemy, Alembic y Procrastinate |
| Datos, vectores y cola de trabajos | PostgreSQL 16 y pgvector |
| Extracción de PDF | GROBID |
| Modelos (previsto) | PyTorch, Transformers y Ollama |

## Arquitectura

El backend es hexagonal y ejecuta cada análisis como un pipeline de etapas reanudables. Todo corre en local con Docker Compose. El sitio público es estático y nunca recibe documentos.

```
apps/web        App
apps/site       Sitio público
packages/ui     Tokens de diseño, tipografías y componentes compartidos
backend         API, pipeline de análisis y workers
ml              Entrenamiento, evaluación e interpretabilidad
infra           Docker Compose y roles de PostgreSQL
scripts         Herramientas del repositorio
docs            Documentación
```

| Documento | Contenido |
|---|---|
| [Arquitectura](docs/architecture.md) | Componentes, pipeline, organización del código y versiones |
| [Modelo de datos](docs/data-model.md) | Entidades, relaciones, índices, roles y borrado |
| [Extracción del documento](docs/extraction.md) | Qué se lee de cada formato, cómo se enlazan las citas, garantías y límites |
| [Decisiones](docs/adr/README.md) | Registro de decisiones de arquitectura (ADR) |
| [Cuentas y acceso](docs/auth.md) | Primer arranque, invitaciones, sesiones, Google y GitHub, y restablecimiento |
| [Seguridad](docs/security.md) | Amenazas, cómo se mitiga cada una y riesgos aceptados |
| [Privacidad](docs/privacy.md) | Qué datos salen del equipo y cuáles nunca |
| [Banco de extracción](ml/datasets/README.md#banco-de-extracción) | Documentos de prueba con respuestas, y cómo medir la extracción |
| [Guía de anotación](ml/datasets/guia-anotacion.md) | Cómo se etiqueta el conjunto de evaluación en español |
| [Glosario](docs/glossary.md) | Equivalencias entre los términos en español y el código |
| [Revisión de fugas](docs/leak-checks.md) | Escaneo de secretos y datos personales |

## Requisitos

- Node.js 26.15.1 y pnpm. pnpm cambia por sí mismo a la versión fijada.
- [uv](https://docs.astral.sh/uv/) 0.13.7 o posterior, anterior a la 0.15. uv instala la versión de Python fijada.
- Docker con Compose, para los servicios. GROBID, que lee los PDF, necesita unos 3 GB de memoria.
- `psql`, solo para las pruebas de integración.
- Para ejecutar los modelos, cuando estén disponibles: GPU NVIDIA con 8 GB de VRAM o más. El estado actual no necesita GPU.

## Desarrollo

Todos los comandos se ejecutan desde la raíz del repositorio.

```bash
cp .env.example .env    # completar las variables obligatorias
pnpm install
uv sync
```

`DATA_DIR` debe apuntar a una carpeta que ya exista, de preferencia fuera del repositorio.

### Base de datos

Levantar PostgreSQL. La primera vez crea también los roles, con las contraseñas de `.env`:

```bash
docker compose --env-file .env -f infra/docker-compose.yml --profile dev up -d --wait
```

Crear las tablas, o aplicar las migraciones pendientes después de actualizar el código:

```bash
uv run --env-file .env alembic upgrade head
```

Un volumen creado antes de que existieran los roles necesita ejecutar su script una vez. El [modelo de datos](docs/data-model.md#roles) explica cómo, y también cómo cambiar las contraseñas.

El puerto se publica solo en `127.0.0.1`, salvo que se cambie `BIND_ADDRESS`.

### Lectura de PDF

Los PDF se leen con GROBID, que corre en CPU. Para levantarlo junto con la base:

```bash
docker compose --env-file .env -f infra/docker-compose.yml --profile dev --profile pdf up -d --wait
```

La primera vez descarga cerca de 500 MB. Los perfiles `gpu` y `full` también lo incluyen. Sin GROBID, los DOCX y el LaTeX funcionan igual, y la extracción de un PDF falla con un aviso.

GROBID no tiene autenticación, así que su puerto se publica siempre en `127.0.0.1`. Si corre en otro equipo, se llega a él por un túnel SSH, sin cambiar `GROBID_URL`:

```bash
ssh -N -L 8070:127.0.0.1:8070 usuario@servidor
```

### Primer arranque

Una instalación nueva no tiene cuentas. Crear el administrador, que pide la contraseña sin mostrarla:

```bash
uv run --env-file .env python -m rigor.cli create-admin --name "Nombre" --email persona@example.org
```

La API también permite crearlo, con un código de un solo uso que escribe en la consola al iniciar. Las demás personas entran con una invitación. Todo está en [cuentas y acceso](docs/auth.md), incluido cómo recuperar una contraseña.

### Servicios

Iniciar la API en http://127.0.0.1:8000. Necesita la base de datos en marcha y con las migraciones aplicadas:

```bash
uv run --env-file .env python -m rigor.api --reload
```

Iniciar los workers, cada uno en su terminal:

```bash
uv run --env-file .env python -m rigor.workers cpu
uv run --env-file .env python -m rigor.workers gpu
```

Se detienen con Ctrl+C, después de terminar el trabajo en curso. El de GPU arranca sin GPU, porque todavía no carga modelos.

Iniciar la app en http://127.0.0.1:5173 y el sitio en http://127.0.0.1:3000:

```bash
pnpm dev
pnpm dev:site
```

### Comprobaciones

| Parte | Comandos |
|---|---|
| Web | `pnpm lint`, `pnpm format:check`, `pnpm typecheck`, `pnpm test`, `pnpm build`, `pnpm audit` |
| Python | `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run pytest --cov`, `uv run pip-audit --skip-editable` |
| Antes de cada commit | `scripts/check-leaks.sh` |

Las pruebas de integración solo corren si `TEST_DATABASE_URL` está definida. Necesitan un servidor aparte del de desarrollo, porque crean y borran bases y roles; si detectan los roles de una instalación, se detienen. Para levantar uno temporal:

```bash
docker run --rm -d --name rigor-test -p 127.0.0.1:55432:5432 \
  -e POSTGRES_PASSWORD=solo-para-pruebas pgvector/pgvector:1.0.0-pg16
TEST_DATABASE_URL=postgresql://postgres:solo-para-pruebas@127.0.0.1:55432/postgres \
  uv run pytest --cov
docker stop rigor-test    # elimina el contenedor y sus datos
```

El CI lee los PDF con respuestas de GROBID ya grabadas. Las pruebas con el servicio real solo corren si `TEST_GROBID_URL` está definida:

```bash
TEST_GROBID_URL=http://127.0.0.1:8070 uv run pytest -m grobid
```

## Variables de entorno

La API no arranca si falta una variable obligatoria o si su valor es inseguro. [`.env.example`](.env.example) describe cada una.

| Variable | Obligatoria | Para qué sirve |
|---|---|---|
| `SECRET_KEY` | Sí | Firma los tokens CSRF y el acceso con Google y GitHub; al menos 32 caracteres aleatorios |
| `DATABASE_URL` | Sí | Conexión de la app a PostgreSQL, con el rol `rigor_app` |
| `DATA_DIR` | Sí | Carpeta de documentos y archivos temporales |
| `MIGRATIONS_DATABASE_URL` | Para las migraciones | Conexión con el rol `rigor_migrations` |
| `POSTGRES_PASSWORD` | Para Docker Compose | Contraseña del superusuario del contenedor |
| `RIGOR_MIGRATIONS_PASSWORD`, `RIGOR_APP_PASSWORD`, `RIGOR_READONLY_PASSWORD` | Para Docker Compose | Contraseñas de los tres roles de la base |
| `POSTGRES_USER`, `POSTGRES_DB` | No | Usuario y base de datos del contenedor |
| `BIND_ADDRESS`, `POSTGRES_PORT`, `GROBID_PORT` | No | Dónde publican sus puertos los contenedores |
| `WEB_ORIGIN`, `API_PUBLIC_URL` | No | Direcciones públicas de la app web y de la API; por defecto, las de desarrollo |
| `TRUSTED_PROXIES` | Detrás de un proxy | Proxies de los que se acepta la IP del visitante |
| `AUTH_REQUESTS_PER_MINUTE` | No | Límite por dirección IP en las rutas de acceso |
| `SESSION_IDLE_HOURS`, `SESSION_MAX_DAYS` | No | Caducidad de las sesiones |
| `INVITATION_DAYS`, `PASSWORD_RESET_HOURS` | No | Vigencia de los enlaces |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | No | Envío de los enlaces por correo |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | No | Acceso con Google |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | No | Acceso con GitHub |
| `GROBID_URL` | No | Dirección de GROBID, que recibe los PDF: solo este equipo o una red privada |
| `GROBID_TIMEOUT_SECONDS` | No | Espera máxima por cada PDF |
| `OLLAMA_BASE_URL` | No | Dirección del LLM local |
| `LOG_LEVEL` | No | Detalle de los registros |
| `SENTRY_DSN`, `VITE_SENTRY_DSN` | No | Reporte de errores, apagado si están vacías |
| `TEST_DATABASE_URL` | No | Servidor exclusivo para las pruebas de integración |
| `TEST_GROBID_URL` | No | GROBID en marcha, para las pruebas con PDF |

## Licencia

[Apache-2.0](LICENSE) © 2026 Gustavo de Ávila Herrera
