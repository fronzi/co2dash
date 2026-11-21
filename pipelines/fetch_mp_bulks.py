"""
Fetch the lowest-energy Materials Project entry of each oxide and save it.

    python pipelines/fetch_mp_bulks.py data/external/mp

Needs a Materials Project API key in the environment or ~/.pmgrc.yaml. Writes
one CIF per oxide and `bulks.json` with the id, the energy above hull, the
space group and the database version. Materials Project data are CC BY 4.0.
An existing CIF is kept, not overwritten.
"""
import json
import os
import sys

OXIDES = ["ZnO", "ZrO2", "Al2O3", "CeO2", "SiO2", "TiO2", "Ga2O3", "In2O3", "Fe3O4"]


def main(out_dir: str) -> None:
    from mp_api.client import MPRester
    os.makedirs(out_dir, exist_ok=True)
    rows = {}
    with MPRester() as mpr:
        try:
            version = mpr.get_database_version()
        except Exception:
            version = "not available"
        for f in OXIDES:
            docs = mpr.materials.summary.search(
                formula=f, fields=["material_id", "energy_above_hull", "symmetry",
                                   "structure", "formula_pretty", "nsites",
                                   "band_gap", "is_magnetic", "theoretical"])
            docs = sorted(docs, key=lambda d: (d.energy_above_hull, d.nsites))
            if not docs:
                rows[f] = {"error": "no entry"}
                continue
            d = docs[0]
            path = os.path.join(out_dir, f"{f}_{d.material_id}.cif")
            if not os.path.exists(path):
                d.structure.to(filename=path)
            rows[f] = {"material_id": str(d.material_id),
                       "energy_above_hull_eV_per_atom": float(d.energy_above_hull),
                       "spacegroup": d.symmetry.symbol, "nsites": int(d.nsites),
                       "band_gap_eV_PBE": float(d.band_gap),
                       "is_magnetic": bool(d.is_magnetic),
                       "theoretical": bool(d.theoretical),
                       "n_polymorphs_in_mp": len(docs), "cif": os.path.basename(path)}
            print(f, rows[f])
    with open(os.path.join(out_dir, "bulks.json"), "w") as fh:
        json.dump({"source": "Materials Project, CC BY 4.0", "database_version": version,
                   "rule": "lowest energy above hull, then fewest sites",
                   "oxides": rows}, fh, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
