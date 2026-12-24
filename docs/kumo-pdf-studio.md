# Local Kumo PDF lessons

This experiment turns an explicit, supported beam example in a PDF into a
three-step interactive Studio lesson. It also provides local visual observations
and an optional Kumo source selector. All processing runs on the DÉCLIC server.
Run the server on your laptop to keep the document on your laptop.

![Illustrative beam and reactions](kumo-beam-preview.svg)

The [animated lesson](kumo-frames/lesson.gif) and its
[loads](kumo-frames/frame-1.png), [equilibrium](kumo-frames/frame-2.png) and
[result](kumo-frames/frame-3.png) frames use the same geometry as Studio.
They are illustrative projections generated with the command below.

```powershell
python -m scripts.kumo_render_frames data/demo_rdm2.pdf --page 3 --out docs/kumo-frames
```

## What works

The compiler looks for explicit `L`, `a`, `P` and `q` values in metres, kN
and kN/m, or a supported English sentence describing the same inputs. It
requires nearby simply supported and full-span loading evidence and rejects
conflicting values or multiple configurations unless a page is selected.
PDF uploads support up to 300 pages and 12 MB. The calculation assumes a simply supported beam, a vertical
point load at distance `a` from A, and a uniform load over the full span.
Confirm these assumptions against the source before relying on the lesson.
The beam cross-section and arrow sizes are illustrative.

The deterministic statics engine checks force and moment balance. Kumo can
select IDs from extracted source facts. Its output is advisory and cannot
change the values or equations. This is an educational prototype, not a
structural design tool or scientific certification.

PyMuPDF observes native PDF paths and text. OpenCV observes raster lines and
contours. Optional RapidOCR reads text on image-containing pages. Optional
SmolVLM describes the rendered page locally. These
observations do not identify physical components or establish dimensions.
The model's caption is unverified and never supplies numerical inputs. It
appears only in the detailed observations.
Scanned text is not automatically promoted to trusted numerical input.
Arbitrary diagrams, partial distributed loads, ambiguous notation, handwritten
equations and general subject matter still require review.

## Run Studio locally

From the repository folder in PowerShell, after installing the normal project
requirements and building the 3D renderer

```powershell
python -m pip install -r requirements.txt
Set-Location frontend3d
npm install
npm run build
Set-Location ..
$env:DECLIC_ENABLE_KUMO = "1"
$env:DECLIC_KUMO_GGUF = (Resolve-Path .local-models/Kumo-1.5B.Q4_K_M.gguf).Path
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Install `llama-completion` from llama.cpp on PATH for GGUF selection. The
[Kumo GGUF](https://huggingface.co/mradermacher/Kumo-1.5B-GGUF) is optional.
Without it the bounded compiler still works and reports that no model was
configured. Select an owned PDF in Studio, choose a page if needed, and press
**Kumo · Local PDF lesson**. The source preview shows observed page geometry.
Use the Studio controls to advance through the generated 3D steps.

For optional local OCR

```powershell
python -m pip install -r requirements-kumo-ocr.txt
$env:DECLIC_RAPIDOCR = "1"
```

Restart the server after changing environment variables. OCR model files are
included with the RapidOCR package. Processing may be slow on a CPU.

For optional semantic image observations, install a llama.cpp build with
`llama-mtmd-cli` and download both files from the
[official SmolVLM GGUF repository](https://huggingface.co/ggml-org/SmolVLM-500M-Instruct-GGUF)
at revision `72e986006ef53e37cdd3f6d4241c90b0f01df376`.
Set both paths before starting the server

```powershell
$env:DECLIC_VLM_MODEL = (Resolve-Path .local-models/smolvlm/SmolVLM-500M-Instruct-Q8_0.gguf).Path
$env:DECLIC_VLM_MMPROJ = (Resolve-Path .local-models/smolvlm/mmproj-SmolVLM-500M-Instruct-Q8_0.gguf).Path
```

The model and projector SHA-256 hashes are
`9d4612de6a42214499e301494a3ecc2be0abdd9de44e663bda63f1152fad1bf4` and
`d1eb8b6b23979205fdf63703ed10f788131a3f812c7b1f72e0119d5d81295150`.
Both are required. Vision adds CPU latency and may misdescribe diagrams.
The implementation crops nearby vector paths when possible and otherwise
uses the full page.

## Benchmarks

```powershell
python -m scripts.kumo_pdf_benchmark data/demo_rdm2.pdf --model .local-models/Kumo-1.5B.Q4_K_M.gguf --expect-ra 17 --expect-rb 11
python -m scripts.kumo_beam_preview data/demo_rdm2.pdf --out docs/kumo-beam-preview.svg
python -m pytest tests/test_kumo_source.py tests/test_kumo_lessons.py tests/test_kumo_pdf.py tests/test_kumo_selection.py tests/test_kumo_studio.py -q
```

The [demonstration report](kumo-demo-report.json) records page 3 of the
included synthetic DÉCLIC PDF. The expected reactions were 17 kN and 11 kN.
The [independent textbook report](kumo-university-report.json) records page 74
of [Karpagam Academy's Strength of Materials](https://kahedu.edu.in/naac/C-3/Additional%20documents/E-content/2452.pdf).
The 251-page source was compiled with Kumo configured. Its expected reactions
were 41.25 kN at A and 39.75 kN at C. The page was selected explicitly.
The [independent MIT lecture report](kumo-mit-ocr-report.json) records a
scanned page from [MIT OpenCourseWare lecture 2](https://ocw.mit.edu/courses/2-001-mechanics-materials-i-fall-2006/f96972216152bcaf4f1c9b606b81a483_lec2.pdf).
Local OCR ran, and the compiler returned `needs_review`. The independent PDF
is not included in this repository. The report includes its SHA-256.
The [initial MIT report](kumo-mit-report.json) was run without RapidOCR.
The [demo vision report](kumo-demo-vision-report.json) and
[MIT vision report](kumo-mit-vision-report.json) record local SmolVLM runs.
The demo caption described extra triangles and 12 equal segments that the
source diagram does not show. The MIT caption produced a sequence of numbers.
These results do not demonstrate reliable diagram understanding.

## Optional local LoRA experiment

The training script freezes the base model and trains rank-4 adapters on the
last attention layer's query and value projections. It uses eight synthetic
training examples and two held-out examples of source-line selection. It
reports teacher-forced loss, which does not measure PDF understanding.
The base weights are [Tomopas/Kumo-1.5B](https://huggingface.co/Tomopas/Kumo-1.5B)
at revision `bf98107b71fa09542607fb5ba352dcb1f906b624`.

Install PyTorch, Transformers and safetensors in a separate environment, then
download the pinned base into `.local-models/kumo-hf`. Training uses CPU
BF16 and can require several GB of memory and substantial time.

```powershell
python -m pip install torch transformers safetensors
python -m pip install huggingface_hub
hf download Tomopas/Kumo-1.5B --revision bf98107b71fa09542607fb5ba352dcb1f906b624 --local-dir .local-models/kumo-hf
python -m scripts.train_kumo_lora --base .local-models/kumo-hf --out .local-models/kumo-lora --steps 1
```

To use a trained adapter in Studio, set both variables before starting the server

```powershell
$env:DECLIC_KUMO_HF_BASE = (Resolve-Path .local-models/kumo-hf).Path
$env:DECLIC_KUMO_LORA = (Resolve-Path models/kumo-beam-lora/adapter.safetensors).Path
```

This launches an isolated Transformers process per request and can be much
slower and more memory-intensive than GGUF inference. The adapter is specific
to the pinned base. Model weights and local training outputs are ignored by Git.
The [included adapter](../models/kumo-beam-lora/adapter.safetensors) was trained
for one step. The [training report](../models/kumo-beam-lora/training-report.json)
records held-out loss of 0.6521 before and 0.6367 after training. The run took
about 931 seconds on the local CPU. The adapter SHA-256 is
`429d4b29f749711884f5aa4670cfd96a77ad188e721668b96ca8d00a52fb55e9`.
The base model is Apache-2.0 licensed. These synthetic results do not establish
general PDF understanding.
The [held-out generation test](kumo-lora-heldout-report.json) selected IDs
1 and 4, while the expected IDs were 1, 3, 4 and 5. The saved adapter therefore
failed this exact-match test despite the lower teacher-forced loss.

```powershell
python -m scripts.kumo_lora_benchmark --base .local-models/kumo-hf --adapter models/kumo-beam-lora/adapter.safetensors --out kumo-results/lora-heldout.json
```


## Separate student training

The earlier Kumo LoRA experiment fine-tuned Kumo itself and did not pass its held-out generation check. The new pipeline keeps Kumo as an optional teacher/proposer and trains a distinct local student model on oracle-verified examples. See [Kumo student training](kumo-student-training.md) for the workflow and limitations.
