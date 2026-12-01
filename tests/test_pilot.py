"""Pilot-laboratory intake: reading, checks against equilibrium, summaries."""
import os

import pytest

from co2dash.pilot import PilotError, read_pilot_table, scenario_for, summarise
from co2dash.validation_thermal import jrc_scenario
from conftest import REPO_ROOT

KIT = os.path.join(REPO_ROOT, "examples", "test_kit", "SYNTHETIC_pilot_measurements.csv")


def _read():
    with open(KIT) as fh:
        return read_pilot_table(fh.read())


def test_rows_are_read_checked_and_rejected_with_reasons():
    rows, rejected, warns = _read()
    assert len(rows) == 7
    assert rejected == [(9, "co2_conversion is empty")]
    assert any("read as percent" in w for w in warns)


def test_above_equilibrium_is_flagged_not_dropped():
    rows, _, _ = _read()
    c = [r for r in rows if r.catalyst_id == "SYN-C"]
    assert c and c[0].flags == ["above equilibrium"]
    assert c[0].per_pass > c[0].equilibrium_limit


def test_summary_uses_the_most_measured_condition_and_reports_spread():
    rows, _, _ = _read()
    s = {x.catalyst_id: x for x in summarise(rows)}
    a = s["SYN-A"]
    assert (a.temperature_k, a.n_at_condition, a.n_rows, a.n_conditions) == (553.0, 3, 4, 2)
    assert a.co2_conversion == pytest.approx((0.080 + 0.076 + 0.071) / 3)
    assert a.co2_conversion_sd is not None and a.conversion_first_last_tos[0] == 5.0
    assert s["SYN-B"].conversion_first_last_tos is None      # replicates, one time
    assert s["SYN-C"].co2_conversion_sd is None               # single row


def test_scenario_for_uses_measured_values():
    rows, _, _ = _read()
    a = next(x for x in summarise(rows) if x.catalyst_id == "SYN-A")
    sc = scenario_for(jrc_scenario(), a)
    assert sc.co2_conversion == pytest.approx(a.co2_conversion)
    assert sc.space_time_yield == pytest.approx(a.sty_kg_kg_h)
    assert sc.reactor_temperature_k == 553.0


@pytest.mark.parametrize("text, msg", [
    ("", "empty"), ("catalyst_id,temperature_k\nx,500\n", "missing column"),
])
def test_unreadable_tables_raise(text, msg):
    with pytest.raises(PilotError, match=msg):
        read_pilot_table(text)


def test_out_of_range_rows_are_rejected():
    t = ("catalyst_id,temperature_k,pressure_bar,h2_co2,co2_conversion,selectivity\n"
         "a,1200,50,3,0.1,0.8\nb,520,50,3,150,0.8\n")
    rows, rej, _ = read_pilot_table(t)
    assert not rows and len(rej) == 2
