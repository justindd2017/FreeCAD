"""QLoRA instruction tuning with assistant-only labels and a small default smoke run."""
import argparse,json,time,math
from pathlib import Path
import torch
from datasets import Dataset
from transformers import AutoModelForCausalLM,AutoTokenizer,BitsAndBytesConfig,TrainingArguments,Trainer
from peft import LoraConfig,get_peft_model,prepare_model_for_kbit_training

def main():
    p=argparse.ArgumentParser(); p.add_argument('--data',type=Path,default=Path('data/starter')); p.add_argument('--model',default='Qwen/Qwen2.5-Coder-7B-Instruct'); p.add_argument('--output',default='models/freecad-lora'); p.add_argument('--max-length',type=int,default=2048); p.add_argument('--steps',type=int,default=5); p.add_argument('--epochs',type=float,default=2); p.add_argument('--accumulation',type=int,default=4); p.add_argument('--resume',default=None); a=p.parse_args()
    if not torch.cuda.is_available(): raise SystemExit('CUDA required')
    bf=torch.cuda.is_bf16_supported(); dtype=torch.bfloat16 if bf else torch.float16
    tok=AutoTokenizer.from_pretrained(a.model,trust_remote_code=False)
    if tok.pad_token_id is None: tok.pad_token=tok.eos_token
    def encode(row):
        msgs=row['messages']; prefix=tok.apply_chat_template(msgs[:-1],tokenize=True,add_generation_prompt=True); full=tok.apply_chat_template(msgs,tokenize=True,add_generation_prompt=False)
        if full[:len(prefix)]!=prefix: raise ValueError('Chat template prefix mismatch; adapt masking for this model')
        if len(full)>a.max_length: return None # Never train truncated CAD code
        return {'input_ids':full,'attention_mask':[1]*len(full),'labels':[-100]*len(prefix)+full[len(prefix):]}
    def load(name):
        rows=[]; dropped=0
        for line in (a.data/name).read_text().splitlines():
            if not line.strip(): continue
            result=encode(json.loads(line));
            if result is None: dropped+=1
            else: rows.append(result)
        print(name,'accepted',len(rows),'too long',dropped)
        if not rows: raise ValueError(f'No usable examples in {name}; increase max length or generate more')
        return Dataset.from_list(rows)
    train=load('train.jsonl'); ev=load('eval.jsonl')
    q=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=dtype)
    model=AutoModelForCausalLM.from_pretrained(a.model,quantization_config=q,device_map={'':0},torch_dtype=dtype,trust_remote_code=False,attn_implementation='sdpa')
    model.config.use_cache=False; model=prepare_model_for_kbit_training(model)
    model=get_peft_model(model,LoraConfig(r=16,lora_alpha=32,lora_dropout=.05,target_modules='all-linear',task_type='CAUSAL_LM'))
    model.print_trainable_parameters()
    def collate(rows):
        n=max(len(r['input_ids']) for r in rows); n=math.ceil(n/8)*8
        out={}
        for k,pad in [('input_ids',tok.pad_token_id),('attention_mask',0),('labels',-100)]: out[k]=torch.tensor([r[k]+[pad]*(n-len(r[k])) for r in rows],dtype=torch.long)
        return out
    args=TrainingArguments(output_dir=a.output,per_device_train_batch_size=1,per_device_eval_batch_size=1,gradient_accumulation_steps=a.accumulation,gradient_checkpointing=True,learning_rate=2e-4,max_steps=a.steps,num_train_epochs=a.epochs,bf16=bf,fp16=not bf,optim='paged_adamw_8bit',logging_steps=1,save_strategy='steps',save_steps=50,save_total_limit=2,eval_strategy='no',report_to=['tensorboard'],seed=42)
    trainer=Trainer(model=model,args=args,train_dataset=train,eval_dataset=ev,data_collator=collate)
    trainer.train(resume_from_checkpoint=a.resume); print(trainer.evaluate()); trainer.save_model(a.output); tok.save_pretrained(a.output)
    print('Adapter saved:',a.output,'peak allocated GiB:',torch.cuda.max_memory_allocated()/2**30)
if __name__=='__main__': main()
