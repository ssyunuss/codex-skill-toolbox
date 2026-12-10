# Delivery workflows

The toolbox includes 15 recipes that write files and two read-only checks for raster exports and Unity avatar projects. Each [skill guide](../skills/) gives the required inputs, a job example and the command. Search and catalog statistics use only Python's standard library. Install the dependencies for the recipe you choose in a virtual environment.

## Try a two-step delivery

```sh
python -m pip install Pillow
python workflows/run.py delivery-workflow --input examples/page-handoff.json --output proof-delivery
```

Open `proof-delivery/assemble/book.cbz` in a comic reader. The first page is the weaving drawdown and the second is the cut overlay. The inspection step reads the actual archive and checks the page count. Its report is `proof-delivery/inspect/inspection.json`. To run again, choose a new output folder.

## Choose a recipe

| Work | Recipes | Dependencies in addition to Pillow |
| --- | --- | --- |
| Reference and export checks | `reference-render-review`, `raster-output-verification`, `unity-avatar-package-preflight` | None |
| Artwork and publishing | `texture-preserving-photo-retouch`, `masked-artwork-cleanup`, `editable-page-lettering`, `ordered-cbz-export` | Retouch and cleanup use NumPy and OpenCV. Lettering uses fontTools and a TTF or OTF supplied with the job. |
| Page translation and invoices | `translated-comic-page`, `scanned-invoice-row-check` | CPU ONNX Runtime, NumPy, OpenCV and PyYAML for the OCR reader. Comic lettering adds fontTools. PDF invoice inputs use PyMuPDF and XLSX output uses openpyxl. |
| Animation and video | `transparent-animated-webp`, `transparent-overlay-movie`, `prores-4444-overlay`, `video-denoise` | Install FFmpeg and ffprobe on PATH for video. |
| Audio | `wav-loudness-normalization`, `interview-speaker-balance` | FFmpeg and ffprobe. Interview balancing also uses NumPy and SciPy. Automatic speech segmentation uses ONNX Runtime and the Silero VAD model. |
| Font production and handoff | `original-glyph-typeface`, `mixed-delivery-inspection` | For fonts, install `workflows/glyph-runtime-requirements.txt`. Inspection uses PyMuPDF for PDFs and ffprobe for media. |

Provide each OCR model's `inference.onnx` and `inference.yml` in a folder bearing its upstream model name. Point `TOOLBOX_OCR_MODELS` at their common parent, or use `~/.paddlex/official_models/`. The reader checks both files against the expected digests. [Detection model](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_det_onnx/tree/28fe5895c24fd108c19eb3e8479f4ab385fbfc62) · [Recognition model](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/tree/b8f84f0b80c529de40b4fbb3544b84fa7233a513)

For interviews with known turns or isolated tracks, supply them in the job. For automatic detection set `TOOLBOX_VAD_MODEL` to the local `silero_vad.onnx` matching the SHA-256 in `interview_audio.py`. [Silero VAD publisher](https://github.com/snakers4/silero-vad)

Keep input paths relative to the job file. To pass an earlier result to a later step, use `@step-id/filename` as in [the example](../examples/page-handoff.json). The runner builds the delivery in a temporary directory and publishes it to the requested destination when all steps succeed.
