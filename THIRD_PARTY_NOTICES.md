# Third-party notices

Kiroku's proprietary license covers its original code and assets only. Dependencies are installed separately and model weights are downloaded from their publishers; their license files and notices remain authoritative.

| Component | Upstream | License |
| --- | --- | --- |
| Whisper / large-v3 | https://github.com/openai/whisper | MIT |
| MLX Whisper | https://github.com/ml-explore/mlx-examples/tree/main/whisper | MIT |
| MLX model conversion | https://huggingface.co/mlx-community/whisper-large-v3-mlx | MIT (model card) |
| faster-whisper | https://github.com/SYSTRAN/faster-whisper | MIT |
| FastAPI | https://github.com/fastapi/fastapi | MIT |
| Uvicorn | https://github.com/encode/uvicorn | BSD-3-Clause |
| Hugging Face Hub | https://github.com/huggingface/huggingface_hub | Apache-2.0 |
| FFmpeg, installed separately | https://ffmpeg.org/legal.html | LGPL/GPL depending on build |

This is a navigation aid, not an exhaustive transitive dependency inventory. Preserve upstream notices if packaging dependencies or weights into a future application. FFmpeg is invoked as an external executable and is not bundled. No Linear proprietary font assets are bundled; system font fallbacks are used. The frontend reference document was supplied by the user. Brand mark and README banner are original SVG geometry.
