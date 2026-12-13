---
title: flux-image-worker
emoji: 🖼️
colorFrom: blue
colorTo: purple
sdk: gradio
sdk_version: 6.31.0
app_file: app.py
pinned: false
private: true
---

Private FLUX.1-schnell worker for the SignalForge Shorts pipeline.
Generates generic 9:16 B-roll images via `generate_image(prompt, size, seed)`.
Requires secrets `HF_MODEL_TOKEN` (model access) and `ENABLE_GENERATION=1`,
plus ZeroGPU hardware (`SPACES_ZERO_GPU=1`).
