import os
import subprocess
import sys

MACHO_MAGIC = {bytes.fromhex(m) for m in ["feedface", "cefaedfe", "feedfacf", "cffaedfe", "cafebabe", "bebafeca"]}

def is_macho(path):
    with open(path, "rb") as f:
        return f.read(4) in MACHO_MAGIC

def rpaths(path):
    out = subprocess.run(["otool", "-l", path], capture_output=True, text=True, check=True).stdout.split("\n")
    return [l.split()[1] for i, l in enumerate(out) if l.strip().startswith("path ") and "LC_RPATH" in out[i - 2]]

# Keep only @loader_path, like a full graft does: drop absolute rpaths leaked from the build
for root, dirs, files in os.walk(sys.argv[1]):
    for file in files:
        path = os.path.join(root, file)
        if os.path.islink(path) or not is_macho(path):
            continue
        r = rpaths(path)
        args = []
        for p in r:
            if not p.startswith("@"):
                args += ["-delete_rpath", p]
        if not args:
            continue
        if "@loader_path" not in r:
            args += ["-add_rpath", "@loader_path"]
        print(f"{path}: {' '.join(args)}")
        subprocess.run(["install_name_tool"] + args + [path], check=True)
