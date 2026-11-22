"""Oxide screening page: surface descriptors of oxide catalysts, where each value
came from, and whether a model was inside its training domain."""
import streamlit as st

import ui_common as ui

c = ui.ctx()

from co2dash.descriptors import (DescriptorError, TEMPLATE_CSV, builtin_table_path,
                                 by_surface, coverage, load_descriptor_table,
                                 window_rank)
from co2dash.reactions import get_route

REQUIRED = get_route("methanol_thermal").descriptors
NAMES = {"dE_vacO": "removing one surface O", "dE_H": "adding H",
         "dE_OH": "adding OH", "dE_CO": "adding CO"}
FLAG = {True: "inside", False: "extrapolation", None: "not assessed"}

st.title("Oxide screening")
st.caption("Surface descriptors of oxide catalysts, with where each value "
           "came from and whether a model was inside its training domain. "
           "Nothing is computed while you use this page: the values come from "
           "the built-in table or from the file you upload.")
up = c["descriptors"]
use_builtin = False
if up is None:
    use_builtin = st.toggle(
        "Show the built-in table: 9 oxides computed with a public model",
        value=True, key="desc_builtin",
        help="Upload your own table in the sidebar (section 3) to replace it.")
if up is None and not use_builtin:
    st.info("Upload a descriptor table (.csv) in the sidebar (section 3).",
            icon=":material/upload_file:")
    st.markdown(
        "One row per surface and descriptor, energies in eV. The route asks "
        "for: " + ", ".join(f"`{k}` ({NAMES[k]})" for k in REQUIRED) + ".\n\n"
        "- `origin`: `DFT`, `ML` or `LITERATURE`\n"
        "- `method`: functional and U, or model name, version and task\n"
        "- `source`: DOI, dataset id, or the file the value came from\n"
        "- `in_domain`: `yes`, `no`, or blank for not assessed")
    st.download_button("Download empty template (.csv)", TEMPLATE_CSV,
                       "oxide_descriptors_template.csv", "text/csv",
                       icon=":material/download:", on_click="ignore")
    st.stop()
try:
    if up is not None:
        text, name = up.getvalue().decode("utf-8-sig"), up.name
    else:
        with open(builtin_table_path(), encoding="utf-8") as fh:
            text, name = fh.read(), "built-in table"
    records, warns = load_descriptor_table(text)
except (DescriptorError, UnicodeDecodeError, OSError) as exc:
    st.error(f"**The descriptor table was not used.** {exc}",
             icon=":material/error:")
    st.stop()
if up is None:
    st.warning(
        "**Computed with a machine-learned potential, not with DFT, and not "
        "adsorption energies.** UMA-S-1.2.1 (task oc22), one clean facet per "
        "oxide. Each column is a total-energy difference with no gas-phase "
        "reference, so it is offset by an unknown constant: compare values "
        "down a column, never across columns, and never quote one as an "
        "adsorption or vacancy-formation energy. On OC22 materials the model "
        "had not seen, its error for these adsorbates is 0.14–0.23 eV on "
        "average with larger outliers (the `std` column). Removing an oxygen "
        "atom was not benchmarked at all. Adding these descriptors to the "
        "literature yield model did **not** improve it by the criteria fixed "
        "in advance. Details: `docs/OXIDE_DESCRIPTORS.md`.",
        icon=":material/warning:")
for w in warns:
    st.warning(w, icon=":material/warning:")
if "SYNTHETIC" in name.upper() or any("SYNTHETIC" in r.source.upper()
                                         for r in records):
    st.warning("**Synthetic test data.** This table exercises the software "
               "and says nothing about any real surface.",
               icon=":material/science_off:")

surfaces = by_surface(records)
cov = coverage(records, REQUIRED)
with st.container(horizontal=True):
    st.metric("Surfaces", len(surfaces), border=True)
    st.metric("With all four descriptors", sum(r["complete"] for r in cov),
              border=True)
    st.metric("Values that are extrapolations",
              sum(r.in_domain is False for r in records), border=True)
    st.metric("Values with domain not assessed",
              sum(r.in_domain is None for r in records), border=True)

t_val, t_cov, t_rank = st.tabs(["Values", "Coverage", "Rank by your target windows"])
with t_val:
    st.dataframe([{"surface": r.surface, "descriptor": r.descriptor,
                   "value (eV)": r.value_ev,
                   "std (eV)": r.std_ev, "origin": r.origin,
                   "training domain": FLAG[r.in_domain],
                   "method": r.method, "source": r.source} for r in records],
                 hide_index=True, width="stretch")
    st.caption("A blank std means none was supplied; none is invented. "
               "“inside” is a statement about the adsorbate only (it is one "
               "of the nine in OC22), not about this oxide or facet. “not "
               "assessed” means no rule here can decide: that is the case "
               "for removing an oxygen atom, which the benchmark does not "
               "cover.")
with t_cov:
    st.dataframe(cov, hide_index=True, width="stretch")
with t_rank:
    st.markdown("**Your hypothesis, not a model.** Give the range you "
                "believe a good catalyst has for one or more descriptors. "
                "Surfaces are ordered by their largest distance from those "
                "ranges.")
    present = sorted({r.descriptor for r in records})
    chosen = st.pills("Descriptors to use", present, selection_mode="multi",
                      default=[], key="win_desc")
    windows = {}
    for k in chosen or []:
        vals = [r.value_ev for r in records if r.descriptor == k]
        c1, c2 = st.columns(2)
        lo = c1.number_input(f"{k}: low (eV)", value=float(min(vals)), step=0.05,
                             key=f"lo_{k}")
        hi = c2.number_input(f"{k}: high (eV)", value=float(max(vals)), step=0.05,
                             key=f"hi_{k}")
        if hi < lo:
            st.warning(f"{k}: high is below low; this descriptor is ignored.")
        else:
            windows[k] = (lo, hi)
    if windows:
        st.dataframe(window_rank(records, windows), hide_index=True, width="stretch")
        st.caption("Score 0 means inside every range. A surface missing a "
                   "chosen descriptor is listed last and not scored. The "
                   "starting ranges are just the span of your data.")
    else:
        st.info("Choose at least one descriptor.", icon=":material/tune:")
st.caption("This page does not change the verdict. No relation between these "
           "descriptors and conversion, selectivity or cost is built in: it "
           "would have to be calibrated on measured catalysts, and none has "
           "been.")
