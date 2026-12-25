# Rigor ML

Training, evaluation and interpretability of the verification model. This is not a service: the
scripts run on the GPU machine, and only the resulting weights are used by `backend/`.

| Folder | Contents |
|---|---|
| [`training/`](training/README.md) | Fine-tuning of the verification model |
| [`evaluation/`](evaluation/README.md) | Metrics, baselines and reports |
| [`interpretability/`](interpretability/README.md) | Hooks, logit lens and integrated gradients |
| [`datasets/`](datasets/README.md) | Scripts that build the datasets |

Datasets and weights are never committed. These folders have no `__init__.py` on purpose: a local
`datasets` package would shadow the Hugging Face library of the same name.
