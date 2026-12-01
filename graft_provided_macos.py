"""graft_provided_macos.py <dir> <provided_dir> <skip_libs> <search_paths>

Graft the Mach-O files in <dir> against the already grafted <provided_dir>, without conda or delocate:
dependencies are pointed at @rpath/<name> of the provided library, rpaths are reduced to @loader_path.
Fails if a dependency would have to be bundled."""
import os
import subprocess
import sys

MACHO_MAGIC = {bytes.fromhex(m) for m in ["feedface", "cefaedfe", "feedfacf", "cffaedfe", "cafebabe", "bebafeca"]}
DEP_CMDS = {"LC_LOAD_DYLIB", "LC_LOAD_WEAK_DYLIB", "LC_REEXPORT_DYLIB", "LC_LAZY_LOAD_DYLIB", "LC_LOAD_UPWARD_DYLIB"}

root, provided_dir, skip_libs, search_paths = sys.argv[1:5]
provided = set(os.listdir(provided_dir))
skip = [s for s in skip_libs.split(":") if s]
search = [s for s in search_paths.split(":") if s]

def is_macho(path):
    with open(path, "rb") as f:
        return f.read(4) in MACHO_MAGIC

def load_commands(path):
    """(id, deps, rpaths) from otool -l"""
    ident, deps, rpaths, cmd = None, [], [], None
    for l in subprocess.run(["otool", "-l", path], capture_output=True, text=True, check=True).stdout.split("\n"):
        w = l.split()
        if len(w) >= 2 and w[0] == "cmd":
            cmd = w[1]
        elif len(w) >= 2 and w[0] in ("name", "path"):
            v = l.split(None, 1)[1].rsplit(" (offset", 1)[0]
            if cmd == "LC_ID_DYLIB": ident = v
            elif cmd in DEP_CMDS: deps.append(v)
            elif cmd == "LC_RPATH": rpaths.append(v)
    return ident, deps, rpaths

def resolve(dep, path, rpaths):
    # Like dyld with DYLD_LIBRARY_PATH=search_paths (as delocate runs): leaf name lookup comes first
    d = os.path.dirname(path)
    for s in search:
        c = s + "/" + os.path.basename(dep)
        if os.path.exists(c):
            return os.path.realpath(c)
    if dep.startswith("@rpath/"):
        name = dep[len("@rpath/"):]
        cands = [r.replace("@loader_path", d) + "/" + name for r in rpaths] + [s + "/" + name for s in search]
    elif dep.startswith("@loader_path/"):
        cands = [d + dep[len("@loader_path"):]]
    else:
        cands = [dep]
    for c in cands:
        if os.path.exists(c):
            return os.path.realpath(c)
    return None

errors = []
for d, _, files in os.walk(root):
    for f in sorted(files):
        path = os.path.join(d, f)
        if os.path.islink(path) or not is_macho(path):
            continue
        ident, deps, rpaths = load_commands(path)
        args = []
        for dep in deps:
            base = os.path.basename(dep)
            if base in provided and not dep.startswith(("/usr/lib/", "/System/")):
                target = "@rpath/" + base
            elif any(s in dep for s in skip):
                continue
            else:
                real = resolve(dep, path, rpaths)
                if real is None:
                    if not dep.startswith(("/usr/lib/", "/System/")):
                        errors.append(f"{path}: {dep} not found")
                    continue
                if real.startswith(("/usr/lib/", "/System/", os.path.realpath(root) + "/")):
                    continue
                if os.path.basename(real) not in provided:
                    errors.append(f"{path}: {dep} ({real}) is not provided")
                    continue
                target = "@rpath/" + os.path.basename(real)
            if dep != target:
                args += ["-change", dep, target]
        # A repeated -delete_rpath is an error and removes one copy only: duplicates go in later calls
        deleted, dups = set(), []
        for r in rpaths:
            if not r.startswith("@"):
                if r in deleted:
                    dups.append(r)
                else:
                    deleted.add(r)
                    args += ["-delete_rpath", r]
        if "@loader_path" not in rpaths and any(a.startswith("@rpath/") for a in deps + args):
            args += ["-add_rpath", "@loader_path"]
        if ident is not None and (ident.startswith("/Users") or "/" not in ident):
            args += ["-id", "@rpath/" + os.path.basename(ident)]
        if not args:
            continue
        print(f"{path}: {' '.join(args)}")
        subprocess.run(["install_name_tool"] + args + [path], check=True)
        for r in dups:
            subprocess.run(["install_name_tool", "-delete_rpath", r, path], check=True)
        if subprocess.run(["codesign", "--verify", path], capture_output=True).returncode:
            subprocess.run(["codesign", "--force", "--sign", "-", path], check=True)

if errors:
    sys.exit("\n".join(errors))
