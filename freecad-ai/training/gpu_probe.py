import torch,time,json
if not torch.cuda.is_available(): raise SystemExit('CUDA unavailable. Update Windows NVIDIA WSL-compatible driver; do not install Linux display drivers inside WSL.')
d=torch.cuda.get_device_properties(0)
dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
n=4096; a=torch.randn(n,n,device='cuda',dtype=dtype); b=torch.randn_like(a)
for _ in range(5): c=a@b
torch.cuda.synchronize(); start=time.perf_counter()
for _ in range(30): c=a@b
torch.cuda.synchronize(); dt=time.perf_counter()-start
print(json.dumps({'gpu':d.name,'vram_GiB':round(d.total_memory/2**30,2),'torch':torch.__version__,'cuda':torch.version.cuda,'bf16':torch.cuda.is_bf16_supported(),'dense_matmul_TFLOPS':round(30*2*n**3/dt/1e12,2),'note':'GEMM microbenchmark, not sustained LLM training throughput'},indent=2))
