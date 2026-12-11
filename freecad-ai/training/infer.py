import argparse,torch
from peft import AutoPeftModelForCausalLM
from transformers import AutoTokenizer,BitsAndBytesConfig
p=argparse.ArgumentParser(); p.add_argument('prompt'); p.add_argument('--adapter',default='models/freecad-lora'); p.add_argument('--max-new-tokens',type=int,default=2048); a=p.parse_args()
dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
t=AutoTokenizer.from_pretrained(a.adapter)
m=AutoPeftModelForCausalLM.from_pretrained(a.adapter,device_map={'':0},quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_compute_dtype=dtype),trust_remote_code=False)
x=t.apply_chat_template([{'role':'user','content':a.prompt}],add_generation_prompt=True,tokenize=True,return_tensors='pt').to('cuda')
with torch.inference_mode(): y=m.generate(x,max_new_tokens=a.max_new_tokens,do_sample=False,pad_token_id=t.eos_token_id)
print(t.decode(y[0,x.shape[1]:],skip_special_tokens=True))
