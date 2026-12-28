# Glosario

Equivalencias entre los términos del dominio en español y los identificadores en inglés que usa el código. La convención completa está en la [arquitectura](architecture.md#convención-de-nombres).

La base de datos usa los nombres tal como aparecen aquí. En Python, las clases pasan a `PascalCase` (`source_text` es `SourceText`). En TypeScript, las propiedades pasan a `camelCase` (`partially_supports` es `partiallySupports`).

## Entidades

| Español | Inglés | Qué es |
|---|---|---|
| usuario | `user_account` | Persona con acceso a la instalación. Se evita `user` porque es palabra reservada en PostgreSQL |
| identidad_externa | `external_identity` | Vínculo con una cuenta de Google o GitHub |
| invitacion | `invitation` | Enlace de un solo uso para crear una cuenta |
| sesion | `session` | Sesión iniciada |
| restablecimiento_contrasena | `password_reset` | Enlace de un solo uso para elegir otra contraseña |
| limite_acceso | `login_throttle` | Intentos fallidos de un correo y su bloqueo |
| proveedor_oauth | `oauth_provider` | Proveedor de inicio de sesión externo |
| proyecto | `project` | Agrupa las versiones de un mismo documento |
| version_documento | `document_version` | Cada versión subida de un documento |
| archivo_referencias | `reference_file` | Archivo de un gestor bibliográfico |
| referencia | `reference` | Entrada de la bibliografía |
| resolucion_referencia | `reference_resolution` | Resultado de buscar una referencia en fuentes abiertas |
| archivo_compartido | `shared_file` | Fuente de acceso abierto reutilizada entre proyectos |
| texto_fuente | `source_text` | Mejor texto disponible de una referencia |
| fragmento | `passage` | Trozo de un texto fuente, con página y posición |
| cita | `citation` | Lugar del documento donde se cita una fuente |
| cita_referencia | `citation_reference` | Relación entre citas y referencias |
| afirmacion | `claim` | Idea que se verifica por separado |
| decision | `verdict` | Resultado de contrastar una afirmación con una referencia |
| decision_conjunta | `combined_verdict` | Veredicto de una cita con varias referencias |
| verificacion_especial | `special_check` | Comprobación de citas textuales o cifras |
| traza_decision | `verdict_trace` | Registro de cómo se llegó a un veredicto |
| revision_usuario | `user_review` | Valoración de un resultado hecha por una persona |
| trabajo_analisis | `analysis_job` | Trabajo de la cola |
| cache_externa | `external_cache` | Respuestas guardadas de fuentes abiertas |
| modelo_version | `model_version` | Versión exacta de un modelo |
| configuracion | `setting` | Preferencia de la instalación |
| conjunto_eval | `eval_dataset` | Conjunto de datos de evaluación |
| ejemplo_eval | `eval_example` | Ejemplo anotado de un conjunto |
| corrida_eval | `eval_run` | Ejecución de una evaluación |
| documento_prueba | `test_document` | Documento sintético con errores conocidos |

El esquema `eval` conserva su nombre.

## Veredictos

Campo `etiqueta` → `label`, en `verdict` y `combined_verdict`. Usan los mismos valores `etiqueta_corregida` → `corrected_label`, en `user_review`, y `etiqueta_correcta` → `expected_label`, en `eval_example`.

| Español | Inglés |
|---|---|
| respalda | `supports` |
| respalda_en_parte | `partially_supports` |
| no_respalda | `does_not_support` |
| contradice | `contradicts` |
| sin_conclusion | `inconclusive` |

La [guía de anotación](../ml/datasets/guia-anotacion.md) define cada una y usa los nombres en español.

## Campos de estado y enumeraciones

Los valores que no cambian entre idiomas aparecen iguales en las dos columnas.

### Usuarios y acceso

| Entidad y campo | Español | Inglés |
|---|---|---|
| `user_account`: rol → `role` | admin | `admin` |
| | miembro | `member` |
| `external_identity`: proveedor → `provider` | google | `google` |
| | github | `github` |
| `user_account`: desactivada_en → `disabled_at` | fecha, o vacío si está activa | fecha |
| `invitation`: estado, calculado | pendiente | `pending` |
| | usada | `used` |
| | revocada | `revoked` |
| | vencida | `expired` |
| `invitation`: revocada_en → `revoked_at` | fecha, o vacío | fecha |
| `session`: ultima_actividad → `last_seen_at` | fecha | fecha |

### Proyectos y documentos

| Entidad y campo | Español | Inglés |
|---|---|---|
| `project`: estado → `status` | activo | `active` |
| | borrando | `deleting` |
| `document_version`: formato → `format` | pdf | `pdf` |
| | docx | `docx` |
| | latex | `latex` |
| `document_version`: nivel_analisis → `analysis_level` | basico | `basic` |
| | estandar | `standard` |
| | completo | `full` |
| `document_version`: estado → `status` | subido | `uploaded` |
| | extraido | `extracted` |
| | confirmado | `confirmed` |
| | analizando | `analyzing` |
| | terminado | `completed` |
| | error | `failed` |
| `document_version`: ruta_texto_extraido → `extracted_text_path` | ruta, o vacío | ruta |
| `document_version`: avisos_extraccion → `extraction_warnings` | inclusion_fuera_del_proyecto | `include_outside_project` |
| | inclusion_no_encontrada | `include_not_found` |
| | inclusion_en_ciclo | `include_loop` |
| | comandos_propios_ignorados | `custom_commands_ignored` |
| | contenido_externo_ignorado | `external_content_ignored` |
| | macros_ignoradas | `macros_ignored` |
| | bibliografia_no_encontrada | `bibliography_not_found` |
| `reference_file`: origen → `source` | bibtex | `bibtex` |
| | ris | `ris` |
| | csl_json | `csl_json` |
| | zotero | `zotero` |
| | docx_incrustado | `docx_embedded` |

### Bibliografía

| Entidad y campo | Español | Inglés |
|---|---|---|
| `reference`: origen_datos → `data_source` | documento | `document` |
| | gestor | `reference_manager` |
| | zotero | `zotero` |
| | usuario | `user` |
| `reference`: posicion → `position` | desde 1 | número |
| `reference`, `citation`: corregida_en → `corrected_at` | fecha, o vacío | fecha |
| `reference`, `citation`: descartada_en → `dismissed_at` | fecha, o vacío | fecha |
| `reference`: tipo → `type` | articulo | `article` |
| | libro | `book` |
| | capitulo | `chapter` |
| | tesis | `thesis` |
| | reporte | `report` |
| | web | `web` |
| | dataset | `dataset` |
| | software | `software` |
| | otro | `other` |
| `reference_resolution`: estado → `status` | encontrada | `found` |
| | datos_distintos | `mismatched` |
| | no_encontrada | `not_found` |
| | no_verificable | `unverifiable` |
| `reference_resolution`: proveedor → `provider` | crossref | `crossref` |
| | openalex | `openalex` |
| | arxiv | `arxiv` |
| | semantic_scholar | `semantic_scholar` |
| | openlibrary | `openlibrary` |
| `reference_resolution`: estado_retraccion → `retraction_status` | ninguna | `none` |
| | retirada | `retracted` |
| | con_correccion | `corrected` |
| | expresion_de_preocupacion | `expression_of_concern` |
| `source_text`: nivel → `level` | texto_completo | `full_text` |
| | resumen | `abstract` |
| | ninguno | `none` |
| `source_text`: origen → `source` | pdf_usuario | `user_pdf` |
| | zotero | `zotero` |
| | acceso_abierto | `open_access` |
| | gestor | `reference_manager` |
| | api_resumen | `api_abstract` |

### Citas y veredictos

| Entidad y campo | Español | Inglés |
|---|---|---|
| `citation`: estilo → `style` | autor_anio | `author_year` |
| | numerico | `numeric` |
| | superindice | `superscript` |
| | latex | `latex` |
| | nota_pie | `footnote` |
| `citation`: es_textual → `is_quotation` | sí o no | booleano |
| `citation`: claves_sin_referencia → `missing_keys` | lista | lista |
| `citation_reference`: confianza → `confidence` | de 0 a 1 | número |
| `citation_reference`: origen → `origin` | extraccion | `extraction` |
| | usuario | `user` |
| `verdict`: seguridad → `confidence` | de 0 a 1 | número |
| `verdict`: nivel_evidencia → `evidence_level` | los de `source_text` | los de `source_text` |
| `special_check`: tipo → `type` | cita_textual | `quotation` |
| | cifra | `figure` |
| `special_check`: resultado → `result` | coincide | `match` |
| | no_coincide | `mismatch` |
| | no_encontrado | `not_found` |
| `user_review`: objetivo_tipo → `target_type` | decision | `verdict` |
| | resolucion_referencia | `reference_resolution` |
| | cita | `citation` |
| `user_review`: estado → `status` | correcto | `correct` |
| | incorrecto | `incorrect` |
| | ya_corregido | `already_fixed` |
| `user_review`: permite_entrenamiento → `allows_training` | sí o no | booleano |

### Operación

| Entidad y campo | Español | Inglés |
|---|---|---|
| `analysis_job`: tipo → `type` | extraccion | `extraction` |
| | resolucion | `resolution` |
| | obtencion_fuentes | `source_retrieval` |
| | verificacion | `verification` |
| | exportacion | `export` |
| `analysis_job`: estado → `status` | en_cola | `queued` |
| | en_proceso | `running` |
| | terminado | `completed` |
| | error | `failed` |
| | cancelado | `cancelled` |
| `analysis_job`: progreso → `progress` | de 0 a 100 | número |
| `analysis_job`: punto_control → `checkpoint` | datos para reanudar | JSON |
| `model_version`: tipo → `type` | verificador | `verifier` |
| | embeddings | `embeddings` |
| | reordenador | `reranker` |
| | llm | `llm` |
| `model_version`: activo → `is_active` | sí o no | booleano |

## Roles de la base de datos

| Español | Inglés |
|---|---|
| rigor_migraciones | `rigor_migrations` |
| rigor_app | `rigor_app` |
| rigor_lectura | `rigor_readonly` |
