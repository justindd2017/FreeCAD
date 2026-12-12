"""Fail-closed, CPU-only FreeCAD evaluator. Run via scripts/fc-python.sh.

The model output is never executed by the controller. Two separate Bubblewrap
sandboxes execute the candidate and check its exported FCStd. Not a VM or an
adversarially hardened security boundary; use a dedicated disposable VM for
hostile code. Do not weaken host namespace policies to make this work.
"""
import argparse
import ast
import base64
import binascii
import io
import json
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import zipfile

MAX_CODE = 128 * 1024
MAX_MODEL = 8 * 1024 * 1024
MAX_LOG = 16 * 1024 * 1024
PROMPT = (
    "Create a native parametric FreeCAD model using a fully constrained "
    "rectangular sketch measuring 80 by 40 mm, padded to 5 mm thick, "
    "with four 5 mm diameter through mounting holes positioned 8 mm from "
    "each adjacent edge (hole center to edge). Return standalone executable "
    "headless FreeCAD Python code, with explicit imports. Use a Part Design "
    "Body, Pad and Pocket, recompute, and leave exactly one document open. "
    "Do not use Gui, read files, save files or access the network."
)


def extract_code(response):
    if len(response.encode("utf-8")) > MAX_CODE:
        raise ValueError("Response exceeds code size limit")
    fences = re.findall(r"(?ms)^" + "\x60"*3 +
                        r"(?:python|py)?[ \t]*\r?\n(.*?)^" +
                        "\x60"*3 + r"[ \t]*(?:\r?\n|$)", response,
                        flags=re.IGNORECASE)
    if len(fences) > 1:
        raise ValueError("Ambiguous response: multiple code blocks")
    code = fences[0] if fences else response
    ast.parse(code, filename="candidate.py")
    return code


def check_model_bytes(raw):
    if not raw or len(raw) > MAX_MODEL:
        raise ValueError("Missing or oversized FCStd")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        items = archive.infolist()
        if len(items) > 512 or sum(i.file_size for i in items) > 128*1024**2:
            raise ValueError("FCStd archive exceeds expansion limits")
        names = set()
        for item in items:
            name = item.filename
            if (not name or name.startswith(("/", "\\")) or "\\" in name
                    or ".." in name.split("/") or ":" in name
                    or name in names or (item.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError("Unsafe or duplicate archive entry")
            names.add(name)
        if "Document.xml" not in names:
            raise ValueError("FCStd has no Document.xml")
    return raw


def limits():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_LOG, MAX_LOG))
    resource.setrlimit(resource.RLIMIT_CPU, (90, 95))
    resource.setrlimit(resource.RLIMIT_AS, (8*1024**3, 8*1024**3))
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
    resource.setrlimit(resource.RLIMIT_NPROC, (128, 128))


def sandbox_command(script, arguments, inputs=()):
    if os.geteuid() == 0:
        raise RuntimeError("Do not run the evaluator as root")
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise RuntimeError("Install bubblewrap: sudo apt install bubblewrap")
    project = Path(__file__).resolve().parents[1]
    fc = (project / "src/FreeCAD").resolve()
    build = fc / "build/relWithDebInfo"
    prefix = Path(sys.prefix)
    if not build.is_dir() or not prefix.resolve().is_relative_to(fc):
        raise RuntimeError("Run via the project's scripts/fc-python.sh (Pixi Python)")
    cmd = [bwrap, "--unshare-all", "--unshare-user", "--unshare-net",
           "--unshare-pid", "--disable-userns", "--die-with-parent",
           "--new-session", "--cap-drop", "ALL", "--clearenv",
           "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev",
           "--size", str(64*1024**2), "--tmpfs", "/tmp",
           "--size", str(128*1024**2), "--tmpfs", "/work",
           "--dir", "/input", "--dir", "/work/home"]
    for name in ("/bin", "/sbin", "/lib", "/lib64"):
        if os.path.islink(name):
            cmd += ["--symlink", os.readlink(name), name]
        elif os.path.isdir(name):
            cmd += ["--ro-bind", name, name]
    for name in ("/etc/ld.so.cache", "/etc/fonts", "/etc/localtime"):
        if os.path.exists(name):
            cmd += ["--ro-bind", name, name]
    # Never bind the checkout root, normal home, /mnt, credentials or training cache.
    for path in (build, prefix, fc/"src/Mod"):
        if path.exists():
            cmd += ["--ro-bind", str(path), str(path)]
    for path, destination in inputs:
        cmd += ["--ro-bind", str(Path(path).resolve()), destination]
    env = {
        # FreeCAD Application.cpp uses getpwuid_r rather than HOME on Linux
        # unless the portable paths are provided. The sandbox intentionally
        # omits the host passwd database. These directories already exist.
        "FREECAD_USER_HOME": "/work/home",
        "FREECAD_USER_DATA": "/work/home",
        "FREECAD_USER_TEMP": "/tmp",
        "USER": "cad-sandbox", "LOGNAME": "cad-sandbox",
        "HOME": "/work/home", "TMPDIR": "/tmp", "XDG_CACHE_HOME": "/work/home",
        "XDG_CONFIG_HOME": "/work/home", "XDG_DATA_HOME": "/work/home",
        "PATH": str(prefix/"bin")+":/usr/bin:/bin",
        "PYTHONPATH": ":".join(str(build/p) for p in ("lib","bin","Mod")),
        "LD_LIBRARY_PATH": ":".join(map(str,(build/"lib",build/"bin",prefix/"lib"))),
        "QT_QPA_PLATFORM": "offscreen", "PYTHONDONTWRITEBYTECODE": "1",
        "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "LC_ALL": "C.UTF-8",
    }
    for key,value in env.items():
        cmd += ["--setenv",key,value]
    return cmd + ["--remount-ro", "/", "--chdir", "/work", str(sys.executable), script, *arguments]


def run_sandbox(script, arguments, inputs=(), timeout=120):
    cmd = sandbox_command(script, arguments, inputs)
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        # No inherited input, terminal, or extra descriptors.
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out,
                             stderr=err, close_fds=True, start_new_session=True,
                             preexec_fn=limits)
        expired = False
        try:
            p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            expired = True
        finally:
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                p.wait()
        out.seek(0)
        err.seek(0)
        return {"exit_code":p.returncode, "timeout":expired,
                "stdout":out.read(MAX_LOG).decode("utf-8","replace"),
                "stderr":err.read(MAX_LOG).decode("utf-8","replace")}


def artifact(run):
    if run["exit_code"] != 0 or run["timeout"]:
        raise ValueError("Candidate failed or timed out")
    lines = [s.removeprefix("FCSTD_BASE64:") for s in run["stdout"].splitlines()
             if s.startswith("FCSTD_BASE64:")]
    if len(lines) != 1:
        raise ValueError("Candidate did not return exactly one artifact")
    return check_model_bytes(base64.b64decode(lines[0], validate=True))


def read_report(run, task_id="mounting_plate_v1"):
    decoder = json.JSONDecoder()
    for match in re.finditer(r"(?m)^\{", run["stdout"]):
        try:
            value,_ = decoder.raw_decode(run["stdout"][match.start():])
        except ValueError:
            continue
        if (isinstance(value,dict) and value.get("task")==task_id
                and isinstance(value.get("checks"),dict)
                and type(value.get("pass")) is bool):
            if run["timeout"] or run["exit_code"] not in (0,1):
                raise RuntimeError("Validator process failed")
            if value["pass"] != (run["exit_code"] == 0):
                raise RuntimeError("Validator exit status disagrees with report")
            return value
    raise RuntimeError("No independent benchmark report; see validator logs")


def persist_logs(directory, name, run):
    # Keep output as inert text. Never evaluate it on the host.
    for key in ("stdout","stderr"):
        (directory/(name+"."+key+".txt")).write_text(run[key],encoding="utf-8")


def child(mode):
    # Keep standard-library names in local scope across FreeCAD initialization.
    import base64
    import json
    import os
    from pathlib import Path
    import runpy
    import sys
    import FreeCAD as App

    if mode == "probe":
        result = {"net":os.readlink("/proc/self/ns/net"),
                  "pid":os.readlink("/proc/self/ns/pid"),
                  "windows_hidden":not Path("/mnt/c").exists(),
                  "no_wsl_interop":"WSL_INTEROP" not in os.environ,
                  "home":os.environ.get("HOME"),
                  "runtime_readonly":bool(os.statvfs(sys.prefix).f_flag & os.ST_RDONLY),
                  "freecad_home":App.ConfigGet("UserHomePath"),
                  "version":App.Version()}
        print("PROBE_JSON:"+json.dumps(result))
        return
    dest = Path("/work/result.FCStd")
    if mode == "reference":
        sys.argv = ["/benchmark.py","reference","--output",str(dest)]
        try:
            runpy.run_path("/benchmark.py",run_name="__main__")
        except SystemExit as exc:
            if exc.code != 0:
                raise
    elif mode == "candidate":
        code = Path("/input/candidate.py").read_text(encoding="utf-8")
        scope = {"__name__":"__main__", "__file__":"/input/candidate.py"}
        exec(compile(code,"candidate.py","exec"),scope,scope)
        documents = list(App.listDocuments().values())
        if len(documents) != 1:
            raise RuntimeError("Candidate must leave exactly one document open")
        documents[0].recompute()
        documents[0].saveAs(str(dest))
    else:
        raise ValueError("Unknown child mode")
    if dest.stat().st_size > 8*1024**2:
        raise RuntimeError("Oversized FCStd")
    print("FCSTD_BASE64:"+base64.b64encode(dest.read_bytes()).decode("ascii"))


def validate_artifact(directory, raw):
    file = directory/"result.FCStd"
    file.write_bytes(raw)
    run = run_sandbox("/benchmark.py",["check","/input/result.FCStd"],
                      [(Path(__file__).with_name("mounting_plate.py"),"/benchmark.py"),
                       (file,"/input/result.FCStd")])
    persist_logs(directory,"validator",run)
    return read_report(run)


def self_test(directory):
    runner = Path(__file__).resolve()
    benchmark = runner.with_name("mounting_plate.py")
    common = [(runner,"/runner.py"),(benchmark,"/benchmark.py")]
    run = run_sandbox("/runner.py",["_child","probe"],common)
    persist_logs(directory,"probe",run)
    if run["exit_code"] != 0 or run["timeout"]:
        # MainPy.cpp emits the original initialization exception to stdout
        # before raising the generic Python ImportError on stderr.
        raise RuntimeError(
            f"Sandbox/FreeCAD probe failed (exit {run['exit_code']}, "
            f"timeout={run['timeout']}). No fallback.\n"
            f"stdout:\n{run['stdout'][-4000:]}\n"
            f"stderr:\n{run['stderr'][-4000:]}\n"
            f"Full logs: {directory}")
    lines = [s.removeprefix("PROBE_JSON:") for s in run["stdout"].splitlines()
             if s.startswith("PROBE_JSON:")]
    if len(lines)!=1:
        raise RuntimeError("Missing sandbox isolation probe")
    p = json.loads(lines[0])
    if not (p["net"]!=os.readlink("/proc/self/ns/net")
            and p["pid"]!=os.readlink("/proc/self/ns/pid")
            and p["windows_hidden"] and p["no_wsl_interop"]
            and p["home"]=="/work/home" and p["runtime_readonly"]
            and p["freecad_home"].rstrip("/") == "/work/home"):
        raise RuntimeError("Sandbox isolation checks failed")
    run = run_sandbox("/runner.py",["_child","reference"],common)
    persist_logs(directory,"reference",run)
    report = validate_artifact(directory,artifact(run))
    if not report["pass"]:
        raise RuntimeError("Trusted reference failed independent validation")
    # Exercise the actual candidate path, including a negative geometry control.
    negative = directory/"negative.py"
    negative.write_text(
        "import FreeCAD as App\n"
        "doc = App.newDocument('WrongPlate')\n"
        "box = doc.addObject('Part::Box', 'Box')\n"
        "box.Length = 80\nbox.Width = 40\nbox.Height = 5\n"
        "doc.recompute()\n", encoding="utf-8")
    wrong_dir = directory/"negative"
    wrong_dir.mkdir()
    run = run_sandbox("/runner.py",["_child","candidate"],
                      [(runner,"/runner.py"),(negative,"/input/candidate.py")])
    persist_logs(wrong_dir,"candidate",run)
    rejected = validate_artifact(wrong_dir,artifact(run))
    if rejected["pass"]:
        raise RuntimeError("Independent validator accepted the negative control")
    return {"pass":True,"isolation":p,"reference":report,
            "negative_control_rejected":True}


def candidate_failure(run, error):
    """Bounded diagnostics for failed candidates; never include artifact payloads."""
    stdout = "\n".join(line for line in run["stdout"].splitlines()
                       if not line.startswith("FCSTD_BASE64:"))
    return {"pass":False, "stage":"candidate", "error":str(error),
            "exit_code":run["exit_code"], "timeout":run["timeout"],
            "stderr_tail":run["stderr"][-4000:], "stdout_tail":stdout[-4000:]}


def evaluate(response, directory, validator=validate_artifact):
    directory.mkdir()
    try:
        # Parse only; never import candidate.py in the controller.
        code = extract_code(response.read_text(encoding="utf-8"))
        candidate = directory/"candidate.py"
        candidate.write_text(code,encoding="utf-8")
        run = run_sandbox("/runner.py",["_child","candidate"],
                          [(Path(__file__).resolve(),"/runner.py"),
                           (candidate,"/input/candidate.py")])
        persist_logs(directory,"candidate",run)
        try:
            raw = artifact(run)
        except (ValueError,binascii.Error,zipfile.BadZipFile) as exc:
            return candidate_failure(run, exc)
        try:
            return {"stage":"geometry",**validator(directory,raw)}
        except RuntimeError as exc:
            return {"pass":None,"stage":"validator_error","error":str(exc)}
    except (SyntaxError,UnicodeError,ValueError) as exc:
        return {"pass":False,"stage":"extract","error":str(exc)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command",required=True)
    p = sub.add_parser("self-test")
    p.add_argument("--output",type=Path,required=True)
    p = sub.add_parser("compare")
    p.add_argument("--base-response",type=Path,required=True)
    p.add_argument("--adapter-response",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    sub.add_parser("prompt")
    args = parser.parse_args()
    if args.command=="prompt":
        print(PROMPT)
        return 0
    directory = args.output.resolve()
    directory.mkdir(parents=True,exist_ok=False)
    if args.command=="self-test":
        report = self_test(directory)
    else:
        preflight = directory/"preflight"
        preflight.mkdir()
        self_test(preflight)
        report = {"task":"mounting_plate_v1",
                  "base":evaluate(args.base_response.resolve(strict=True),directory/"base"),
                  "adapter":evaluate(args.adapter_response.resolve(strict=True),directory/"adapter")}
    (directory/"report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0


if __name__ == "__main__":
    if len(sys.argv)==3 and sys.argv[1]=="_child":
        child(sys.argv[2])
    else:
        raise SystemExit(main())
