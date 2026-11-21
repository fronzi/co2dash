"""
Read OC22 IS2RE-total records without trusting the files.

The OC22 LMDBs store pickled torch_geometric `Data` objects, and the metadata
is a pickled dict. Unpickling runs code chosen by the file. The files come from
the dataset's official host and their MD5 is checked against the published one,
but they are still read through an unpickler that only resolves names from an
allow-list (torch, torch_geometric, numpy, collections and a few builtins), so
a record cannot import anything else.

Dataset: Tran et al., ACS Catal. 13, 3066 (2023), doi:10.1021/acscatal.2c05426,
CC BY 4.0. File: is2res_total_train_val_test_lmdbs.tar.gz,
md5 b35dc24e99ef3aeaee6c5c949903de94 (as published in the fair-chem docs).
"""
from __future__ import annotations

import glob
import io
import os
import pickle
from typing import Dict, Iterator, List, Optional, Tuple

ALLOWED_PREFIXES = ("torch", "torch_geometric", "numpy", "collections")
ALLOWED_BUILTINS = {"dict", "list", "tuple", "set", "frozenset", "int", "float",
                    "str", "bool", "complex", "bytes", "bytearray", "slice",
                    "range", "getattr", "object"}
IS2RE_SUBDIR = os.path.join("is2res_total_train_val_test_lmdbs", "data", "oc22",
                            "is2re-total")


class RestrictedUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if module == "builtins" and name in ALLOWED_BUILTINS:
            return super().find_class(module, name)
        if module.split(".")[0] in ALLOWED_PREFIXES:
            return super().find_class(module, name)
        raise pickle.UnpicklingError(f"refused to load {module}.{name}")


def safe_loads(raw: bytes):
    return RestrictedUnpickler(io.BytesIO(raw)).load()


def safe_load_file(path: str):
    with open(path, "rb") as fh:
        return RestrictedUnpickler(fh).load()


def lmdb_files(root: str, split: str) -> List[str]:
    return sorted(glob.glob(os.path.join(root, IS2RE_SUBDIR, split, "*.lmdb")))


def iter_records(root: str, split: str, limit: Optional[int] = None) -> Iterator[dict]:
    """Yield plain dicts: sid, atomic_numbers, cell, pos (initial), pos_relaxed,
    y_relaxed (DFT total energy, eV), natoms, tags, fixed, and nads if present."""
    import lmdb
    n = 0
    for path in lmdb_files(root, split):
        env = lmdb.open(path, subdir=False, readonly=True, lock=False,
                        readahead=False, meminit=False)
        with env.begin() as txn:
            for key, raw in txn.cursor():
                if not key.decode("ascii", "replace").isdigit():
                    continue                        # 'length' and similar
                d = safe_loads(raw)
                store = d.__dict__.get("_store", None)
                get = (lambda k: store[k] if k in store else None) if store is not None \
                    else (lambda k: d.__dict__.get(k))
                rec = {k: get(k) for k in ("sid", "atomic_numbers", "cell", "pos",
                                           "pos_relaxed", "y_relaxed", "natoms",
                                           "tags", "fixed", "nads", "oc22")}
                yield rec
                n += 1
                if limit is not None and n >= limit:
                    env.close()
                    return
        env.close()


def to_atoms(rec: dict, relaxed: bool = True):
    """ASE Atoms of a record, periodic in all three directions, with the
    dataset's fixed atoms constrained."""
    import numpy as np
    from ase import Atoms
    from ase.constraints import FixAtoms
    pos = rec["pos_relaxed"] if relaxed else rec["pos"]
    a = Atoms(numbers=np.asarray(rec["atomic_numbers"]).astype(int),
              positions=np.asarray(pos, float),
              cell=np.asarray(rec["cell"], float).reshape(3, 3), pbc=True)
    if rec.get("fixed") is not None:
        a.set_constraint(FixAtoms(mask=np.asarray(rec["fixed"]).astype(bool)))
    return a
