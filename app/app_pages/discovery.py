"""Oxide screening page: surface descriptors of oxide catalysts, where each value
came from, and whether a model was inside its training domain."""
import streamlit as st

import ui_common as ui

c = ui.ctx()

from co2dash.descriptors import (DescriptorError, TEMPLATE_CSV, builtin_table_path,
                                 by_surface, coverage, elements_of,
                                 load_descriptor_table, oc22_dft_table_path,
                                 window_rank)
from co2dash.reactions import get_route

REQUIRED = get_route("methanol_thermal").descriptors
NAMES = {"dE_vacO": "removing one surface O", "dE_H": "adding H",
         "dE_OH": "adding OH", "dE_CO": "adding CO"}
FLAG = {True: "inside", False: "extrapolation", None: "not assessed"}
OC22 = "OC22 DFT: 3,032 oxides"
UMA = "UMA model: 9 oxides"

st.title("Oxide screening")
st.caption("Surface descriptors of oxide catalysts, with where each value "
           "came from. Nothing is computed while you use this page: the values "
           "come from a built-in table or from the file you upload.")


@st.cache_data(show_spinner="Reading the descriptor table", max_entries=4)
def _parse(text: str):
    return load_descriptor_table(text)


up = c["descriptors"]
source = None
if up is None:
    source = st.segmented_control(
        "Built-in table", [OC22, UMA, "None"], default=OC22, key="desc_source",
        help="Upload your own table in the sidebar (section 3) to replace it.")
if up is None and source in (None, "None"):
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
        path = oc22_dft_table_path() if source == OC22 else builtin_table_path()
        with open(path, encoding="utf-8") as fh:
            text, name = fh.read(), "built-in table"
    records, warns = _parse(text)
except (DescriptorError, UnicodeDecodeError, OSError) as exc:
    st.error(f"**The descriptor table was not used.** {exc}",
             icon=":material/error:")
    st.stop()
if up is None and source == OC22:
    st.warning(
        "**DFT values from a public dataset, not adsorption energies.** "
        "Extracted from OC22 (Tran et al., ACS Catal. 2023, CC BY 4.0; PBE+U "
        "as set by its authors); no calculation was run. Each value is a "
        "total-energy difference with no gas-phase reference, offset by an "
        "unknown constant per adsorbate: compare down one descriptor, never "
        "across descriptors. OC22 chose the oxides, facets and adsorbate "
        "sites; most values come from a single sampled site, which need not "
        "be the most stable. Relaxations where the adsorbate left the surface "
        "or broke apart are excluded (for CO about one in five, so surfaces "
        "that bind CO weakly are under-represented). 341 bulks are "
        "hypothetical structures. Several common catalysts (In₂O₃, CeO₂) "
        "have no values. There is no oxygen-vacancy descriptor. These "
        "descriptors did **not** improve the literature yield model. "
        "Details: `docs/OC22_DFT_TABLE.md`.", icon=":material/warning:")
if up is None and source == UMA:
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

# ------------------------------------------------------------------ filters
all_el = sorted({e for r in records for e in elements_of(r.formula)} - {"O"})
with st.container(border=True):
    f1, f2 = st.columns([3, 2])
    pick_el = f1.multiselect("Oxides containing (all of)", all_el, default=[],
                             key="desc_el", placeholder="any element")
    only = f2.toggle("Only these elements and O", value=False, key="desc_only",
                     help="Off: the oxide contains at least the chosen "
                          "elements. On: it contains nothing else.")
    query = f1.text_input("Formula contains", "", key="desc_q",
                          placeholder="e.g. ZnO, Zr, In2")
    present = sorted({r.descriptor for r in records})
    pick_d = f2.multiselect("Descriptors", present, default=[], key="desc_d",
                            placeholder="all")


def _keep(r) -> bool:
    els = set(elements_of(r.formula)) - {"O"}
    if pick_el and not set(pick_el) <= els:
        return False
    if only and pick_el and els != set(pick_el):
        return False
    if query and query.strip().lower() not in r.formula.lower():
        return False
    return not pick_d or r.descriptor in pick_d


n_all = len(records)
records = [r for r in records if _keep(r)]
if not records:
    st.info("No value matches these filters.", icon=":material/filter_alt_off:")
    st.stop()
if len(records) < n_all:
    st.caption(f"{len(records):,} of {n_all:,} values match the filters.")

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

t_surf, t_val, t_cov, t_rank = st.tabs(["By surface", "Values", "Coverage",
                                       "Rank by your target windows"])
with t_surf:
    cols = sorted({r.descriptor for r in records})
    rows = []
    for surf, d in by_surface(records).items():
        any_r = next(iter(d.values()))
        rows.append({"oxide": any_r.formula, "facet": any_r.facet,
                     "surface": surf, **{k: (round(d[k].value_ev, 3) if k in d else None)
                                         for k in cols}})
    rows.sort(key=lambda x: (x["oxide"], x["facet"], x["surface"]))
    st.dataframe(rows, hide_index=True, width="stretch",
                 column_config={k: st.column_config.NumberColumn(f"{k} (eV)", format="%.3f")
                                for k in cols})
    st.caption("One row per surface, one column per descriptor, in eV. “None” "
               "means the table has no value for that surface, not zero.")
with t_val:
    st.dataframe([{"surface": r.surface, "descriptor": r.descriptor,
                   "value (eV)": r.value_ev,
                   "std (eV)": r.std_ev, "origin": r.origin,
                   "training domain": ("not applicable (DFT)" if r.origin == "DFT"
                                       else FLAG[r.in_domain]),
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
