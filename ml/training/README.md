# Training

Fine-tuning scripts for the verification cross-encoder, starting from
`mDeBERTa-v3-base-xnli-multilingual-nli-2mil7`. The model does not support FP16, so it trains in
bf16 or fp32. Confidence calibration and the abstention threshold also live here.
