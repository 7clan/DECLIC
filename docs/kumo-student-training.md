# Kumo → verified data → separate local student

## What this adds

This is the next training stage for experiment/kumo-trainning-ai. It separates the roles that were previously mixed together:

1. **Kumo (teacher/proposer):** the existing local GGUF model can propose beam-reaction answers for a small, bounded sample of training prompts.
2. **DÉCLIC's deterministic statics oracle:** independently calculates reactions and checks vertical-force and moment equilibrium. A Kumo proposal is accepted only when all three numeric outputs agree within 0.02. A rejected proposal never becomes a training label.
3. **Student model:** a distinct local Hugging Face causal language model is fine-tuned with LoRA on the verified dataset. The student base is supplied by the operator; it is not Kumo's weights.
4. **Independent evaluation:** the holdout split is not sent to Kumo, used for training, or used for checkpoint selection. It is scored only after training.

The model learns a narrow first capability: return a structured solution for a simply supported beam with one vertical point load and a full-span uniformly distributed load. It is not yet a general engineering tutor or a diagram-understanding model.

## Build the dataset

Run from the repository root. The Kumo teacher is optional; without it, the oracle still builds verified examples. With Kumo configured, only the first eight training prompts are sent to it by default. Validation and holdout prompts are never sent to the teacher.

    python -m scripts.kumo_student_data build --out kumo-student-data --teacher-model .local-models/Kumo-1.5B.Q4_K_M.gguf --teacher-limit 8
    python -m scripts.kumo_student_data validate --data kumo-student-data
    python -m pytest tests/test_kumo_student_data.py -q

Use --teacher-executable PATH if llama-completion is not on PATH. Set --teacher-limit 0 to disable teacher calls. Kumo proposals are recorded as audit metadata; the training completion always comes from the verified oracle, never unverified teacher text.

The default deterministic dataset contains 240 training, 40 validation and 80 untouched holdout cases. Cases vary span, load position, point load, UDL and phrasing. The generator checks that numeric inputs do not repeat across splits. These are synthetic statics examples, not extracted university data.

## Train a separate student

Install the optional ML stack in a separate virtual environment. These packages are deliberately not added to DÉCLIC's web-app requirements.

    python -m pip install -r requirements-kumo-training.txt

Place a compatible causal-language-model checkpoint in a local directory, for example .local-models/student-base. This must be a different model directory from the Kumo teacher. The training and evaluation scripts use local files only; they do not download model weights.

    python -m scripts.train_kumo_student --base .local-models/student-base --teacher-base .local-models/kumo-hf --data kumo-student-data --out .local-models/kumo-student-adapter --epochs 3
    python -m scripts.evaluate_kumo_student --base .local-models/student-base --adapter .local-models/kumo-student-adapter/adapter --data kumo-student-data --out kumo-student-results/holdout.json

Training uses LoRA (rank 8) and masks prompt tokens from the loss. The validation split selects the best checkpoint. The holdout report measures JSON-schema validity and numeric accuracy within 0.02 kN; equilibrium residuals must also be within 0.02. Do not tune against holdout results. Model size, RAM, training time and supported LoRA projection names depend on the locally supplied base model and hardware.

## What is and is not demonstrated

The dataset builder and oracle checks can be tested without downloading a model. The optional Kumo teacher path requires the existing GGUF weights and llama-completion. Student fine-tuning and inference require a separate local HF base model and the optional packages above.

No student adapter is committed or claimed as trained by this change. No GPU/CPU fine-tuning run has been performed here because no separate student base checkpoint is available in the repository or connected runtime. The first-stage data pipeline is validated; actual model training must be run locally with a chosen student base, then its holdout report must be reviewed.

The current vision captioning results remain unreliable. This pipeline does not promote image captions, OCR guesses, or inferred diagram geometry into trusted training labels. Expanding to arbitrary diagrams, other engineering subjects, or natural-language explanations requires a separately curated expert-checked dataset and new blind evaluations.
