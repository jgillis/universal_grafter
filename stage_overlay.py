"""Reuse a grafted (and signed) stage in later grafts (install_from / provided_path).

  stage_overlay.py manifest <stage> <manifest>          hash the ungrafted stage tree
  stage_overlay.py split <install> <manifest> <new>      copy what the stage does not have to <new>, list it in <new>.txt
  stage_overlay.py assemble <install> <stage> <manifest> <new>
                                                         replace staged files by their grafted version, add <new> on top
"""
import hashlib
import os
import shutil
import sys

def entries(root):
    for d, dirs, files in os.walk(root):
        for f in dirs + files:
            p = os.path.join(d, f)
            if os.path.islink(p) or not os.path.isdir(p):
                yield os.path.relpath(p, root)

def digest(p):
    # By content: archives without symlink support turn links into copies
    if not os.path.exists(p):
        return "link:" + os.readlink(p)
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()

def load(manifest):
    with open(manifest) as f:
        return dict(l.rstrip("\n").split("  ", 1)[::-1] for l in f)

def copy(src, dst):
    if os.path.lexists(dst):
        os.remove(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.islink(src):
        os.symlink(os.readlink(src), dst)
    else:
        shutil.copy2(src, dst)

cmd = sys.argv[1]
if cmd == "manifest":
    stage, manifest = sys.argv[2:]
    with open(manifest, "w") as f:
        for rel in sorted(entries(stage)):
            f.write(f"{digest(os.path.join(stage, rel))}  {rel}\n")
elif cmd == "split":
    install, manifest, new = sys.argv[2:]
    staged = load(manifest)
    rels = sorted(rel for rel in entries(install) if staged.get(rel) != digest(os.path.join(install, rel)))
    for rel in rels:
        copy(os.path.join(install, rel), os.path.join(new, rel))
    os.makedirs(new, exist_ok=True)
    with open(new + ".txt", "w") as f:
        f.writelines(rel + "\n" for rel in rels)
    print(f"{len(rels)} files not in the stage")
elif cmd == "assemble":
    install, stage, manifest, new = sys.argv[2:]
    staged = load(manifest)
    for rel in entries(stage):
        p = os.path.join(install, rel)
        # Left out by this frontend, or changed by it: keep its own version
        if rel in staged and (not os.path.lexists(p) or digest(p) != staged[rel]):
            continue
        copy(os.path.join(stage, rel), p)
    for rel in entries(new):
        copy(os.path.join(new, rel), os.path.join(install, rel))
else:
    sys.exit(__doc__)
