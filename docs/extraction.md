# Extracción del documento

Convierte un documento subido en citas, referencias y los enlaces entre ellas. El resultado se revisa y se corrige antes de analizar nada. La decisión de usar GROBID y lectores propios está en el [ADR-0008](adr/0008-extraccion-con-grobid.md).

## Cómo funciona

```mermaid
flowchart LR
    subida[Subida] --> validacion[Validación]
    validacion --> carpeta[(Carpeta del proyecto)]
    validacion --> cola[(Cola cpu)]
    cola --> lector{Lector}
    lector --> docx[DOCX]
    lector --> latex[LaTeX]
    lector --> pdf[PDF con GROBID]
    docx & latex & pdf --> reglas[Citas, referencias y enlaces]
    reglas --> base[(PostgreSQL)]
    base --> revision[Revisión y confirmación]
```

1. La API valida el archivo, lo guarda en la carpeta del proyecto con un nombre generado, crea la versión y encola la extracción.
2. `worker-cpu` lee el archivo con el lector de su formato. Todos devuelven lo mismo: párrafos, referencias y las citas que el propio formato señala.
3. Unas reglas comunes, sin tecnología de por medio, detectan las demás citas y las enlazan con la bibliografía.
4. Se guardan las citas y las referencias en la base, y el texto por párrafos en la carpeta del proyecto.
5. La persona revisa, corrige y confirma.

El código está en `domain/extraction` (reglas), `adapters/documents` (lectores) y `pipeline/extraction.py` (el trabajo).

## Qué se lee de cada formato

### DOCX

- Párrafos, títulos, tablas, notas al pie y notas al final, a partir del XML del archivo.
- **Citas incrustadas de Zotero y Mendeley.** Traen los datos completos de cada obra, así que la referencia es exacta y el enlace no se adivina.
- Sin citas incrustadas, el estilo se detecta en el texto y la bibliografía se busca bajo su título al final del documento.

La página solo se conoce si Word guardó los saltos en el archivo, y es aproximada.

### LaTeX

- Un `.tex` solo, un `.tex` con su `.bib`, o un `.zip` como los de Overleaf.
- `\input` e `\include`, dentro del mismo proyecto.
- `\cite`, las variantes de natbib (`\citep`, `\citet`...) y las de biblatex (`\parencite`, `\textcite`, `\autocite`, `\footcite`...), con varias claves y con página.
- La bibliografía, del `.bib`. Si no hay, del entorno `thebibliography` o del `.bbl`. De un `.bib` solo cuentan las entradas citadas o incluidas con `\nocite`, porque suele tener más de las que usa el documento.
- Una clave citada que no está en la bibliografía queda marcada en la cita.

LaTeX no tiene páginas hasta que se compila, y aquí nunca se compila.

### PDF

Lo lee [GROBID](https://github.com/grobidOrg/grobid), que devuelve el texto, las citas y la bibliografía con su página. Sus enlaces se contrastan con las reglas comunes: si coinciden, la confianza es alta; si solo los propone GROBID, es menor.

GROBID se ejecuta en el propio equipo con la consolidación desactivada: no consulta ningún servicio externo. Si está ocupado, se espera y se repite la petición, hasta cuatro veces. Como máximo recibe dos documentos a la vez de cada worker.

## Citas

| Estilo | Ejemplos |
|---|---|
| Autor y año | `(Moreno, 2021a, p. 15)`, `Moreno et al. (2021)`, `(Moreno, 2021; Soto y Ruiz, 2019)` |
| Numérico | `[3]`, `[1, 4]`, `[3–7]`, que se expande a 3, 4, 5, 6 y 7 |
| Superíndice | `texto.³,⁵` |
| LaTeX | `\cite{moreno2021,soto2019}` |
| Nota al pie | Una cita dentro de una nota. Si la nota solo cita, su frase es la del texto que la llama |

El estilo se decide una vez para todo el documento. Así, `[0, 1]` no se confunde con una cita en un texto que cita por autor y año.

Un fragmento entre comillas junto a una cita se marca como **cita textual**, con su página si la trae. Tiene que medir tres palabras o más, salvo que la cita indique página.

### Confianza de un enlace

| Valor | Cuándo |
|---|---|
| 1 | El documento lo dice: cita incrustada, `\cite` o corrección de una persona |
| 0.95 | Coinciden el número, o los autores y el año, con una sola referencia |
| 0.7 | Falta un dato secundario, como la letra de `2021a`, o solo lo propone GROBID |
| 0.4 | Coincide el primer autor, pero no los demás o no el año exacto |

Si hay varias referencias posibles y nada las distingue, no se elige ninguna: la cita queda sin enlazar y con lo que falta en `missing_keys`.

La confianza de la extracción es el promedio de sus enlaces. Lo que falta cuenta como cero.

## API

Todas las rutas exigen sesión. Un documento ajeno responde igual que uno que no existe.

| Ruta | Para qué |
|---|---|
| `POST /projects/{id}/documents` | Subir un documento: `file`, y opcionales `references` (`.bib`, solo con un `.tex`) y `analysis_level` |
| `GET /projects/{id}/documents`, `GET /documents/{id}` | Consultar las versiones |
| `GET /documents/{id}/extraction` | Estado del trabajo, avisos y totales |
| `POST /documents/{id}/extraction` | Repetir la extracción |
| `GET /documents/{id}/citations`, `GET /documents/{id}/references` | Listas con `limit` (hasta 200), `offset` y `dismissed` |
| `PUT` y `DELETE /documents/{id}/citations/{id}/references/{id}` | Enlazar y desenlazar. `missing_key` indica qué clave pendiente cubre el enlace |
| `POST /documents/{id}/references`, `PUT /documents/{id}/references/{id}` | Añadir y editar una referencia |
| `PUT` y `DELETE` en `.../citations/{id}/dismissal` y `.../references/{id}/dismissal` | Descartar una detección falsa y deshacerlo |
| `POST /documents/{id}/confirmation` | Confirmar lo extraído |

**Las correcciones no se pierden.** Lo que una persona añade, edita, enlaza o descarta queda marcado como suyo, y otra extracción no lo cambia ([ADR-0020](adr/0020-las-correcciones-sobreviven-a-otra-extraccion.md)). Corregir un documento ya confirmado lo devuelve al estado `extracted`, y hay que confirmarlo otra vez.

### Avisos

`warnings` dice qué no se siguió o no se encontró, sin citar el documento:

| Aviso | Significado |
|---|---|
| `include_outside_project` | Un `\input` apuntaba fuera del proyecto |
| `include_not_found` | Falta un archivo que el documento incluye |
| `include_loop` | Unos archivos se incluyen entre sí, o con demasiada profundidad |
| `custom_commands_ignored` | El texto usa comandos definidos por su autor, que no se expanden |
| `external_content_ignored` | El DOCX enlaza contenido externo, que no se abre |
| `macros_ignored` | El DOCX lleva macros, que no se leen |
| `bibliography_not_found` | No se encontró la bibliografía |

### Fallos

| Código | Causa | Se reintenta |
|---|---|---|
| `unreadable` | Archivo dañado o de un formato no admitido | No |
| `too_complex` | Supera algún límite de tamaño o complejidad | No |
| `no_text` | No contiene texto, como un PDF escaneado | No |
| `service_busy`, `service_timeout`, `service_unavailable` | GROBID está ocupado, tarda demasiado o no responde | Sí |

## Garantías de seguridad

- **Nada se ejecuta.** El LaTeX se lee como texto: no se compila, no se expanden macros propias y `\write18` no tiene efecto. Del DOCX solo se abre el XML; las macros se ignoran.
- **Nada se sigue hacia fuera.** Un `\input` con ruta absoluta, o que salga del proyecto con `../`, se rechaza. Los archivos se buscan solo entre los subidos, nunca en el disco. Las relaciones externas de un DOCX no se abren.
- **XML sin entidades.** Se rechaza cualquier DTD, tanto en el DOCX como en la respuesta de GROBID.
- **El PDF no sale del equipo ni de la red privada.** `GROBID_URL` solo admite direcciones locales o privadas, y la petición no usa proxies del entorno. GROBID recibe el archivo sin su nombre original.
- **El texto no llega a los registros.** Los errores guardan un código, y el punto de control del trabajo, solo cantidades.
- **Todo tiene un tope**, para que un archivo hostil no ocupe el worker sin fin:

| Límite | Valor |
|---|---|
| Citas y referencias por documento | 10 000 y 5 000 |
| Longitud de un párrafo | 100 000 caracteres |
| Código LaTeX, ya reunido | 20 MiB |
| Archivos incluidos y profundidad | 1 000 y 10 |
| Cada parte de un DOCX, y la respuesta de GROBID | 40 MiB |
| Espera a GROBID por PDF | 300 segundos (`GROBID_TIMEOUT_SECONDS`) |

## Límites conocidos

- **PDF escaneados.** No tienen texto y no se leen.
- **Notas al pie en PDF.** GROBID omite algunas, y con ellas sus citas.
- **Resumen en PDF.** Si el documento no tiene, GROBID puede tomar como resumen el comienzo del texto.
- **Marcas en PDF.** GROBID puede escribir `[2–5]` como `[2][3][4][5]`, o un superíndice como un número normal.
- **Zotero como marcadores.** Se leen las citas guardadas como campos, la opción normal de Zotero en Word. Las guardadas como marcadores se tratan como texto.
- **Word.** No se leen los cuadros de texto ni lo eliminado con el control de cambios.
- **BibTeX.** Los datos heredados con `crossref` no se completan.
- **Comillas simples.** No marcan una cita textual, porque se confunden con apóstrofos.
- **Dos estilos en un documento.** Solo se detecta el principal.

## Cómo se mide

El [banco de documentos de prueba](../ml/datasets/README.md#banco-de-extracción) genera el mismo contenido en cada formato, junto con las respuestas correctas, y mide precisión y exhaustividad.
