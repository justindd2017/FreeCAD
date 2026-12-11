# FreeCAD AI workstation — v0.1.1

A local development kit for Windows 11 + WSL2, NVIDIA RTX A4500 (20 GB), 128 GB host RAM. It compiles a separate FreeCAD 26.3 from source, prepares a CUDA QLoRA environment and supplies a small verified CAD dataset generator plus an extensible MCP server. It does not modify the Windows FreeCAD application or its existing MCP server. It does not train a production model automatically.

## 1. Install from Windows

1. Extract the entire ZIP to a local directory. Keep the scripts and subdirectories together.
2. Ensure virtualization is enabled, Windows is updated, and a recent NVIDIA **Windows** driver with WSL CUDA support is installed. Run `nvidia-smi` in Windows. Do not install a Linux NVIDIA display driver inside WSL.
3. Open PowerShell as administrator for the first WSL installation, under your normal Windows account. Run:

   ```powershell
   cd 'C:\path\to\FreeCAD-AI-Setup'
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Setup.ps1
   ```

   Alternatively double-click Setup.cmd. If Windows requests a reboot or Ubuntu asks for its first Linux username/password, complete that, then run the same command again. The Linux installation uses sudo (you may be prompted for the Linux password). Do not run the Linux script as root.
4. Allow substantial disk space: provision around 100–150 GB free for source, compiler environments, build objects, PyTorch and model weights; more for large datasets. Builds and downloads depend on CPU, disk and Internet speed. The installer uses 8 parallel compiler jobs by default; use `-Jobs 4` for lower memory or `-Jobs 12` for a faster machine. WSL2 may limit available RAM; see `wslconfig.example` for an optional manual configuration. The installer does not change global WSL settings.
5. Logs are in `~/freecad-ai/logs/setup.log`. If setup fails, fix the reported problem and rerun. The installer does not reset a modified FreeCAD source tree or overwrite existing project scripts. For an intentionally updated package, merge/copy changed scripts manually. `-SkipTraining` omits the GPU Python environment; `-SkipBuild` omits the FreeCAD build and CAD smoke tests. `-FreeCADRef 26.3` is the default, and alternate refs must use a compatible upstream Pixi configuration. Use a new checkout for different revisions; the script will not switch an existing source tree automatically.

The installer uses an existing Ubuntu-24.04 WSL distribution if present; otherwise it installs it. It creates a separate project directory and Pixi environment, **not a separately registered distro**. Apt installs a small set of shared Ubuntu system prerequisites. The Windows installation remains independent.

### WSL already at version 2

Version 0.1.1 checks `wsl --list --verbose` and skips conversion when Ubuntu is already WSL2. This fixes the redundant conversion error `WSL_E_VM_MODE_INVALID_STATE` in v0.1. If the actual distro startup fails, run `wsl -d Ubuntu-24.04 -- /bin/true` separately to diagnose it. No distro is deleted or reset.

## 2. Start working

In a Windows terminal, enter the distro:

```powershell
wsl -d Ubuntu-24.04
```

In the Linux terminal:

```bash
cd ~/freecad-ai
scripts/fc-python.sh tests/cad_smoke.py
scripts/test-mcp.sh
.train-venv/bin/python training/gpu_probe.py
scripts/freecad-gui.sh
```

The last command launches the compiled graphical FreeCAD using WSLg. Run it in a separate terminal if needed. CAD generation runs without GUI via the FreeCAD Python modules. Models are in `data/starter/models/`; to browse from Windows run `explorer.exe .` in the project directory. The GPU probe reports matrix multiplication throughput, not full training throughput.

## 3. Generate and train

The bootstrap creates up to 100 verified starter examples, split into train/eval JSONL. Generate a larger, separately named dataset:

```bash
cd ~/freecad-ai
scripts/fc-python.sh cad/generate.py --count 1000 --seed 42 --output "$PWD/data/v1"
```

Use `--no-models` to omit FCStd files. Each run replaces its JSONL files in the chosen directory; select a new directory for each experiment. Four starter families are supported: rectangular boxes, cylinders, expression-driven bored plates and constrained circular sketches with pads. Results are checked for volume, bounding dimensions, valid single-solid geometry, recompute status and circular sketch constraints. Height is changed and restored to test editability. Failed examples are recorded separately, never trained as successful examples. Duplicate recipes are skipped. The generator's deterministic instance split is NOT a family-independent benchmark.

Optional source ingestion (downloads reference repositories; does not yet index them or automatically mix them into training):

```bash
scripts/fetch-knowledge.sh
```

The FreeCAD source is already in `src/FreeCAD`. Review copyright, data provenance and licenses before adding external text or code to the training set.

Start a **five optimizer step smoke run** on the 7B coding baseline. The model is downloaded from Hugging Face on first use; no paid API or account is required for public ungated weights. The download is not part of installation.

```bash
.train-venv/bin/python training/train.py --data data/starter --steps 5 --output models/smoke
```

A real fine-tuning run is opt-in:

```bash
.train-venv/bin/python training/train.py --data data/v1 --steps -1 --epochs 2 --output models/freecad-v1
.train-venv/bin/python training/infer.py --adapter models/freecad-v1 'Create a 30 x 20 x 4 mm bored plate with a 3 mm radius hole using native parametric features.'
.train-venv/bin/tensorboard --logdir models --host 127.0.0.1
```

If memory is exhausted, reduce `--max-length` (long examples are skipped rather than truncated), or select `--model Qwen/Qwen2.5-Coder-3B-Instruct`. The default sequence cap is 2048, rank 16, microbatch 1, gradient accumulation 4, BF16 on supported hardware, 4-bit NF4. The default 7B baseline is not claimed to be the best current model. The training entry point uses Hugging Face Trainer + PEFT rather than Unsloth to reduce dependency complexity. PyTorch 2.8 CUDA 12.8 and companion package versions are pinned as a reproducible baseline; installed transitive versions are recorded. No adapter has been trained or benchmarked by the author. Resume a compatible run using `--resume models/freecad-v1/checkpoint-50`. Evaluate on independent CAD tasks before using a model for mechanical work.

## 4. MCP integration

The MCP server uses the standard Python MCP SDK. It launches a fresh source-built FreeCAD Python process for each call. It currently exposes `health`, `create_model`, `inspect_model`, and `compare_models`. Create never deliberately overwrites an existing ID. Models created by MCP are saved in `workspace/`. It is a separate worker, not a live connection to the GUI session.

For a Windows MCP client with stdio support, merge this into that client's MCP config (substitute distro and Linux username):

```json
{
  "mcpServers": {
    "freecad-ai": {
      "command": "wsl.exe",
      "args": ["-d", "Ubuntu-24.04", "--", "bash", "/home/YOUR_LINUX_USER/freecad-ai/scripts/mcp.sh"]
    }
  }
}
```

For a client supporting Streamable HTTP:

```bash
scripts/mcp.sh --http
```

URL: `http://127.0.0.1:8765/mcp` (WSL localhost forwarding must work for Windows clients). The port differs from the existing Windows server on port 3000. Prefer stdio. HTTP mode is local-only, has no authentication in this starter, and must not be exposed to other hosts. It is not a public service. If you import an existing FCStd file, copy it into `workspace/` with a simple ID filename and only use trusted documents. The worker is not an OS security sandbox and can access files with the Linux user's permissions. No arbitrary LLM macro execution endpoint is exposed. Generated code is untrusted; review before execution. Future arbitrary-code evaluation requires a separate isolated worker/container with no secrets, network or host mounts, CPU/memory limits and filesystem restrictions.

Example tool arguments: `create_model(name="plate01",kind="bored_plate",parameters={"length":30,"width":20,"height":4,"radius":3})`. Inspect it by name. Comparison is a feature-tree and measurement report, not a rigorous shape-equivalence proof.

## 5. Extend FreeCAD itself and the MCP tools

```
~/freecad-ai/
  src/FreeCAD/                 actual upstream source checkout and Pixi environment
  src/FreeCAD/build/relWithDebInfo/  local compiled FreeCAD (out-of-source)
  cad/recipes.py                trusted CAD operations and verification
  cad/worker.py                 CAD-side request dispatcher
  cad/generate.py               reproducible data generator
  mcp_server/server.py          typed MCP tool definitions
  training/                    GPU probe, QLoRA trainer, adapter inference
  tests/                       CAD and MCP smoke tests
  data/                        verified JSONL and optional FCStd models
  models/                      adapters/checkpoints (base cache is separate)
  workspace/                   MCP-created models
  logs/                        dependency versions and setup logs
```

To add a tool, implement its operation in `cad/worker.py` (or a separate module), register a typed `@server.tool()` function in `mcp_server/server.py`, add tests and restart the server. To modify the native FreeCAD C++/Python implementation, create a local Git branch in `src/FreeCAD`, make the changes there, then run `scripts/rebuild.sh 8`. The installer does not overwrite this source. Start with Python-side MCP changes before patching FreeCAD internals unless the operation needs changes to core APIs.

## 6. Scope and verification

This is an initial development kit, not a completed specialized LLM. No FreeCAD, model weights, CUDA binaries or third-party dependencies are bundled. The scripts fetch them at installation or first training. Actual FreeCAD compilation, Python module loading, CAD runtime tests, CUDA availability, MCP client interoperability and training must be verified on the target workstation. If a build or dependency breaks, the installer stops rather than silently substituting a prebuilt version. Source tag and dependency manifests may depend on upstream availability. The package includes only a small procedural generator, not the proposed 380k examples, RLVR, RAG indexing, vision, complex assemblies, arbitrary-code execution, or a native FreeCAD AI workbench. Geometry checks do not establish real-world fit, strength, or manufacturability.

References:
- https://www.freecad.org/dev/setup/build/
- https://github.com/FreeCAD/FreeCAD/blob/26.3/pixi.toml
- https://github.com/FreeCAD/FreeCAD/releases/tag/26.3
- https://pytorch.org/get-started/previous-versions/
- https://github.com/modelcontextprotocol/python-sdk
- https://learn.microsoft.com/windows/ai/directml/gpu-cuda-in-wsl
