# Third-party components and their licences

What co2dash uses that it does not own, and on what terms. Read from each
project's own licence text or package metadata on 2026-11-21. This is an
engineering record, not legal advice: have it reviewed before any sale.

## Software libraries

All are permissive and allow commercial use with attribution. None is copied
into this repository; they are installed as dependencies.

| library | licence | used for |
|---|---|---|
| NumPy, SciPy, pandas, scikit-learn | BSD-3-Clause | numerics, tables, the yield model |
| SALib, PyYAML, openpyxl, plotly | MIT | sensitivity, scenario files, spreadsheets, charts |
| Streamlit, requests | Apache-2.0 | the application, HTTP |
| Authlib | BSD-3-Clause (as stated by the project; not re-read here) | sign-in |

Optional, not needed by the app: mp-api (modified BSD), pymatgen (MIT),
ASE (LGPL-2.1-or-later: usable as an unmodified dependency; do not copy its
source into this code base).

## Data shipped in this repository

| file | source | licence | note |
|---|---|---|---|
| `data/public/suvarna2022_methanol_sty.xlsx` | Suvarna, Araújo, Pérez-Ramírez, Appl. Catal. B 315, 121530 (2022); Zenodo doi:10.5281/zenodo.6541445 | CC BY 4.0 (Zenodo record) | unmodified; sha256 `c7cc0123…f99cb9`; attribution shown in the app |
| `data/public/TheMeCat_v1.csv` | Toldy et al., Sci. Data (2025), doi:10.1038/s41597-025-06482-8; Zenodo doi:10.5281/zenodo.17085762 v1.0 | CC BY 4.0 (Zenodo record). The ARTICLE is CC BY-NC-ND: do not reuse its text or figures | unmodified; sha256 `46000f00…03dfbd` |
| grid intensities in `energy.py` | sources cited per entry | as cited | static values |
| `results/oxide_descriptors/uma-s-1p2p1-oc22_v2/descriptor_table_exported.csv` | computed in this project with UMA-S-1.2.1 on Materials Project structures; not shipped in the app since 0.8.0 | see open question 5 | values produced by a model under the FAIR Chemistry License |
| `results/oc22_benchmark/structures.extxyz` | 778 structures from OC22 (Tran et al. 2023) | CC BY 4.0 | subset, converted to extxyz |
| `data/public/oc22_dft_surface_table.csv` and `results/oc22_dft_table_2026-12-01/` | energy differences derived from OC22 IS2RE-total DFT energies (Tran et al. 2023) | CC BY 4.0 | derived values; attribution in every row's `source` |

## Data and models referred to but not shipped

| item | licence, as read | consequence |
|---|---|---|
| OC22 dataset (Tran et al., ACS Catal. 2023) | CC BY 4.0 (fair-chem documentation) | may be used commercially with attribution |
| Materials Project | CC BY 4.0 (its Terms of Use) | same; cite the database version |
| fairchem code | MIT | free to use |
| UMA model weights (Meta) | FAIR Chemistry License v1, read from the Hugging Face licence page | see below |
| MACE-MP-0a/0b/0b2/0b3, MACE-MPA-0 | MIT (mace-foundations table) | free to use; trained on bulk crystals only |
| MACE-OMAT-0, MACE-MATPES, MACE-MH | ASL, an academic licence | do not use in a commercial product |

### UMA weights: what the licence text says

- It grants a "non-exclusive, worldwide, non-transferable, and royalty-free
  limited license" to "use, reproduce, distribute, copy, create derivative
  works of, and make modifications". The text read contains no non-commercial
  clause. The UMA paper calls the licence commercially permissive.
- Conditions: redistribution only under the same agreement, with a copy of it;
  publications must acknowledge the model; trade-control laws apply; the
  licence is non-transferable; Meta may modify the agreement and may terminate
  it on breach.
- The Acceptable Use Policy forbids, among other things, use related to
  "operation of critical infrastructure, transportation technologies, or heavy
  machinery", military and nuclear applications.
- The model card states: "Models are made accessible for commerical and
  non-commerical use under a permissive license" (text supplied by the account
  holder from the Hugging Face page, 2026-11-21).
- Access is gated: the account holder accepts the terms on Hugging Face. Access
  was requested and granted to the project owner's account on 2026-11-21.
- TO CHECK: the licence text shown at acceptance is dated "May 14, 2025"; the
  licence file page read earlier the same day showed "October 13, 2026". The
  clauses compared were the same. Which version is in force was not settled.
- The model card says UMA is not available in comprehensively sanctioned
  jurisdictions, nor in China, Russia and Belarus.
- Availability is geographically restricted according to Meta's pages; the
  exact list was not read from the licence itself.

## Licence of this code

Apache License 2.0, copyright 2026 Marco Fronzi (`LICENSE`, `NOTICE`), from
version 0.9.0. Earlier private versions (0.2.0 to 0.8.0) carried a proprietary
licence; the 0.1.x public release stays MIT.

## Open questions

1. **Ownership of this code.** No file here decides it. If any part was written
   under an employment contract or a grant, those terms govern, and they decide
   whether the copyright holder named in `LICENSE` and `NOTICE` may license it.
2. **`examples/THIRDPARTY_HEA-descriptors_ACScat.xlsx`** and
3. **`examples/THIRDPARTY_corpus_scidata2023.xls`.** Third-party research data
   kept on the developer's machine only: `.gitignore` excludes
   `examples/THIRDPARTY_*`, so they are not in this repository and not
   deployed. Their licences were NOT verified. Keep them out of any product
   until they are. The app does not need them.
4. **UMA.** No longer used by the app (0.8.0). The UMA weights are not in the
   repository. The nine-oxide UMA table and the benchmark results in
   `results/` are research records; if they are redistributed, the questions
   of the FAIR Chemistry License above (outputs or derivative works, the
   Acceptable Use Policy, non-transferability) still apply to them.
5. **The earlier MIT release (0.1.x).** It stays MIT.
