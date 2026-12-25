# Entrenamiento

Scripts de ajuste del cross-encoder de verificación, a partir de `mDeBERTa-v3-base-xnli-multilingual-nli-2mil7`. El modelo no admite FP16, así que se entrena en bf16 o fp32. Aquí van también la calibración de la seguridad y el umbral de abstención.
