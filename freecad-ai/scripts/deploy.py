#!/usr/bin/env python3
"""Deploy committed AI source files from the FreeCAD fork to its WSL project.

Never deletes files, installs packages, touches the build tree, or starts
training. Changed existing files are backed up under logs/deploy-backup.*.
"""
import argparse
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

MANAGED = {"benchmarks", "cad", "mcp_server", "scripts", "tests", "training"}
SUFFIXES = {".py", ".sh", ".md", ".json", ".toml", ".txt", ".yaml", ".yml"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, default=Path.home()/"freecad-ai")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    repo = source.parent
    target = args.target.resolve()
    if not (target/"scripts/fc-python.sh").is_file() or not (target/"src/FreeCAD/.git").exists():
        parser.error("Target is not an existing FreeCAD AI installation")
    if source.resolve() == target or not (repo/".git").exists():
        parser.error("Run this script from the Git checkout, not the deployed copy")
    if (target/"src/FreeCAD").resolve() != repo.resolve():
        parser.error("Checkout and target installation do not match")

    def git(*arguments):
        return subprocess.check_output(["git","-C",str(repo),*arguments])

    commit = git("rev-parse","HEAD").decode().strip()
    paths = git("ls-tree","-r","--name-only","-z",commit,"freecad-ai/").decode().split("\0")
    changes = []
    for name in filter(None,paths):
        relative = Path(name).relative_to("freecad-ai")
        if (len(relative.parts)<2 or relative.parts[0] not in MANAGED
                or relative.suffix not in SUFFIXES
                or "__pycache__" in relative.parts):
            continue
        # Only committed regular blobs; never follow a repository or target symlink.
        entry = git("ls-tree",commit,"--",name).split(b"\t",1)[0]
        if not entry.startswith((b"100644 blob ",b"100755 blob ")):
            raise RuntimeError("Unexpected source entry: "+name)
        data = git("show",commit+":"+name)
        dest = target/relative
        if any((target.joinpath(*relative.parts[:i])).is_symlink()
               for i in range(1,len(relative.parts)+1)):
            raise RuntimeError("Refusing symlink in deployment path: "+str(dest))
        if dest.exists() and not dest.is_file():
            raise RuntimeError("Not a regular destination file: "+str(dest))
        mode = 0o755 if relative.suffix==".sh" or entry.startswith(b"100755") else 0o644
        if dest.is_file() and dest.read_bytes()==data and (dest.stat().st_mode & 0o777)==mode:
            continue
        changes.append((relative,dest,data,mode))

    print("Source commit:",commit)
    for relative,_,_,_ in changes:
        print("Update:",relative)
    if not changes or args.dry_run:
        print("No files changed." if not changes else "Dry run; no files changed.")
        return

    logs = target/"logs"
    if logs.is_symlink():
        raise RuntimeError("Refusing symlink logs directory")
    logs.mkdir(exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix="deploy-backup.",dir=logs))
    for relative,dest,_,_ in changes:
        if dest.exists():
            saved = backup/relative
            saved.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(dest,saved)
    print("Existing changed files backed up to:",backup,flush=True)
    for _,dest,data,mode in changes:
        dest.parent.mkdir(parents=True,exist_ok=True)
        fd,name = tempfile.mkstemp(prefix=".deploy.",dir=dest.parent)
        try:
            with os.fdopen(fd,"wb") as stream:
                stream.write(data)
            os.chmod(name,mode)
            os.replace(name,dest)
        finally:
            if os.path.exists(name):
                os.unlink(name)
    print("Deployed",len(changes),"files. No build, model or dataset changes.")


if __name__=="__main__":
    main()
