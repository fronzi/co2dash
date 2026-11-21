"""Print the layout of the OC22 IS2RE-total data and of its metadata."""
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oc22_io as io_                                              # noqa: E402

root = sys.argv[1]
import lmdb                                                        # noqa: E402
for split in ("train", "val_id", "val_ood", "test_id", "test_ood"):
    n = 0
    for f in io_.lmdb_files(root, split):
        env = lmdb.open(f, subdir=False, readonly=True, lock=False)
        n += env.stat()["entries"]
        env.close()
    print(split, len(io_.lmdb_files(root, split)), "files,", n, "entries")
for split in ("val_id", "test_id"):
    rec = next(io_.iter_records(root, split, limit=1))
    print(split, {k: (tuple(v.shape) if hasattr(v, "shape") else v) for k, v in rec.items()})
meta = io_.safe_load_file(os.path.join(root, "oc22_metadata.pkl"))
print(type(meta).__name__, len(meta))
k = next(iter(meta))
print(repr(k), meta[k])
print(collections.Counter(tuple(sorted(v.keys())) for v in meta.values()).most_common(5))
ref = io_.safe_load_file(os.path.join(root, "oc20_ref.pkl"))
print("oc20_ref:", type(ref).__name__, len(ref), list(ref.items())[:2] if hasattr(ref, "items") else "")
