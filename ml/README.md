# ML de Rigor

Entrenamiento, evaluación e interpretabilidad del modelo de verificación. No es un servicio: los scripts corren en un equipo con GPU, y `backend/` solo usa los pesos resultantes.

| Carpeta | Contenido |
|---|---|
| [`training/`](training/README.md) | Ajuste del modelo de verificación |
| [`evaluation/`](evaluation/README.md) | Métricas, líneas base y reportes |
| [`interpretability/`](interpretability/README.md) | Hooks, lente de logits y gradientes integrados |
| [`datasets/`](datasets/README.md) | Scripts que construyen los conjuntos de datos, y el banco que mide la extracción |

Los conjuntos de datos y los pesos no se versionan. Estas carpetas no tienen `__init__.py` a propósito: un paquete local llamado `datasets` ocultaría la biblioteca de Hugging Face del mismo nombre.
