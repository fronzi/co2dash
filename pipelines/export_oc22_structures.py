"""Write the benchmark structures (DFT-relaxed geometries) to one extxyz file,
so that each model environment needs only ASE to read them.

    python pipelines/export_oc22_structures.py data/external/oc22 results/oc22_benchmark
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oc22_io as io_                                              # noqa: E402
from ase.io import write                                           # noqa: E402

root, out_dir = sys.argv[1], sys.argv[2]
with open(os.path.join(out_dir, "benchmark_set.json")) as fh:
    pairs = json.load(fh)["pairs"]
want = {p["sid"] for p in pairs} | {p["slab_sid"] for p in pairs}
frames = {}
for split in ("train", "val_id", "val_ood"):
    for rec in io_.iter_records(root, split):
        sid = int(rec["sid"])
        if sid in want and sid not in frames and rec["pos_relaxed"] is not None:
            a = io_.to_atoms(rec, relaxed=True)
            a.info = {"sid": sid, "e_dft": float(rec["y_relaxed"]), "split": split}
            frames[sid] = a
missing = sorted(want - set(frames))
path = os.path.join(out_dir, "structures.extxyz")
write(path, [frames[s] for s in sorted(frames)], format="extxyz")
print("structures:", len(frames), "missing:", len(missing), "->", path)
