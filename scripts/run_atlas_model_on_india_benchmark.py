#!/usr/bin/env python3
"""
Experiment 3: Run ATLAS fine-tuned model on Landed's India D2C benchmark.
Run this on a Runpod A100 80GB instance (or any machine with ~40GB VRAM).

Setup on Runpod:
    pip install transformers accelerate bitsandbytes torch huggingface_hub
    python run_atlas_model_on_india_benchmark.py \
        --fixture benchmark_india_v1.json \
        --output results_atlas_on_india_d2c.json

The fixture file (benchmark_india_v1.json) needs to be uploaded to Runpod.
Upload it via: runpodctl send benchmark_india_v1.json
Or use the Runpod web UI file upload.

Model: flexifyai/atlas-llama3.3-70b-hts-classification
Estimated time: ~30 min for 61 items on A100
Estimated cost: ~$1.00-1.50 on Runpod (A100 80GB @ $2.49/hr)
"""

import argparse
import json
import time
import re
from datetime import datetime
from pathlib import Path


def extract_hs4(text: str) -> str | None:
    match = re.search(r'\b(\d{4})\.\d{2}', text)
    if match:
        return match.group(1)
    match = re.search(r'\b(\d{4})\b', text)
    return match.group(1) if match else None


def build_prompt(title: str, description: str = "") -> str:
    """Build prompt in ATLAS's expected format (CBP CROSS ruling style)."""
    product_text = title
    if description:
        product_text = f"{title}. {description}"
    return (
        f"The tariff classification of {product_text} from India.\n\n"
        f"What is the correct HTS code for this product under the US Harmonized Tariff Schedule?"
    )


def run_inference(model, tokenizer, prompt: str, device: str) -> tuple[str, float]:
    import torch
    messages = [{"role": "user", "content": prompt}]
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(text, return_tensors="pt").to(device)

    t0 = time.time()
    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_new_tokens=256,
            temperature=0.1,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id,
        )
    elapsed = time.time() - t0

    response = tokenizer.decode(outputs[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
    return response.strip(), elapsed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", required=True, help="Path to benchmark_india_v1.json")
    parser.add_argument("--output", default="results_atlas_on_india_d2c.json")
    parser.add_argument("--model", default="flexifyai/atlas-llama3.3-70b-hts-classification")
    parser.add_argument("--load-in-4bit", action="store_true", default=True)
    args = parser.parse_args()

    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    except ImportError:
        print("Run: pip install transformers accelerate bitsandbytes torch")
        raise

    # Load fixture
    with open(args.fixture) as f:
        raw = json.load(f)

    # Handle both fixture formats
    if "items" in raw:
        items = raw["items"]
    elif "results" in raw:
        items = raw["results"]
    else:
        items = raw if isinstance(raw, list) else []

    print(f"Loaded {len(items)} items from {args.fixture}")

    # Load model
    print(f"Loading {args.model} ...")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Device: {device}")

    tokenizer = AutoTokenizer.from_pretrained(args.model)

    if args.load_in_4bit and device == "cuda":
        bnb_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_quant_type="nf4",
        )
        model = AutoModelForCausalLM.from_pretrained(
            args.model,
            quantization_config=bnb_config,
            device_map="auto",
        )
    else:
        model = AutoModelForCausalLM.from_pretrained(
            args.model,
            torch_dtype=torch.float16 if device == "cuda" else torch.float32,
            device_map="auto" if device == "cuda" else None,
        )

    model.eval()
    print("Model loaded. Starting inference...\n")

    results = []
    correct4 = 0
    total = 0

    for i, item in enumerate(items):
        title = item.get("title", item.get("product_title", ""))
        description = item.get("description", item.get("product_description", ""))
        expected_hs4 = str(item.get("expected_hs4", item.get("hs4", ""))).strip()

        if not title or not expected_hs4:
            continue

        prompt = build_prompt(title, description)
        response, elapsed = run_inference(model, tokenizer, prompt, device)
        got_hs4 = extract_hs4(response) or ""
        match4 = got_hs4 == expected_hs4

        if match4:
            correct4 += 1
        total += 1

        print(f"[{i+1}/{len(items)}] {title[:60]}")
        print(f"  Expected: {expected_hs4} | Got: {got_hs4} | Match: {match4} | {elapsed:.1f}s")

        results.append({
            "id": item.get("id", f"item_{i}"),
            "title": title,
            "tier": item.get("tier", "india_d2c"),
            "category": item.get("category", ""),
            "india_specificity": item.get("india_specificity", ""),
            "expected_hs4": expected_hs4,
            "got_hs4": got_hs4,
            "match4": match4,
            "raw_response": response,
            "seconds": round(elapsed, 2),
        })

    acc = round(correct4 / total * 100, 1) if total else 0
    print(f"\n=== ATLAS MODEL RESULTS ON INDIA D2C BENCHMARK ===")
    print(f"Acc-4: {correct4}/{total} = {acc}%")
    print(f"(Landed baseline for comparison: 75.4% Acc-4 on same 61 items)")

    output = {
        "system": "atlas_finetuned",
        "model": args.model,
        "generated_at": datetime.utcnow().isoformat(),
        "fixture": args.fixture,
        "summary": {
            "overall": {"correct": correct4, "total": total, "pct": acc}
        },
        "results": results,
    }

    with open(args.output, "w") as f:
        json.dump(output, f, indent=2)

    print(f"\nSaved to {args.output}")
    print("Download this file and add to /Users/kartheek/projects/landed/docs/benchmark/")


if __name__ == "__main__":
    main()
