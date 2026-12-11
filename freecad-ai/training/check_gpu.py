import torch

def main():
    print('PyTorch:', torch.__version__, 'CUDA build:', torch.version.cuda)
    if not torch.cuda.is_available():
        raise SystemExit('CUDA unavailable; check Windows driver and WSL GPU support.')
    p = torch.cuda.get_device_properties(0)
    print(f'{p.name}: {p.total_memory/2**30:.2f} GiB; compute capability {p.major}.{p.minor}; BF16={torch.cuda.is_bf16_supported()}')
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    a = torch.randn((4096,4096), device='cuda', dtype=dtype)
    for _ in range(5): a @ a
    torch.cuda.synchronize()
    s,e = torch.cuda.Event(enable_timing=True),torch.cuda.Event(enable_timing=True)
    s.record()
    for _ in range(20): a @ a
    e.record(); e.synchronize()
    print(f'Dense GEMM: {20*2*4096**3/(s.elapsed_time(e)/1000)/1e12:.1f} TFLOPS (not training throughput)')
    import bitsandbytes as bnb
    layer = bnb.nn.Linear4bit(128, 64, compute_dtype=dtype, quant_type='nf4').cuda()
    x = torch.randn(2,128,device='cuda',dtype=dtype,requires_grad=True)
    layer(x).float().mean().backward()
    assert torch.isfinite(x.grad).all(), '4-bit gradient check failed'
    print('NF4 forward/backward passed.')

if __name__ == '__main__': main()
