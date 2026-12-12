"""Deterministic 4-bit inference for baseline or fine-tuned FreeCAD models."""
import argparse
import copy

DEFAULT_MODEL = "Qwen/Qwen2.5-Coder-7B-Instruct"


def load_model(adapter=None, base_model=None):
    import torch
    from peft import AutoPeftModelForCausalLM
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this inference configuration")
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    quantization = BitsAndBytesConfig(load_in_4bit=True,
                                      bnb_4bit_quant_type="nf4",
                                      bnb_4bit_compute_dtype=dtype)
    adapter = adapter or "models/freecad-lora"
    model_id = base_model or adapter
    loader = AutoModelForCausalLM if base_model else AutoPeftModelForCausalLM
    tokenizer = AutoTokenizer.from_pretrained(model_id, trust_remote_code=False)
    model = loader.from_pretrained(model_id, device_map={"": 0},
                                   quantization_config=quantization,
                                   trust_remote_code=False)
    model.eval()
    return model, tokenizer


def generate(model, tokenizer, prompt, max_new_tokens=2048):
    import torch
    encoded = tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}],
        add_generation_prompt=True, tokenize=True,
        return_dict=True, return_tensors="pt")
    input_ids = encoded["input_ids"].to("cuda")
    attention_mask = encoded.get("attention_mask")
    if attention_mask is None:
        # A single, unpadded prompt: every input token is significant.
        attention_mask = torch.ones_like(input_ids)
    attention_mask = attention_mask.to("cuda")
    config = copy.deepcopy(model.generation_config)
    config.do_sample = False
    config.temperature = None
    config.top_p = None
    config.top_k = None
    config.pad_token_id = (tokenizer.pad_token_id if tokenizer.pad_token_id is not None
                           else tokenizer.eos_token_id)
    config.max_new_tokens = max_new_tokens
    with torch.inference_mode():
        result = model.generate(input_ids=input_ids, attention_mask=attention_mask,
                                generation_config=config)
    return tokenizer.decode(result[0, input_ids.shape[1]:], skip_special_tokens=True)



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--adapter", help="Path to a saved PEFT adapter")
    source.add_argument("--base-model", nargs="?", const=DEFAULT_MODEL,
                        help="Run the unmodified foundation model instead")
    parser.add_argument("--max-new-tokens", type=int, default=2048)
    args = parser.parse_args()
    if args.max_new_tokens < 1:
        parser.error("--max-new-tokens must be positive")

    model, tokenizer = load_model(args.adapter, args.base_model)
    print(generate(model, tokenizer, args.prompt, args.max_new_tokens))


if __name__ == "__main__":
    main()
