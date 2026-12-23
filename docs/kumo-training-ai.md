# Kumo training AI experiment

For the newer PDF, local vision and optional LoRA workflow, see
[Local Kumo PDF lessons](kumo-pdf-studio.md). The results below describe the
original scene benchmark.

This branch adds an optional, local text interpreter to the AI DÉCLIC scene
compiler. It uses [Tomopas/Kumo-1.5B](https://huggingface.co/Tomopas/Kumo-1.5B),
a Python coding model, through the
[Q4_K_M GGUF conversion](https://huggingface.co/mradermacher/Kumo-1.5B-GGUF).
The model proposes scene records. The existing compiler checks geometry and
motion contracts before producing a scene. No generated code is executed.
The application and existing provider settings remain unchanged.

## Run locally

Install a current llama.cpp build with `llama-completion` on PATH, Python 3.10+,
and the existing NumPy and Pydantic dependencies.

```powershell
python -m pip install "numpy>=1.24,<3" "pydantic>=2.8,<3" pytest
New-Item -ItemType Directory -Force .local-models
Invoke-WebRequest -Uri "https://huggingface.co/mradermacher/Kumo-1.5B-GGUF/resolve/7d5f4b961fade5b1fcf2b573443289fc479cf990/Kumo-1.5B.Q4_K_M.gguf" -OutFile ".local-models/Kumo-1.5B.Q4_K_M.gguf"
python -m pytest tests/test_kumo_source.py -q
python -m scripts.kumo_scene_benchmark --model .local-models/Kumo-1.5B.Q4_K_M.gguf
```

Use `--executable PATH` for a custom llama-completion location. Use `--case pivot`,
`--case slider`, `--case rotor` or `--case missing_facts` to select cases. The benchmark
writes `kumo-results/report.json` and accepted scene JSON locally. Model weights
and results are ignored by Git. Inference uses CPU with two threads and may
take several minutes on an older laptop. The download is about 986 MB.

To compile a short text file or text-layer PDF with explicit scene facts, run
the following command. PDF input also requires PyMuPDF. The source limit is
4,000 characters and scanned pages are unsupported.

```powershell
python -m scripts.kumo_compile lesson.txt --model .local-models/Kumo-1.5B.Q4_K_M.gguf --output kumo-results/lesson.json
```

## What the test measures

The three positive cases supply explicit geometry, coordinates, motion and colors
in text. The negative case omits necessary facts. The report compares all
extracted fields to expected values and separately records compiler acceptance.
The adapter normalizes identifier case, names explicitly given in
`root/child ID named Name` phrases, and the unit of explicitly fixed,
zero-amplitude parts before comparison.
The numeric literal check catches some invented numbers, but cannot establish
that each number belongs to the correct part. Exact benchmark comparisons are
therefore important.

Kumo is text-only. This experiment does not interpret diagrams, infer missing
dimensions or establish understanding of arbitrary university PDFs. The
benchmark is a small controlled test, not a measure of scientific accuracy.
Kumo is used with its existing weights. The existing small operator classifier
is trained separately by the benchmark; Kumo is not fine-tuned by this script.

## Local results

The Q4_K_M model ran with two CPU threads on Windows using llama.cpp build 9637.
The downloaded file's SHA-256 was
`4204d6e07cc37b0852e9b892978c48fd0f2a3f635c8b591f78df27148d9ff800`.

| Case | Result | Wall time |
|---|---|---:|
| Pivot | Correct after normalization; compiler accepted | 41.72 s |
| Slider | Correct after normalization; compiler accepted | 43.94 s |
| Rotor | Correct after normalization; compiler accepted | 43.91 s |
| Missing facts | Model proposed an unsupported record; literal check blocked it | 33.95 s |
| Included DÉCLIC PDF | Rejected by literal check, missing source ID | 58.62 s |

The controlled cases were used during adapter development and are not a blind
evaluation. The PDF result is from `data/demo_rdm2.pdf`, a mechanics exercise
document. These results do not demonstrate general PDF interpretation or
diagram understanding. The model was not fine-tuned. Detailed records are in
`docs/kumo-benchmark-results.json` and `docs/kumo-demo-pdf-result.json`.
