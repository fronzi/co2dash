"""Descriptor contract for oxide surfaces. Every energy below is a SYNTHETIC
software-test value: it says nothing about any real surface."""
import pytest

from co2dash.descriptors import (DescriptorError, adsorbate_of, coverage,
                                 load_descriptor_table, oc22_domain, window_rank)
from co2dash.reactions import get_route

HDR = ("material_id,formula,facet,termination,descriptor,value_eV,std_eV,origin,"
       "method,source,in_domain\n")
ML = '"uma-s-1p2p1, task oc22",SYNTHETIC test value,'
TABLE = HDR + (
    f"syn-1,AO2,(110),,dE_H,-0.30,0.05,ML,{ML}\n"
    f"syn-1,AO2,(110),,dE_CO,-0.80,,ML,{ML}\n"
    f"syn-1,AO2,(110),,dE_OH,0.10,,ML,{ML}\n"
    f"syn-1,AO2,(110),,dE_vacO,2.40,,ML,{ML}\n"
    f"syn-2,BO,(100),,dE_H,0.60,,DFT,PBE+U,SYNTHETIC test value,\n"
    f"syn-2,BO,(100),,dE_COOH,-0.20,,ML,{ML}\n")


def test_oc22_domain_rule_follows_the_adsorbate_set():
    assert adsorbate_of("dE_CO") == "CO" and adsorbate_of("dE_vacO") is None
    assert oc22_domain("dE_OH", "UMA task OC22")[0] is True
    assert oc22_domain("dE_COOH", "uma, task oc22")[0] is False
    assert oc22_domain("dE_vacO", "uma, task oc22")[0] is None      # not verified
    assert oc22_domain("dE_CO", "mace-mp-0b3")[0] is None        # no rule


def test_table_loads_and_flags_are_derived_not_assumed():
    recs, warns = load_descriptor_table(TABLE)
    assert len(recs) == 6 and warns == []
    d = {(r.material_id, r.descriptor): r for r in recs}
    assert d[("syn-1", "dE_H")].in_domain is True
    assert d[("syn-1", "dE_vacO")].in_domain is None
    assert d[("syn-2", "dE_COOH")].in_domain is False
    assert d[("syn-2", "dE_H")].in_domain is True                # direct DFT
    assert d[("syn-1", "dE_CO")].std_ev is None                  # not invented


def test_coverage_against_the_thermal_route():
    recs, _ = load_descriptor_table(TABLE)
    rows = {r["surface"]: r for r in coverage(recs, get_route("methanol_thermal").descriptors)}
    a = rows["AO2 (110) [syn-1]"]
    assert a["complete"] and a["domain not assessed"] == 1 and a["out of domain"] == 0
    b = rows["BO (100) [syn-2]"]
    assert not b["complete"] and "dE_vacO" in b["missing"]


def test_window_rank_uses_only_the_callers_windows():
    recs, _ = load_descriptor_table(TABLE)
    rows = window_rank(recs, {"dE_H": (-0.5, 0.0), "dE_CO": (-1.0, -0.5)})
    assert rows[0]["surface"].startswith("AO2") and rows[0]["score (eV)"] == 0.0
    assert rows[1]["score (eV)"] is None and "missing dE_CO" in rows[1]["note"]
    one = window_rank(recs, {"dE_H": (-0.5, 0.0)})
    assert one[1]["score (eV)"] == pytest.approx(0.6)


@pytest.mark.parametrize("bad, msg", [
    ("a,b\n1,2\n", "missing column"),
    (HDR, "no rows"),
    (HDR + "s,AO,(1),,dE_H,abc,,DFT,PBE,x,\n", "row 2"),
    (HDR + "s,AO,(1),,dE_H,0.1,,GUESS,PBE,x,\n", "origin"),
    (HDR + "s,AO,(1),,dE_H,0.1,,DFT,,x,\n", "method"),
    (HDR + "s,AO,(1),,dE_H,0.1,,DFT,PBE,x,\ns,AO,(1),,dE_H,0.2,,DFT,PBE,x,\n",
     "appears twice"),
])
def test_bad_tables_are_rejected_with_a_reason(bad, msg):
    with pytest.raises(DescriptorError, match=msg):
        load_descriptor_table(bad)


def test_a_claimed_in_domain_extrapolation_is_reported():
    _, warns = load_descriptor_table(
        HDR + f"s,AO,(1),,dE_OCHO,0.1,,ML,{ML}yes\n")
    assert warns and "extrapolation" in warns[0]
