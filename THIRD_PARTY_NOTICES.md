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

This is a navigation aid, not an exhaustive transitive dependency inventory. Preserve upstream notices if packaging dependencies or weights into a future application. FFmpeg is invoked as an external executable and is not bundled. No proprietary Charlie or Linear fonts are bundled. Plus Jakarta Sans is self-hosted under SIL OFL 1.1; its complete license is retained in `kiroku/web/fonts/OFL.txt`. The frontend reference document was supplied by the user. The active owl logo is the selected generated candidate A1; its provenance is preserved in docs/logo-candidates. Legacy vector marks and the old banner are original project geometry.

| Additional bundled reference / asset | Source | License / notice |
| --- | --- | --- |
| Plus Jakarta Sans variable fonts | https://github.com/google/fonts/tree/main/ofl/plusjakartasans | SIL Open Font License 1.1; bundled OFL.txt |
| Loom design analysis supplied by the user | https://getdesign.md/design-md/loom | getdesign.md License; original attribution and license links preserved in docs/design-loom-reference.md. Third-party analysis, not affiliated with Loom. |
