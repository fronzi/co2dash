"""Shared presentation helpers for the co2dash pages. No scientific logic here:
formatting, the verdict's visual encoding, and access to the run context that
the entry point builds once per rerun."""
from __future__ import annotations

from typing import Optional

import numpy as np
import streamlit as st

from co2dash.decision import (FEASIBLE, MARGINAL, NOT_CLIMATE_POSITIVE,
                              NOT_FEASIBLE)

# Verdict encoding: colour AND icon AND the words themselves, so the meaning
# never rests on colour alone.
VERDICT_STYLE = {
    FEASIBLE: ("green", ":material/check_circle:"),
    MARGINAL: ("orange", ":material/balance:"),
    NOT_FEASIBLE: ("red", ":material/trending_up:"),
    NOT_CLIMATE_POSITIVE: ("red", ":material/block:"),
}

VERDICT_MEANING = {
    FEASIBLE: "Removes CO₂ and, more likely than not, does so below the carbon price.",
    MARGINAL: "Removes CO₂; a minority (15–50%) of plausible cases are below the carbon price.",
    NOT_FEASIBLE: "Removes CO₂, but under 15% of plausible cases are below the carbon price.",
    NOT_CLIMATE_POSITIVE: "More likely than not to emit more CO₂ than it stores. "
                          "Cost is not the question yet.",
}


def ctx() -> dict:
    """The run context built by the entry point (scenario, assessment, inputs)."""
    return st.session_state["ctx"]


def usd_per_t(x: Optional[float]) -> str:
    if x is None or not np.isfinite(x):
        return "not defined"
    return f"{x:,.0f}"


def opt(x: Optional[float], fmt: str, none: str = "none") -> str:
    return none if x is None or not np.isfinite(x) else fmt.format(x)


def verdict_badge(verdict: str) -> None:
    color, icon = VERDICT_STYLE[verdict]
    st.badge(verdict, icon=icon, color=color)


def provenance_note(c: dict) -> None:
    """Which performance inputs are model-derived and which are assumed."""
    if c.get("thermal"):
        st.caption("Origin of the performance inputs — **all assumed by you** "
                   "(levers or scenario file): conversion, selectivity, "
                   "space-time yield and catalyst lifetime. No number on this "
                   "page comes from a catalyst model; the *Oxide screening* page "
                   "shows surface descriptors but does not turn them into "
                   "performance.")
        return
    origin = c["kpi_origin"]
    dft = sorted(k for k, v in origin.items() if v == "DFT")
    assumed = sorted(k for k, v in origin.items() if v != "DFT")
    if c["chain_unsourced"]:
        st.error(
            "**These numbers are not quotable.** The cell voltage comes from a "
            "limiting potential fixed by an anchor with no source. The anchor "
            "adds one constant to every U_L, so the abatement cost moves rigidly "
            "with a value nobody has cited. Rankings between compositions are "
            "unaffected. Give a cited anchor, or your own gas-phase reference "
            "energies in absolute mode.", icon=":material/report:")
    if dft:
        st.caption(f"Origin of the performance inputs — **model-derived (DFT "
                   f"surrogate):** {', '.join(dft)} ({c['chain_label']}). "
                   f"**Assumed by you:** {', '.join(assumed)}. Faradaic efficiency "
                   f"is never predicted.")
    else:
        st.caption("Origin of the performance inputs — **all assumed by you** "
                   "(levers or scenario file). No number on this page comes from "
                   "a catalyst model. The *Catalyst discovery* page can derive "
                   "the cell voltage from a DFT workbook.")
