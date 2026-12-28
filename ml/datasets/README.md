# Conjuntos de datos

Scripts que construyen los conjuntos de entrenamiento y evaluación: el conjunto en español anotado a mano, SciFact (afirmaciones y anotaciones con licencia CC BY 4.0, resúmenes con ODC-By 1.0) y el banco de documentos de prueba. Solo se versionan los scripts, no los datos.

La [guía de anotación](guia-anotacion.md) define las etiquetas del conjunto en español, los casos difíciles y el control de calidad.

## Banco de extracción

`extraction_bank/` comprueba la [extracción](../../docs/extraction.md) con documentos cuyas citas se conocen de antemano. A partir de una sola descripción genera el mismo documento en cuatro variantes, cada una con su archivo de respuestas:

| Variante | Archivo |
|---|---|
| DOCX sin citas incrustadas | `nombre.docx` |
| DOCX con citas de Zotero | `nombre-zotero.docx` |
| LaTeX con `.bib` | `nombre.zip` |
| PDF | `nombre.pdf` |

Los documentos actuales:

| Documento | Idioma | Qué ejercita |
|---|---|---|
| `es-autor-anio` | Español | Autor y año, letras `2010a` y `2010b`, citas textuales, una nota al pie y una cita sin referencia |
| `en-numeric` | Inglés | Números, rangos, citas múltiples y un intervalo `[0, 1]` que no es una cita |
| `es-varias-claves` | Español | Varias claves en un `\cite`; superíndices en los demás formatos |

El texto es inventado. Las referencias, en `extraction_bank/references.json`, son artículos reales de acceso abierto, y las citas textuales reproducen una frase breve de ellos.

### Uso

`uv sync` instala todo lo necesario, incluido [Typst](https://typst.app), que compone los PDF. Es una dependencia de desarrollo: la app nunca genera ni compila documentos.

```bash
uv run --directory ml/datasets python -m extraction_bank generate
uv run --directory ml/datasets python -m extraction_bank evaluate
uv run --directory ml/datasets python -m extraction_bank evaluate --grobid-url http://127.0.0.1:8070
```

`generate` escribe los archivos en `ml/datasets/data/extraction-bank`, que no se versiona. `evaluate` genera los documentos en memoria, los extrae y los compara con sus respuestas. Los PDF necesitan [GROBID en marcha](../../README.md#lectura-de-pdf).

### Resultados

Precisión y exhaustividad con GROBID 0.9.1 `crf`, sumando los tres documentos:

| Formato | Citas | Referencias | Enlaces | Citas textuales |
|---|---|---|---|---|
| DOCX | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| DOCX con Zotero | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| LaTeX | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| PDF | 1.00 / 0.97 | 1.00 / 1.00 | 1.00 / 0.98 | 1.00 / 1.00 |

En el PDF falta la cita de una nota al pie que GROBID no devuelve.

Estas cifras comprueban que lo previsto funciona; no estiman la calidad con documentos reales. Son 29 citas en textos limpios, y las reglas se ajustaron con estos mismos documentos.

### Añadir un documento

Crear un `.toml` en `extraction_bank/documents`, con `title`, `language`, `abstract`, `style` (`author_year`, `numeric` o `superscript`), la lista `references` y sus secciones. Dentro de los párrafos:

| Se escribe | Resultado |
|---|---|
| `[@clave]`, `[@a; @b]`, `[@clave, p. 15]` | Una cita entre paréntesis, corchetes o en superíndice, según el estilo |
| `@clave` | Una cita que forma parte de la frase |
| `@clave [12]` | Lo mismo, con página |
| `<q work="clave">texto</q>` | Una cita textual de esa obra |
| `<note>texto</note>` | Una nota al pie |

`[suffixes]` asigna las letras de las obras del mismo autor y año, y `[[unlisted]]` define las que se citan sin estar en la bibliografía. Las demás obras se añaden a `references.json` en formato CSL-JSON.
