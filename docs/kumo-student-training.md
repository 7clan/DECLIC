# Training the separate DÉCLIC student

## Roles

Kumo is the optional local teacher/proposer. The student is a separate model. DÉCLIC's deterministic or specialist validators are the authority for facts that can be checked mechanically.

The reproducible first student experiment uses HuggingFaceTB/SmolLM2-360M-Instruct (Apache-2.0) as a compact pretrained student base. This is supervised fine-tuning with LoRA, **not training from random initialization**. The training script accepts a local base directory; the GitHub Actions workflow downloads the published base, trains a LoRA adapter and evaluates it against a sealed holdout.

## Current benchmark

The first benchmark is deliberately narrow: simply supported beams with one vertical point load and a full-span UDL. The corpus is synthetic and deterministic. Labels are generated and verified by DÉCLIC's statics oracle, including force and moment equilibrium.

The cloud training run does **not** call Kumo as a teacher because Kumo's local GGUF is not available to the hosted runner. It validates the separate-student training/evaluation path; it does not prove Kumo-generated teaching or diagram understanding.

## Automated run

A push changing the training workflow or scripts starts the run. It creates 240 train, 40 validation and 80 sealed holdout examples, installs the optional ML dependencies, downloads the student base, performs one LoRA epoch, and compares the base model against the fine-tuned adapter on the holdout. The adapter, training report, holdout report and data are uploaded as a workflow artifact.

## Local student workflow

    python -m pip install -r requirements-kumo-training.txt
    python -m scripts.kumo_student_data build --out kumo-student-data
    python -m scripts.train_kumo_student --base .local-models/student-base --data kumo-student-data --out .local-models/kumo-student --epochs 1
    python -m scripts.evaluate_kumo_student --base .local-models/student-base --adapter .local-models/kumo-student/adapter --data kumo-student-data --out kumo-student-results/holdout-report.json

## Kumo worked-lesson collection

The original `--teacher-model` option asks Kumo for numeric answers only. A richer protocol now asks for a worked derivation with named steps, exact formulas, units, assumptions and a natural-language explanation.

    python -m scripts.kumo_teacher_protocol --data kumo-student-data --model PATH_TO_KUMO_GGUF --limit 8

The collector reads **only** `train.jsonl` and writes `teacher-lessons-review.jsonl`. It never opens validation or holdout. The numeric audit independently checks the final reactions and all four intermediate values/formulas. A passing numerical derivation is still marked `pending_human_review`: free-form explanation quality cannot be established by numeric checks alone, so **no proposal is automatically approved for student SFT**.

After expert review, an explicitly approved lesson can be considered for a later training dataset version. The current trainer does not consume the review-only file.

The command expects a local `llama-completion` executable and a compatible GGUF model. It has not yet been run against the actual Kumo model because the local desktop is currently unavailable to this session.

## 3D and broader capability work

The Kumo branch now includes a separately tested source-to-3D audit and repair stack ported in dependency-aware slices from `experiment/structural-3d-refinement`. See [the 3D transfer findings](kumo-3d-transfer-findings.md) and [the generalist architecture](kumo-generalist-architecture.md). Those tests validate schemas, geometry/anchor checks, mechanism compilation, repair, kinematics and browser runtime. They do not yet prove arbitrary source-to-3D generation.

## Acceptance rule

A successful training run is not automatically a successful model. Compare baseline and fine-tuned exact numeric accuracy and JSON validity on the untouched holdout. If fine-tuning does not improve the result, do not deploy the adapter.

The beam benchmark is not evidence of general mathematical ability, natural-language tutoring, structural safety or diagram understanding. Broader domains need independent datasets, specialist validators and separate blind evaluations.

No merge is performed by these workflows. Work remains isolated to `experiment/kumo-trainning-ai`.


## First blind evaluation result — 2026-12-24

Workflow run [51518672747](https://github.com/7clan/DECLIC/actions/runs/51518672747) completed successfully as a pipeline, including adapter upload. The model result itself **failed the acceptance gate**:

- Base model: 0/80 exact numeric passes; 0/80 schema-valid outputs.
- LoRA student: 0/80 exact numeric passes; 0/80 schema-valid outputs.
- Accuracy delta: 0 percentage points.
- The adapter is retained only as an experimental artifact; it is **not approved for deployment**.

Inspection of sampled generations shows the model often emits an older/incompatible `checks` array and incorrect reaction values. Fine-tuning did not produce measurable improvement over the base. The successful GitHub Actions conclusion means the scripts ran and evidence was uploaded; it does not mean the model learned the task.

Next iteration must fix the learning/evaluation design before increasing model scope: align the target schema and inference prompt, strengthen the training signal with explicit statics derivations, and require a measurable improvement on a newly generated sealed holdout. Keep the current holdout sealed; do not tune against it. A new benchmark version must use a fresh seed and preserve a separate untouched test set. The current adapter should not be presented as a capable reasoning model.
