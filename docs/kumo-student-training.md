# Training the separate DÉCLIC student

The optional student is a different model from Kumo. The reproducible first run uses HuggingFaceTB/SmolLM2-360M-Instruct (Apache-2.0) as a compact student base. The fine-tuning script downloads no model itself; it accepts a local base directory. The GitHub Actions workflow downloads the published base, trains a LoRA adapter, and evaluates it against the untouched holdout set.

The first benchmark is narrow: simply supported beams with one vertical point load and a full-span UDL. The corpus is synthetic and deterministic. The labels are generated and verified by DÉCLIC's statics oracle, including force and moment equilibrium. This first cloud run does **not** call Kumo as a teacher because Kumo's local GGUF is not available to the hosted runner. It proves the student training/evaluation path; it does not yet prove Kumo-generated teaching or diagram understanding.

## Automated run

A push changing the training workflow or scripts starts the run. It creates 240 train, 40 validation and 80 sealed holdout examples, installs the optional ML dependencies, downloads the student base, performs one LoRA epoch, and compares the base model against the fine-tuned adapter on the holdout. The adapter, training report, holdout report and data are uploaded as a workflow artifact.

## Local equivalent

    python -m pip install -r requirements-kumo-training.txt
    python -m scripts.kumo_student_data build --out kumo-student-data
    python -m scripts.train_kumo_student --base .local-models/student-base --data kumo-student-data --out .local-models/kumo-student --epochs 1
    python -m scripts.evaluate_kumo_student --base .local-models/student-base --adapter .local-models/kumo-student/adapter --data kumo-student-data --out kumo-student-results/holdout-report.json

Kumo teacher proposals are optional and restricted to training examples. Their proposed numeric outputs are audited against the deterministic oracle; validation and holdout are never shown to Kumo. The training target remains the oracle-verified answer. To use the existing Kumo GGUF, pass --teacher-model and ensure llama-completion and the model file are available locally.

A successful training run is not automatically a successful model. Compare baseline and fine-tuned exact numeric accuracy and JSON validity on the holdout. If fine-tuning does not improve the result, do not deploy the adapter. A small synthetic benchmark is not evidence of general mathematical ability, structural safety, natural-language tutoring, or diagram understanding.

The current local computer connection may be needed for Kumo's GGUF and other local assets. No merge is performed by this workflow.
