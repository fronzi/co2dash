"""
Surface descriptors of oxide slabs with a pre-trained interatomic potential.

    python pipelines/compute_oxide_descriptors.py <mp_dir> <out_dir> <model> [oxide ...]

For each oxide (bulk from the Materials Project, see fetch_mp_bulks.py):

  1. SLAB. For each Miller index in FACETS[oxide], pymatgen's SlabGenerator
     makes every symmetric termination. Each is relaxed with the model; the one
     with the lowest surface energy (per facet list) is kept. The bulk energy
     per formula unit comes from the same model on the relaxed bulk.
  2. DESCRIPTORS on that slab, all as energy differences with NO gas-phase
     reference:
        dE_H   = min over sites  E(slab + H)  - E(slab)
        dE_OH  = min over sites  E(slab + OH) - E(slab)
        dE_CO  = min over sites  E(slab + CO) - E(slab)
        dE_vacO = min over sites E(slab - O)  - E(slab)
     Sites: every symmetry-distinct surface atom on the top side (top layer
     within TOP_DEPTH of the highest atom). H is tried on O and on metal atoms,
     OH and CO on metal atoms, the vacancy on O atoms.

WHY NO GAS-PHASE REFERENCE
     The potential's oxide task returns total energies of slabs, not of
     molecules. An adsorption energy needs E(H2), E(H2O), E(CO) from the same
     level of theory, which this pipeline does not have. Each descriptor is
     therefore offset from an adsorption (or vacancy-formation) energy by one
     unknown constant per descriptor. Differences BETWEEN surfaces are
     unaffected; the absolute numbers are not adsorption energies and must not
     be quoted as such.

LIMITS
     One facet and one termination per oxide; an ideal, clean, stoichiometric
     surface; top sites only; no coverage dependence; no hydroxylation; no
     magnetic-state search (the model is given no spin information); the
     vacancy is neutral. Real catalysts are none of these.

Everything is cached: each relaxation writes a JSON line to
<out_dir>/<model>/<oxide>.jsonl and a trajectory-end structure, and is not
repeated. Nothing is overwritten.
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_oc22_benchmark import make_calculator                    # noqa: E402

# Facets to try, fixed in advance. Low-index only; the lowest surface energy
# found by the model decides among them.
FACETS = {
    "ZnO": [(1, 0, 0), (1, 1, 0)],
    "ZrO2": [(-1, 1, 1), (1, 1, 1)],
    "Al2O3": [(0, 0, 1), (0, 1, 2)],
    "CeO2": [(1, 1, 1), (1, 1, 0)],
    "SiO2": [(0, 0, 1), (1, 0, 0)],
    "TiO2": [(1, 0, 1), (0, 0, 1)],
    "Ga2O3": [(1, 0, 0), (0, 0, 1)],
    "In2O3": [(1, 1, 1), (1, 1, 0)],
    "Fe3O4": [(0, 0, 1), (1, 1, 1)],
}
MIN_SLAB, MIN_VACUUM = 10.0, 15.0          # angstrom
MAX_TERMINATIONS = 4                       # per facet, lowest unrelaxed energy first
MAX_ATOMS = 160
TOP_DEPTH = 1.6                            # angstrom below the highest atom
MAX_SITES = 4                              # per adsorbate, per element
FMAX, STEPS = 0.05, 200                    # eV/angstrom, optimiser steps
MIN_LATERAL = 8.0                          # angstrom: adsorbates are placed on a
                                           # supercell at least this wide, so that
                                           # periodic images do not touch
PIPELINE_VERSION = "v2"                    # v1 placed sites using a tilted cell
HEIGHT = {"H": 1.0, "OH": 1.9, "CO": 1.9}  # initial height above the site, angstrom


def relax(atoms, calc, fmax=FMAX, steps=STEPS):
    from ase.optimize import LBFGS
    a = atoms.copy()
    a.calc = calc
    opt = LBFGS(a, logfile=None)
    converged = bool(opt.run(fmax=fmax, steps=steps))
    f = a.get_forces()
    return a, float(a.get_potential_energy()), converged, float(np.abs(f).max()), opt.nsteps


class Cache:
    def __init__(self, path):
        self.path, self.rows = path, {}
        if os.path.exists(path):
            with open(path) as fh:
                for ln in fh:
                    r = json.loads(ln)
                    self.rows[r["key"]] = r

    def get(self, key):
        return self.rows.get(key)

    def put(self, key, **rec):
        rec["key"] = key
        self.rows[key] = rec
        with open(self.path, "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec


def oriented(slab_pmg):
    """ASE slab with c perpendicular to the surface and the normal along +z."""
    from pymatgen.io.ase import AseAtomsAdaptor
    a = AseAtomsAdaptor.get_atoms(slab_pmg.get_orthogonal_c_slab())
    a.pbc = True
    normal = np.cross(a.cell[0], a.cell[1])
    a.rotate(normal, "z", rotate_cell=True)
    return a


def lateral_repeat(slab):
    la, lb = np.linalg.norm(slab.cell[0]), np.linalg.norm(slab.cell[1])
    return int(np.ceil(MIN_LATERAL / la)), int(np.ceil(MIN_LATERAL / lb))


def surface_sites(slab, depth=TOP_DEPTH):
    """Indices of top-side surface atoms, one per (element, height) class."""
    z = slab.positions[:, 2]
    top = np.where(z > z.max() - depth)[0]
    seen, out = set(), []
    for i in sorted(top, key=lambda i: -z[i]):
        key = (slab[i].symbol, round(float(z[i]), 1))
        if key not in seen:
            seen.add(key)
            out.append(int(i))
    return out


def with_adsorbate(slab, index, species):
    from ase import Atoms
    a = slab.copy()
    p = slab.positions[index] + np.array([0.0, 0.0, HEIGHT[species]])
    if species == "H":
        a += Atoms("H", positions=[p])
    elif species == "OH":
        a += Atoms("OH", positions=[p, p + [0.0, 0.0, 0.98]])
    elif species == "CO":
        a += Atoms("CO", positions=[p, p + [0.0, 0.0, 1.15]])
    return a


def main(mp_dir, out_dir, model, only=None):
    from pymatgen.core import Structure
    from pymatgen.core.surface import SlabGenerator
    from pymatgen.io.ase import AseAtomsAdaptor
    from ase.constraints import FixAtoms
    from ase.filters import FrechetCellFilter
    from ase.optimize import LBFGS

    with open(os.path.join(mp_dir, "bulks.json")) as fh:
        bulks = json.load(fh)["oxides"]
    out_dir = os.path.join(out_dir, f"{model}_{PIPELINE_VERSION}")
    os.makedirs(out_dir, exist_ok=True)
    calc = make_calculator(model)
    for oxide, info in bulks.items():
        if only and oxide not in only:
            continue
        t0 = time.time()
        cache = Cache(os.path.join(out_dir, f"{oxide}.jsonl"))
        bulk = Structure.from_file(os.path.join(mp_dir, info["cif"]))

        # ---- bulk reference (cell and positions relaxed)
        b = cache.get("bulk")
        if b is None:
            a = AseAtomsAdaptor.get_atoms(bulk)
            a.calc = calc
            opt = LBFGS(FrechetCellFilter(a), logfile=None)
            conv = bool(opt.run(fmax=FMAX, steps=STEPS))
            b = cache.put("bulk", energy=float(a.get_potential_energy()), natoms=len(a),
                          converged=conv, volume=float(a.get_volume()),
                          volume_mp=float(bulk.volume))
            bulk_relaxed = AseAtomsAdaptor.get_structure(a)
            bulk_relaxed.to(filename=os.path.join(out_dir, f"{oxide}_bulk_relaxed.cif"))
        bulk_relaxed = Structure.from_file(os.path.join(out_dir, f"{oxide}_bulk_relaxed.cif"))
        e_bulk_per_atom = b["energy"] / b["natoms"]

        # ---- slabs
        best = None
        for hkl in FACETS[oxide]:
            gen = SlabGenerator(bulk_relaxed, hkl, MIN_SLAB, MIN_VACUUM,
                                center_slab=True, in_unit_planes=False)
            slabs = [s for s in gen.get_slabs(symmetrize=True)
                     if not s.is_polar() and len(s) <= MAX_ATOMS]
            for k, s in enumerate(slabs[:MAX_TERMINATIONS]):
                key = f"slab {hkl} term{k}"
                r = cache.get(key)
                if r is None:
                    a = oriented(s)
                    ar, e, conv, fm, n = relax(a, calc)
                    area = float(np.linalg.norm(np.cross(a.cell[0], a.cell[1])))
                    gamma = (e - len(a) * e_bulk_per_atom) / (2.0 * area)
                    path = os.path.join(out_dir, f"{oxide}_{'_'.join(map(str, hkl))}_t{k}.extxyz")
                    from ase.io import write
                    write(path, ar)
                    r = cache.put(key, hkl=list(hkl), termination=k, natoms=len(a),
                                  energy=e, converged=conv, fmax=fm, steps=n,
                                  area=area, surface_energy_eV_A2=gamma,
                                  stoichiometric=bool(
                                      s.composition.reduced_formula
                                      == bulk.composition.reduced_formula),
                                  file=os.path.basename(path))
                print(f"  {oxide} {key}: gamma {r['surface_energy_eV_A2']:.4f} eV/A2 "
                      f"conv={r['converged']} stoich={r['stoichiometric']}", flush=True)
                if r["stoichiometric"] and r["converged"] and (
                        best is None or r["surface_energy_eV_A2"] < best["surface_energy_eV_A2"]):
                    best = r
        if best is None:
            # FALLBACK (added 2026-11-21 after ZrO2, In2O3 and Fe3O4 gave no
            # symmetric stoichiometric termination; recorded in the
            # pre-registration file before any descriptor of these oxides
            # existed). Symmetrising removes atoms, which for low-symmetry
            # cells leaves no stoichiometric slab. Here the two faces may
            # differ: the surface energy is their average, and the descriptors
            # are those of the TOP face only.
            from ase.io import write
            for hkl in FACETS[oxide]:
                gen = SlabGenerator(bulk_relaxed, hkl, MIN_SLAB, MIN_VACUUM,
                                    center_slab=True, in_unit_planes=False)
                slabs = [s for s in gen.get_slabs(symmetrize=False)
                         if not s.is_polar() and len(s) <= MAX_ATOMS
                         and s.composition.reduced_formula == bulk.composition.reduced_formula]
                for k, s in enumerate(slabs[:MAX_TERMINATIONS]):
                    key = f"slab-ns {hkl} term{k}"
                    r = cache.get(key)
                    if r is None:
                        a = oriented(s)
                        ar, e, conv, fm, n = relax(a, calc)
                        area = float(np.linalg.norm(np.cross(a.cell[0], a.cell[1])))
                        path = os.path.join(out_dir, f"{oxide}_ns_{'_'.join(map(str, hkl))}_t{k}.extxyz")
                        write(path, ar)
                        r = cache.put(key, hkl=list(hkl), termination=k, natoms=len(a),
                                      energy=e, converged=conv, fmax=fm, steps=n, area=area,
                                      surface_energy_eV_A2=(e - len(a) * e_bulk_per_atom) / (2.0 * area),
                                      stoichiometric=True, symmetric=False,
                                      file=os.path.basename(path))
                    print(f"  {oxide} {key}: gamma {r['surface_energy_eV_A2']:.4f} eV/A2 "
                          f"conv={r['converged']} (faces may differ)", flush=True)
                    if r["converged"] and (best is None or r["surface_energy_eV_A2"]
                                           < best["surface_energy_eV_A2"]):
                        best = r
        if best is None:
            cache.put(f"result@{time.time():.0f}", status="no converged stoichiometric slab")
            print(f"{oxide}: no usable slab", flush=True)
            continue

        # ---- descriptors on the chosen slab (bottom half fixed)
        from ase.io import read
        slab = read(os.path.join(out_dir, best["file"]))
        nx, ny = lateral_repeat(slab)
        slab = slab.repeat((nx, ny, 1))
        z = slab.positions[:, 2]
        slab.set_constraint(FixAtoms(mask=z < np.median(z)))
        e_slab = best["energy"] * nx * ny
        if cache.get("supercell") is None:
            cache.put("supercell", repeat=[nx, ny, 1], natoms=len(slab),
                      a=float(np.linalg.norm(slab.cell[0])),
                      b=float(np.linalg.norm(slab.cell[1])), slab=best["key"],
                      note="clean-slab energy is the relaxed 1x1 energy times nx*ny")
        sites = surface_sites(slab)
        metal = [i for i in sites if slab[i].symbol != "O"][:MAX_SITES]
        oxy = [i for i in sites if slab[i].symbol == "O"][:MAX_SITES]
        jobs = ([("dE_H", "H", i) for i in oxy + metal]
                + [("dE_OH", "OH", i) for i in metal]
                + [("dE_CO", "CO", i) for i in metal]
                + [("dE_vacO", None, i) for i in oxy])
        for name, species, i in jobs:
            key = f"{name} site{i} on {best['key']}"
            if cache.get(key) is not None:
                continue
            if species is None:
                a = slab.copy()
                del a[i]
            else:
                a = with_adsorbate(slab, i, species)
            ar, e, conv, fm, n = relax(a, calc)
            # an adsorbate that left the surface is not an adsorbed state
            bound = True
            if species is not None:
                nads = len(ar) - len(slab)
                dmin = min(ar.get_distance(len(slab) + j, k, mic=True)
                           for j in range(nads) for k in range(len(slab)))
                bound = bool(dmin < 2.8)
            cache.put(key, descriptor=name, site=int(i), site_element=slab[i].symbol,
                      energy=e, value_eV=e - e_slab, converged=conv, fmax=fm,
                      steps=n, bound=bound)
            print(f"  {oxide} {name} on {slab[i].symbol}{i}: {e - e_slab:+.3f} eV "
                  f"conv={conv} bound={bound}", flush=True)
        print(f"{oxide}: done in {time.time() - t0:.0f} s, slab {best['key']}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], set(sys.argv[4:]) or None)
