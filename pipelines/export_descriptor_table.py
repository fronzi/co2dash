"""
Turn a descriptor run into the table format of co2dash.descriptors.

    python pipelines/export_descriptor_table.py results/oxide_descriptors/<run> \
        results/oc22_benchmark/summary_<model>.json data/external/mp/bulks.json <out.csv>

One row per oxide and descriptor: the lowest value over the sites tried, among
relaxations that converged and (for adsorbates) stayed bound. A descriptor with
no such relaxation is left out, not filled in.

std_eV is the model's centred RMSE for that adsorbate on OC22 materials it had
not seen (val_ood), on DFT geometries. It is an error of the MODEL, not a
spread of this value, and there is none for the vacancy (not in the benchmark).
"""
import csv
import glob
import json
import os
import sys

ADS = {"dE_H": "H", "dE_OH": "OH", "dE_CO": "CO"}
ORDER = ("dE_vacO", "dE_H", "dE_OH", "dE_CO")


def main(run_dir, summary_path, bulks_path, out_path):
    with open(summary_path) as fh:
        s = json.load(fh)
    rmse = {k.split("/")[1]: v["rmse_centred_eV"] for k, v in s["groups"].items()
            if k.startswith("val_ood/")}
    with open(bulks_path) as fh:
        bulks = json.load(fh)["oxides"]
    run = os.path.basename(os.path.normpath(run_dir))
    rows = []
    for path in sorted(glob.glob(os.path.join(run_dir, "*.jsonl"))):
        oxide = os.path.basename(path)[:-6]
        recs = [json.loads(ln) for ln in open(path)]
        sc = next((r for r in recs if r["key"] == "supercell"), None)
        if sc is None:
            continue
        slab = next(r for r in recs if r["key"] == sc["slab"])
        sym = "symmetric slab" if slab.get("symmetric", True) else "faces differ, top face"
        best = {}
        for r in recs:
            d = r.get("descriptor")
            if d and r["converged"] and r.get("bound", True):
                if d not in best or r["value_eV"] < best[d]["value_eV"]:
                    best[d] = r
        for d in ORDER:
            if d not in best:
                continue
            ads = ADS.get(d)
            rows.append({
                "material_id": bulks[oxide]["material_id"], "formula": oxide,
                "facet": "(" + " ".join(str(i) for i in slab["hkl"]) + ")",
                "termination": f"t{slab['termination']}; {sym}",
                "descriptor": d, "value_eV": f"{best[d]['value_eV']:.3f}",
                "std_eV": f"{rmse[ads]:.2f}" if ads else "",
                "origin": "ML",
                "method": ("uma-s-1p2p1, task oc22; total-energy difference with NO "
                           "gas-phase reference (offset by one unknown constant per "
                           "descriptor); site on " + best[d]["site_element"]
                           + ("; std = model RMSE on OC22 val_ood for this adsorbate"
                              if ads else "; not benchmarked")),
                "source": f"co2dash pipelines/compute_oxide_descriptors.py, run {run}; "
                          f"bulk from Materials Project (CC BY 4.0); UMA weights under "
                          f"the FAIR Chemistry License",
                "in_domain": "yes" if ads else ""})
    with open(out_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "rows ->", out_path)


if __name__ == "__main__":
    main(*sys.argv[1:5])
