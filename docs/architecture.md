# Arquitectura de Rigor

Rigor comprueba que cada referencia de un documento académico exista y que diga lo que el texto afirma. Corre en local, en un equipo con GPU NVIDIA de 8 GB de VRAM o más, y el texto del documento nunca sale de esa máquina.

Este documento describe la arquitectura objetivo. El estado de la implementación está en el [README](../README.md) y el porqué de cada decisión, en los [ADR](adr/README.md).

## Vista general

```mermaid
flowchart LR
    navegador[Navegador] --> web[web: SPA]
    web --> api[api: FastAPI]
    api <--> postgres[(PostgreSQL 16 + pgvector)]
    postgres <--> cpu[worker-cpu]
    postgres <--> gpu[worker-gpu]
    cpu --> grobid[GROBID]
    cpu -- solo metadatos --> fuentes[Fuentes abiertas]
    gpu --> modelos[Modelos propios en PyTorch]
    gpu --> ollama[Ollama: LLM local]
    site[site: página pública en Vercel]
```

Todo corre en el equipo de quien lo instala, salvo las fuentes abiertas y la página pública. La página pública es estática, no se conecta con la app y no recibe documentos.

## Componentes

| Componente | Qué hace | Tecnología |
|---|---|---|
| **web** | Carga, confirmación, resultados, transparencia y configuración | React, TypeScript y Vite |
| **site** | Página pública con una demostración grabada | Next.js con exportación estática |
| **api** | Autenticación, proyectos, subida de archivos, resultados, progreso en vivo y exportaciones | FastAPI, Pydantic, SQLAlchemy y Alembic |
| **worker-cpu** | Extracción, búsqueda en fuentes abiertas, descargas de acceso abierto, troceo y reportes | Python |
| **worker-gpu** | Embeddings, reordenamiento, decisión y captura de internos, un trabajo a la vez | PyTorch y Transformers |
| **ollama** | Separa frases compuestas y redacta la explicación. Nunca decide el veredicto | LLM local cuantizado |
| **grobid** | Extrae del PDF el texto, las citas y la bibliografía, y las enlaza | GROBID en CPU |
| **postgres** | Datos, vectores y cola de trabajos | PostgreSQL 16 y pgvector |
| **ml/** | Entrenamiento, evaluación y conjuntos de datos. No es un servicio | Scripts de Python |

## Almacenamiento

Los datos relacionales, los vectores y la cola viven en una sola base PostgreSQL con pgvector ([ADR-0001](adr/0001-postgresql-y-pgvector.md)). Los documentos, los textos extraídos y los internos del modelo van en disco, en una carpeta por proyecto. La base solo guarda su ruta y su hash.

Las entidades, los índices, los roles y las reglas de borrado están en el [modelo de datos](data-model.md).

### Archivos en disco

`DATA_DIR` es la carpeta de datos. Debe existir y permitir escritura; si no, la app no arranca. Dentro hay tres carpetas:

| Carpeta | Contenido | Cuándo se borra |
|---|---|---|
| `projects/<id>/` | Archivos de un proyecto | Con el proyecto |
| `shared/` | Fuentes de acceso abierto, que pueden servir a varios proyectos | Cuando ningún proyecto las usa |
| `tmp/<id>/` | Temporales de un trabajo | Al empezar cada intento y al terminar el trabajo |

- Los nombres los genera la app. El nombre original de un archivo nunca forma parte de una ruta.
- Toda ruta se comprueba antes de usarla: no puede salir de `DATA_DIR`, tampoco mediante enlaces simbólicos.
- Si la escritura falla, se borra lo escrito. La fila que señala un archivo se crea después de guardarlo completo, así que un corte puede dejar un archivo sin dueño, pero nunca una fila que apunte a uno incompleto.

## Pipeline de análisis

Cada etapa es un trabajo de la cola, guarda un punto de control y se puede reanudar sin repetir lo hecho.

| # | Etapa | Dónde |
|---|---|---|
| 1 | Extraer citas, referencias y posiciones del documento | worker-cpu |
| 2 | Importar el archivo del gestor o la biblioteca de Zotero y unir los datos | worker-cpu |
| 3 | El usuario confirma o corrige lo detectado | api y web |
| 4 | Resolver cada referencia en fuentes abiertas; detectar datos distintos y retracciones | worker-cpu |
| 5 | Conseguir el texto: PDF propio o de Zotero, versión abierta legal o resumen | worker-cpu |
| 6 | Trocear los textos en fragmentos con página y posición | worker-cpu |
| 7 | Calcular embeddings de fragmentos y afirmaciones | worker-gpu |
| 8 | Separar afirmaciones compuestas, con salida JSON validada | worker-gpu (Ollama) |
| 9 | Buscar candidatos con pgvector y reordenarlos | worker-gpu |
| 10 | Decidir con el modelo propio, calibrar la seguridad y capturar los internos | worker-gpu |
| 11 | Verificar citas textuales y cifras con reglas | worker-cpu |
| 12 | Redactar la explicación de lo ya decidido | worker-gpu (Ollama) |
| 13 | Agregar veredictos por cita y resumen del documento | worker-cpu |

Está implementada la etapa 1, junto con la API para confirmar y corregir de la etapa 3. [Extracción del documento](extraction.md) describe qué se lee de cada formato, cómo se enlazan las citas y sus límites.

Solo las etapas 4 y 5 salen a Internet, y solo con metadatos de las referencias. El modo sin conexión las salta.

### Cola y workers

La cola es Procrastinate, dentro de PostgreSQL ([ADR-0007](adr/0007-cola-con-procrastinate.md)). Hay dos, `cpu` y `gpu`, y cada una tiene su worker.

```mermaid
sequenceDiagram
    participant caso as Caso de uso
    participant base as PostgreSQL
    participant worker as Worker
    caso->>base: Crea analysis_job y encola, en una transacción
    worker->>base: Toma el trabajo
    loop Cada paso pendiente
        worker->>worker: Ejecuta el paso
        worker->>base: Guarda el punto de control y el progreso
    end
    worker->>base: Marca el trabajo como completado
```

- **Reanudación.** Al reintentar, los pasos ya registrados en el punto de control no se repiten. Un paso interrumpido sí se ejecuta otra vez, así que debe dar el mismo resultado al repetirse.
- **Datos entre pasos.** Lo que otro paso necesite va en la base o en la carpeta del proyecto. La carpeta temporal se vacía entre intentos.
- **Reintentos.** Un trabajo que falla se reintenta hasta tres veces, con esperas crecientes. Después queda como fallido.
- **Workers detenidos de golpe.** Cada minuto, el worker de CPU devuelve a la cola los trabajos cuyo worker dejó de responder, también los de GPU.
- **Una GPU, un trabajo.** Los trabajos de `gpu` comparten un candado: nunca corren dos a la vez, aunque haya más de un worker ([ADR-0009](adr/0009-un-solo-worker-gpu.md)). El de CPU atiende dos a la vez.
- **Errores.** `analysis_job.error` guarda solo un código o el tipo de error. El mensaje podría contener texto del documento.
- **Fallos definitivos.** Un archivo dañado o sin texto no se reintenta: el trabajo falla en el primer intento.

## Modelos

Son candidatos: la elección final se hace con los datos de la evaluación. El conjunto en español se anota con una [guía propia](../ml/datasets/guia-anotacion.md).

| Uso | Candidato | Licencia |
|---|---|---|
| Embeddings | multilingual-e5-base (alternativas: BGE-M3, Qwen3-Embedding-0.6B) | MIT (alternativas: MIT, Apache 2.0) |
| Reordenador | bge-reranker-v2-m3 | Apache 2.0 |
| Decisión | mDeBERTa-v3-base-xnli-multilingual-nli-2mil7, ajustado en el proyecto | MIT |
| LLM local | qwen3.5:4b en Ollama | Apache 2.0 |

El diseño parte de 8 GB de VRAM. Con un LLM de 4B caben todos los modelos a la vez; con uno de 8B se cargan por turnos ([ADR-0009](adr/0009-un-solo-worker-gpu.md)).

## Transparencia

La instrumentación del modelo es propia ([ADR-0010](adr/0010-instrumentacion-propia.md)): atención por capa y cabeza, decisión capa por capa mediante lente de logits, y palabras más importantes mediante gradientes integrados. Los internos se guardan en un archivo comprimido por decisión, lo que permite reproducir un análisis después sin GPU.

## Organización del código

```
apps/web/             SPA de la app, con Feature-Sliced Design
apps/site/            Página pública
packages/ui/          Tokens Editorial A, tipografías y componentes compartidos
backend/src/rigor/
  domain/             Entidades y reglas puras, incluidas las de detección de citas
  application/        Casos de uso
  ports/              Interfaces hacia el exterior
  adapters/           Implementaciones: postgres, documents, crossref, zotero, ollama, torch...
  pipeline/           Etapas, puntos de control y cola
  api/                Rutas, esquemas y seguridad de las peticiones
  cli/                Comandos de consola para las cuentas
  workers/            Tareas de la cola y arranque de worker-cpu y worker-gpu
backend/migrations/   Migraciones de Alembic
ml/                   training, evaluation, interpretability y datasets
infra/                Docker Compose y roles de PostgreSQL
scripts/              Herramientas del repositorio
docs/                 Arquitectura, modelo de datos, ADR y privacidad
```

La configuración (`config.py`), los logs (`logs.py`) y el monitoreo (`monitoring.py`) están en la raíz del paquete `rigor` porque los comparten la API, los workers y la consola.

`bootstrap.py`, también en la raíz, es el único lugar que une los puertos con sus adaptadores.

### Capas

| Capa | Conoce | No conoce |
|---|---|---|
| `domain` | Solo Python | Todo lo demás |
| `ports` | `domain` | Las tecnologías que hay detrás |
| `application`, `pipeline` | `domain` y `ports` | FastAPI, SQLAlchemy, Procrastinate y el disco |
| `adapters` | `domain`, `ports` y su tecnología | Los casos de uso |
| `api`, `workers`, `cli` | Los casos de uso y `bootstrap` | Las tablas y las consultas |

### Cómo fluye una petición

Por ejemplo, al crear un proyecto con `POST /projects`:

1. `api` identifica la sesión por su cookie y comprueba el token CSRF.
2. Valida la forma de la petición y rechaza los campos que no reconoce.
3. La ruta llama al caso de uso `CreateProject` con el propietario que indica la sesión.
4. El caso de uso abre una **unidad de trabajo**: una transacción con acceso a los repositorios y a la cola.
5. El dominio comprueba las reglas al construir la entidad.
6. El repositorio la guarda y la transacción se confirma. Ante cualquier error, se deshace completa.
7. `api` convierte el resultado, o el error, en la respuesta.

Cada petición ejecuta un caso de uso, y cada caso de uso, una transacción. La excepción es comprobar una contraseña: el intento se guarda antes, en su propia transacción, para que cuente aunque el resto falle. El acceso a la base es síncrono ([ADR-0016](adr/0016-acceso-sincrono-a-la-base-de-datos.md)).

Los errores tienen siempre la misma forma, con el mensaje en español:

```json
{
  "message": "La petición no es válida",
  "fields": [{ "field": "title", "message": "es obligatorio" }]
}
```

| Código | Cuándo |
|---|---|
| 401 | No hay una sesión válida, o el correo o la contraseña no son correctos |
| 403 | Falta el token CSRF, el rol no alcanza o el código de configuración no es válido |
| 404 | No existe, o pertenece a otra persona |
| 409 | Choca con el estado actual, como quitar al último administrador |
| 413 | La petición supera el tamaño permitido |
| 422 | La petición no tiene la forma esperada o un valor no es válido |
| 429 | Demasiados intentos; `Retry-After` indica los segundos de espera |

La excepción es el 413 de una petición que declara su tamaño: se rechaza sin leerla y la respuesta es texto plano, sin el JSON.

La respuesta nunca repite el valor recibido. Un error inesperado devuelve un mensaje genérico, y el registro guarda solo su tipo y dónde ocurrió.

### Convención de nombres

- **En inglés:** los identificadores del código, es decir, clases, funciones, variables, tablas, columnas, valores de enumeraciones, archivos y rutas de la API.
- **En español:** lo que lee una persona, es decir, la interfaz, la documentación, los comentarios, las pruebas descritas con texto y los mensajes de error y de registro.
- **Términos del dominio:** cada concepto tiene un único nombre en inglés, definido en el [glosario](glossary.md). Un concepto nuevo se añade ahí antes de usarlo en el código.
- **Bases de datos:** tablas y columnas en `snake_case`, con las tablas en singular. Los valores de enumeraciones también van en `snake_case`.
- **Commits:** tipo de Conventional Commits en inglés y descripción en español, en una sola línea.

### Workspace de Python

`backend` (`rigor-backend`) y `ml` (`rigor-ml`) forman un workspace de uv, definido en el `pyproject.toml` de la raíz. Comparten un solo `uv.lock`, un solo `.venv` y la configuración de ruff, mypy y pytest. Todos los comandos se ejecutan desde la raíz con `uv run`.

Los paquetes siguen separados. `rigor-ml` usa `rigor-backend` para medir los mismos lectores que ejecuta la app, pero nunca al revés, y así las dependencias de entrenamiento no llegan a la API. Para instalar solo un miembro, sin herramientas de desarrollo, como necesitan las imágenes Docker:

```bash
uv sync --locked --no-dev --package rigor-backend
```

### Principios y patrones

- **Puertos y adaptadores en el backend.** El dominio y los casos de uso no conocen FastAPI, PostgreSQL ni PyTorch, así que cambiar un modelo o un proveedor no toca el núcleo.
- **Pipeline por etapas.** Etapas pequeñas, idempotentes y reanudables, porque los análisis son largos.
- **Feature-Sliced Design en la web.** Capas `app`, `pages`, `widgets`, `features`, `entities` y `shared`. Cada carpeta se crea cuando hace falta.
- **SOLID, DRY, KISS y YAGNI.** Lo previsto para después tiene su lugar, pero no se implementa antes de tiempo.

### Tokens de diseño

`packages/ui` define los tokens como variables CSS y como objeto TypeScript, y una prueba exige que coincidan. El tema sigue al sistema, y se puede forzar con `data-theme="light"` o `data-theme="dark"` en `<html>`. Las tipografías se sirven con la app, sin pedirlas a terceros. Toda acción usa forma de botón, nunca solo texto subrayado.

Los colores de veredicto (`verdict`) cumplen el contraste AA para texto. `partialFill` es distinto: es el relleno de "respalda en parte" en barras e indicadores, y nunca se usa para texto. En el tema claro su contraste es de 3.6:1 sobre el fondo y de 3.3:1 sobre el panel. Supera el 3:1 recomendado para gráficos, pero no el 4.5:1 que exige el texto. Va acompañado de una etiqueta o un valor, porque el color nunca es la única señal.

## Seguridad y privacidad

Las amenazas y sus medidas están en [security.md](security.md); el uso de las cuentas, en [auth.md](auth.md), y los datos que salen del equipo, en [privacy.md](privacy.md).

Ya implementado:

- **Sesiones propias** con cookie httpOnly, `Secure` y `SameSite=Strict`, token CSRF y contraseñas con Argon2id ([ADR-0011](adr/0011-sesiones-propias.md)). Una prueba recorre todas las rutas y falla si alguna queda abierta sin estar en la lista de públicas.
- **Proyectos privados.** Cada persona ve solo los suyos, también quien administra ([ADR-0019](adr/0019-proyectos-privados-tambien-para-el-administrador.md)).
- **Límites** de peticiones por IP y bloqueo progresivo por cuenta tras intentos fallidos.
- **Cabeceras** en todas las respuestas de la API: CSP que no permite nada, `Cache-Control: no-store` y HSTS cuando la conexión es HTTPS.
- **Validación de archivos subidos**: límite de tamaño, tipo real y protección contra ZIP bombs. La recepción se corta al superar el límite, sin leer el resto.
- **Lectura segura de documentos** ([garantías](extraction.md#garantías-de-seguridad)): el LaTeX nunca se compila, las macros y el contenido externo se ignoran, y el XML con entidades se rechaza.
- **Configuración validada al arrancar.** La API no inicia si falta una variable obligatoria o si una clave es débil. El mensaje nombra la variable y nunca muestra su valor.
- **Logs en JSON** con structlog, sin contenido ni credenciales, y con los [eventos de seguridad](security.md#registro-de-eventos-de-seguridad). Docker Compose rota los de cada contenedor.
- **Sentry apagado por defecto** ([ADR-0013](adr/0013-monitoreo-opcional.md)). Con un DSN, solo envía el tipo de error y dónde ocurrió: sin mensajes, variables, cuerpos de petición, migas, logs ni métricas.
- **Roles de base de datos con lo mínimo.** La app no puede cambiar el esquema, y el rol de solo lectura no ve cuentas, sesiones, enlaces ni configuración ([modelo de datos](data-model.md#roles)).
- **Archivos confinados** a la carpeta de datos, con nombres generados por la app.
- **Puertos en 127.0.0.1.** `BIND_ADDRESS` permite publicar PostgreSQL en la red local. GROBID no tiene autenticación y siempre se queda en el propio equipo.

Previsto:

- **Cabeceras de la app web**, con su propia CSP.
- **Salida a Internet** limitada a una lista de hosts permitidos, comprobada con una prueba automática de no fuga ([ADR-0014](adr/0014-hosts-permitidos-y-prueba-de-no-fuga.md)).
- **Borrado sin residuos** en base de datos, disco y cachés, con verificación posterior.

## Calidad

El CI corre en cada push a `main`: lint, formato, tipos, pruebas con umbral de cobertura del 90 % en el backend y la web, auditoría de dependencias, builds y validación del compose. No despliega nada: los despliegues son manuales.

## Versiones elegidas

Verificadas el 25 de diciembre de 2026 en sus fuentes oficiales.

| Herramienta | Versión | Dónde se fija | Motivo |
|---|---|---|---|
| Node.js | 26.15.1 | `.nvmrc` | LTS activa |
| pnpm | 12.30.1 | `package.json` | Versión estable vigente |
| Python | 3.13.17 | `.python-version` | Compatible con PyTorch 2.16, Transformers 5.27 y Procrastinate 3.12 |
| uv | 0.14.0 | `ci.yml` | Versión estable vigente. En local se acepta desde la 0.13.7 |
| TypeScript | 6.0.3 | `pnpm-workspace.yaml` | `typescript-eslint` todavía no admite la 7 |
| PostgreSQL y pgvector | 16 y 1.0.0 | `infra/docker-compose.yml` | Activa por defecto los recorridos iterativos de HNSW ([ADR-0001](adr/0001-postgresql-y-pgvector.md)) |
| GROBID | 0.9.1, variante `crf` | `infra/docker-compose.yml` | Corre en CPU y pesa cerca de 500 MB |

La variante `full` de GROBID pesa cerca de 15 GB y conviene ejecutarla con GPU. Según su documentación, mejora entre 2 y 4 puntos de F1 en la lectura de referencias, y entre 2 y 5 al identificar el contexto de las citas. Falta comparar las dos con documentos reales.

Las demás dependencias quedan fijadas en `uv.lock` y `pnpm-lock.yaml`. Las imágenes Docker y las acciones de GitHub se fijan además por su hash.

### Licencias de la extracción

| Componente | Licencia | Uso |
|---|---|---|
| GROBID | Apache 2.0 | Servicio aparte. Su imagen incluye pdfalto (GPL 2.0), que Rigor no enlaza ni redistribuye |
| defusedxml | PSF 2.0 | Leer XML sin entidades |
| python-multipart | Apache 2.0 | Recibir formularios con archivos |
| Typst | Apache 2.0 | Solo en desarrollo: compone los PDF del banco de prueba |
