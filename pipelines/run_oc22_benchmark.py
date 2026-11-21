"""
Single-point energies of the benchmark structures with one model.

    python pipelines/run_oc22_benchmark.py results/oc22_benchmark <model>

<model> is one of
    mace-mpa-0        MACE-MPA-0 medium (MIT), trained on bulk crystals
    uma-s-1p2p1-oc22  UMA-S-1.2.1, task oc22 (FAIR Chemistry License; gated)

Output is appended to results/oc22_benchmark/energies_<model>.jsonl, one line
per structure, and the run resumes from that file: an energy already there is
never recomputed or overwritten. Failures are written as lines with an `error`.
"""
import json
import os
import sys
import time

from ase.io import read


def make_calculator(model: str):
    if model == "mace-mpa-0":
        from mace.calculators import mace_mp
        return mace_mp(model="medium-mpa-0", default_dtype="float64", device="cpu")
    if model == "uma-s-1p2p1-oc22":
        from fairchem.core import FAIRChemCalculator, pretrained_mlip
        unit = pretrained_mlip.get_predict_unit("uma-s-1p2p1", device="cpu")
        calc = FAIRChemCalculator(unit, task_name="oc22")
        # The first call tries a compiled fast path that needs a C++ compiler;
        # without one it raises once and the model then falls back to the
        # ordinary path (single precision). Spend that failure on a throwaway
        # structure so that no real one is lost to it.
        from ase.build import bulk
        warm = bulk("MgO", "rocksalt", a=4.2)
        warm.calc = calc
        try:
            warm.get_potential_energy()
        except Exception:
            pass
        return calc
    raise SystemExit(f"unknown model {model!r}")


def main(out_dir: str, model: str) -> None:
    frames = read(os.path.join(out_dir, "structures.extxyz"), index=":")
    path = os.path.join(out_dir, f"energies_{model}.jsonl")
    done = set()
    if os.path.exists(path):
        with open(path) as fh:
            # a line with an `error` is a failed attempt: it is kept in the file
            # as a record and the structure is tried again on the next run
            done = {r["sid"] for r in map(json.loads, filter(str.strip, fh))
                    if "e_model" in r}
    todo = [a for a in frames if int(a.info["sid"]) not in done]
    print(f"{model}: {len(done)} done, {len(todo)} to do", flush=True)
    if not todo:
        return
    calc = make_calculator(model)
    t0 = time.time()
    with open(path, "a") as fh:
        for i, a in enumerate(todo, 1):
            sid = int(a.info["sid"])
            a = a.copy()
            a.calc = calc
            try:
                rec = {"sid": sid, "e_model": float(a.get_potential_energy()),
                       "natoms": len(a)}
            except Exception as exc:                 # recorded, not hidden
                rec = {"sid": sid, "error": f"{type(exc).__name__}: {exc}"[:300]}
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            if i % 25 == 0:
                print(f"  {i}/{len(todo)}  {time.time() - t0:.0f} s", flush=True)
    print(f"finished in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
