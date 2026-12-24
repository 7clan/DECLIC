"""Fine-tune a DISTINCT local student model with verified beam lessons."""
from __future__ import annotations
import argparse, json, os
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", type=Path, required=True, help="Local HF student base; must not be Kumo")
    p.add_argument("--teacher-base", type=Path, help="Optional local Kumo path used to prevent training the wrong model")
    p.add_argument("--data", type=Path, default=Path("kumo-student-data"))
    p.add_argument("--out", type=Path, default=Path(".local-models/kumo-student-adapter"))
    p.add_argument("--epochs", type=float, default=1)
    p.add_argument("--max-length", type=int, default=512)
    args = p.parse_args()
    if not args.base.is_dir(): raise SystemExit(f"Local base model directory not found: {args.base}")
    teacher_base = args.teacher_base or (Path(os.environ["DECLIC_KUMO_HF_BASE"]) if os.getenv("DECLIC_KUMO_HF_BASE") else None)
    if teacher_base and args.base.resolve() == teacher_base.resolve():
        raise SystemExit("Refusing to fine-tune Kumo: --base must be a separate student model")
    if args.max_length < 256: raise SystemExit("--max-length must be at least 256")
    from datasets import Dataset
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer, DataCollatorForSeq2Seq, Trainer, TrainingArguments
    from scripts.kumo_student_data import read_split, validate
    validate(args.data)
    tokenizer = AutoTokenizer.from_pretrained(args.base, local_files_only=True)
    if tokenizer.pad_token is None: tokenizer.pad_token = tokenizer.eos_token
    if not getattr(tokenizer, "chat_template", None):
        raise SystemExit("Student tokenizer must provide a chat template for instruction tuning")
    model = AutoModelForCausalLM.from_pretrained(args.base, local_files_only=True)
    model.config.use_cache = False
    available = {name.rsplit(".", 1)[-1] for name, module in model.named_modules()
                 if module.__class__.__name__ == "Linear"}
    targets = [name for name in ("q_proj", "v_proj", "k_proj", "o_proj") if name in available]
    if not targets: raise SystemExit("Could not identify supported attention projection modules for LoRA")
    model = get_peft_model(model, LoraConfig(task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16,
                            lora_dropout=.05, target_modules=targets, bias="none"))
    # LoRA freezes the base embeddings. Reentrant checkpointing then has no grad-bearing
    # input and can fail with: "element 0 of tensors does not require grad".
    # Explicitly enable embedding-output gradients; use_reentrant=False below is a second guard.
    if not hasattr(model, "enable_input_require_grads"):
        raise RuntimeError("PEFT model cannot enable input gradients required for checkpoint-safe LoRA")
    model.enable_input_require_grads()
    trainable = [(name, param) for name, param in model.named_parameters() if param.requires_grad]
    if not trainable or not any("lora_" in name for name, _ in trainable):
        raise RuntimeError("LoRA setup produced no trainable adapter parameters")

    def encode(row):
        messages = [{"role": "user", "content": row["prompt"] + "\n\nAnswer JSON only:\n"}]
        prefix = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        prompt_ids = tokenizer(prefix, add_special_tokens=False, truncation=True,
                               max_length=args.max_length - 160)["input_ids"]
        answer_ids = tokenizer(row["completion"] + tokenizer.eos_token, add_special_tokens=False,
                               truncation=True, max_length=160)["input_ids"]
        ids = prompt_ids + answer_ids
        return {"input_ids": ids, "attention_mask": [1]*len(ids),
                "labels": [-100]*len(prompt_ids) + answer_ids}
    train_rows = read_split(args.data / "train.jsonl")
    val_rows = read_split(args.data / "validation.jsonl")
    train = Dataset.from_list(train_rows).map(encode, remove_columns=list(train_rows[0].keys()))
    val = Dataset.from_list(val_rows).map(encode, remove_columns=list(val_rows[0].keys()))
    args.out.mkdir(parents=True, exist_ok=True)
    training = TrainingArguments(output_dir=str(args.out / "checkpoints"), num_train_epochs=args.epochs,
        learning_rate=1e-4, per_device_train_batch_size=1, per_device_eval_batch_size=1,
        gradient_accumulation_steps=8, eval_strategy="epoch", save_strategy="epoch",
        logging_steps=5, report_to="none", load_best_model_at_end=True,
        metric_for_best_model="eval_loss", greater_is_better=False,
        gradient_checkpointing=True, gradient_checkpointing_kwargs={"use_reentrant": False},
        optim="adamw_torch", save_total_limit=2,
        dataloader_num_workers=0, use_cpu=True)
    trainer = Trainer(model=model, args=training, train_dataset=train, eval_dataset=val,
        data_collator=DataCollatorForSeq2Seq(tokenizer, model=model, label_pad_token_id=-100))
    result = trainer.train()
    final_eval = trainer.evaluate()
    trainer.save_model(str(args.out / "adapter"))
    tokenizer.save_pretrained(args.out / "adapter")
    report = {"student_base": str(args.base), "teacher_base_excluded": str(teacher_base) if teacher_base else None,
        "teacher_role": "Kumo is a separate optional proposer; labels are deterministic-oracle verified",
        "train_examples": len(train), "validation_examples": len(val), "epochs": args.epochs,
        "lora_targets": targets, "train_loss": result.training_loss,
        "validation_metrics": final_eval, "adapter_dir": str(args.out / "adapter"),
        "holdout_used_for_training_or_selection": False}
    (args.out / "training-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))

if __name__ == "__main__": main()
