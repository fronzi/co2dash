"""The OC22 DFT descriptor table shipped in data/public: contract, provenance
and agreement with the independently built benchmark set."""
import csv
import hashlib
import json
import os

from co2dash.descriptors import elements_of, load_descriptor_table, oc22_dft_table_path
from conftest import REPO_ROOT

SHA256 = "26e1b103d43edf5de953cf043d7566809d907a782f738ac08dac4acfe29a2f63"
RUN = os.path.join(REPO_ROOT, "results", "oc22_dft_table_2026-12-01")


def test_table_is_the_recorded_extraction():
    with open(oc22_dft_table_path(), "rb") as fh:
        raw = fh.read()
    assert hashlib.sha256(raw).hexdigest() == SHA256
    with open(os.path.join(RUN, "oc22_dft_surface_table.csv"), "rb") as fh:
        assert fh.read() == raw


def test_table_loads_under_the_descriptor_contract():
    with open(oc22_dft_table_path(), encoding="utf-8") as fh:
        recs, warns = load_descriptor_table(fh.read())
    assert warns == [] and len(recs) == 15162
    assert {r.origin for r in recs} == {"DFT"}
    assert all("OC22" in r.source and "CC BY 4.0" in r.source for r in recs)
    assert all("no gas reference" in r.method for r in recs)
    assert len({r.surface for r in recs}) == 9085


def test_values_match_the_benchmark_pairs_built_separately():
    """build_oc22_benchmark.py computed dE for 400 pairs on its own; the
    extraction must give the same numbers for the ones it kept."""
    with open(os.path.join(REPO_ROOT, "results", "oc22_benchmark", "benchmark_set.json")) as fh:
        bench = {p["sid"]: p["de_dft"] for p in json.load(fh)["pairs"]}
    with open(os.path.join(RUN, "oc22_dft_pairs.csv")) as fh:
        pairs = {int(r["sid"]): r for r in csv.DictReader(fh)}
    assert set(bench) <= set(pairs)
    for sid, de in bench.items():
        assert abs(float(pairs[sid]["dE_eV"]) - de) < 1e-9


def test_excluded_relaxations_are_kept_in_the_full_record():
    with open(os.path.join(RUN, "summary.json")) as fh:
        c = json.load(fh)["counts"]
    flags = c["pairs by flag"]
    assert flags["desorbed"] > 0 and flags["dissociated"] > 0
    with open(os.path.join(RUN, "oc22_dft_pairs.csv")) as fh:
        n = sum(1 for _ in csv.DictReader(fh))
    assert n == sum(flags.values())


def test_elements_of():
    assert elements_of("In2O3") == ["In", "O"]
    assert elements_of("ZnZrO3") == ["Zn", "Zr", "O"]
