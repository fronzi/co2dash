"""Report and export page: take the analysis out of the application."""
import csv
import io
import json
import re

import streamlit as st

from co2dash import (build_manifest, decision_brief, export_bundle,
                     scenario_to_yaml)
import ui_common as ui

c = ui.ctx()
a, base, registry = c["assessment"], c["base"], c["registry"]

st.title("Report and export")
st.caption("A decision brief for people, a manifest for machines, and the "
           "scenario in a form the app reads back. Everything is built from the "
           "numbers on screen; nothing is recomputed with a second formula.")


def _rows_csv(rows) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


title = st.text_input("Title of the analysis", value=c["label"], max_chars=120)
rec = st.session_state.get("rec")
rec_steps = rec["steps"] if rec and rec["for"] == a.to_dict() else None
include_rec = st.checkbox(
    "Include the recommended next steps", value=rec_steps is not None,
    disabled=rec_steps is None,
    help="Available after pressing Analyse on the Decision page for the current inputs.")

import dataclasses
labelled = dataclasses.replace(a, label=title)
manifest = build_manifest(labelled, base, inputs=c["files"], kpi_origin=c["kpi_origin"],
                          warnings=c["warnings"], registry=registry)
from co2dash.headroom import catalyst_headroom, headroom_markdown
_hr = catalyst_headroom(base, c["carbon_price"], current=a, n_mc=a.n_mc, seed=a.seed,
                        distributions=a.distributions)
manifest["catalyst_headroom"] = _hr.to_dict()
brief = decision_brief(labelled, base, manifest,
                       recommendation_steps=rec_steps if include_rec else None)
brief = brief.rstrip("\n") + "\n\n" + headroom_markdown(_hr, c["carbon_price"] * 1000)

extra = {}
for key, fname in (("compare_rows", "comparison_saved_scenarios.csv"),
                   ("region_rows", "comparison_grid_regions.csv"),
                   ("measured_rows", "comparison_measured_catalysts.csv"),
                   ("pilot_rows", "pilot_catalysts.csv")):
    rows = st.session_state.get(key)
    if rows:
        extra[fname] = _rows_csv(rows)
bundle = export_bundle(labelled, base, manifest, brief, registry=registry, extra_files=extra)
stem = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")[:50] or "co2dash"

with st.container(border=True):
    st.markdown("**Download**")
    with st.container(horizontal=True):
        st.download_button("Complete bundle (.zip)", bundle, f"{stem}_bundle.zip",
                           "application/zip", type="primary",
                           icon=":material/folder_zip:", on_click="ignore")
        st.download_button("Decision brief (.md)", brief, f"{stem}_brief.md",
                           "text/markdown", icon=":material/article:", on_click="ignore")
        st.download_button("Scenario (.yaml)", scenario_to_yaml(base, registry),
                           f"{stem}_scenario.yaml", "application/x-yaml",
                           icon=":material/tune:", on_click="ignore")
        st.download_button("Run manifest (.json)",
                           json.dumps(manifest, indent=2, ensure_ascii=False),
                           f"{stem}_manifest.json", "application/json",
                           icon=":material/data_object:", on_click="ignore")
    st.caption(
        "The bundle holds the brief, the manifest, the scenario, the Monte-Carlo "
        "percentiles, a SHA-256 list"
        + (f", and {len(extra)} comparison table(s) from the Compare page" if extra else "")
        + f". Run `{manifest['run_id']}`; the identifier and timestamp are new "
          f"each time this page is redrawn.")
    if c["revision"]["status"] != "clean":
        st.caption(f"Code revision: {c['revision']['commit'][:10]} — "
                   f"{c['revision']['status']}. Recorded in the manifest.")

if c["warnings"]:
    st.warning("Recorded in the report: " + " · ".join(c["warnings"]),
               icon=":material/flag:")

st.subheader("Preview of the decision brief", anchor=False)
with st.container(border=True):
    st.markdown(brief)
with st.expander("Run manifest"):
    st.json(manifest, expanded=1)
