# Public data used by co2dash

`suvarna2022_methanol_sty.xlsx` — 1234 measurements of methanol space-time yield
from thermocatalytic CO2 hydrogenation, curated from 109 publications.

- Source: M. Suvarna, T. P. Araújo, J. Pérez-Ramírez, *A generalized machine
  learning framework to predict the space-time yield of methanol from
  thermocatalytic CO2 hydrogenation*, Appl. Catal. B 315, 121530 (2022).
- Record: Zenodo, doi:10.5281/zenodo.6541445, file
  `Curated data_1234 datapoints.xlsx`, downloaded 2026-11-21.
- Licence: Creative Commons Attribution 4.0 (as stated on the Zenodo record).
- Unmodified. sha256
  `c7cc01236953af18cdabebaf5ccf24efb3b59e940962fc4707ac221c62f99cb9`.
  `co2dash.performance.load_dataset` refuses a file with another hash.

Do not edit the file. Corrections go in code, with a record of what was changed.

`TheMeCat_v1.csv` — 821 measurements of CO2 conversion, methanol selectivity,
yield and space-time yield from 52 publications (the file has 1124 lines, 303
empty).

- Source: A. Toldy, O. Krejčí, A. Santasalo-Aarnio, P. Rinke, P. Pisal,
  *TheMeCat: Dataset of Thermocatalytic Conversion of CO2 to Methanol*,
  Sci. Data (2025), doi:10.1038/s41597-025-06482-8.
- Record: Zenodo, doi:10.5281/zenodo.17085762, version 1.0, downloaded
  2026-11-22.
- Licence of the DATA: Creative Commons Attribution 4.0 (Zenodo record). The
  article itself is CC BY-NC-ND 4.0; nothing from the article is reproduced.
- Unmodified. sha256
  `46000f00323ac64a79f63777e54c05634e83d1a6476176c8b6569122bd03dfbd`.

The UMA descriptor table for nine oxides was moved to
`results/oxide_descriptors/uma-s-1p2p1-oc22_v2/descriptor_table_exported.csv`
on 2026-12-01; the app uses only the OC22 DFT table below.

`oc22_dft_surface_table.csv` — 15,162 DFT values for 9,085 surfaces of 3,032
oxides, extracted (no calculation) from OC22 IS2RE-total.

- Source: R. Tran et al., ACS Catal. 13, 3066 (2023),
  doi:10.1021/acscatal.2c05426. Licence of the data: CC BY 4.0.
- Derived, not the original files: built by
  `pipelines/build_oc22_dft_table.py`; rules and limits in
  `docs/OC22_DFT_TABLE.md`. sha256
  `26e1b103d43edf5de953cf043d7566809d907a782f738ac08dac4acfe29a2f63`.
