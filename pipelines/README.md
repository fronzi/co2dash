# Pipelines: public-model benchmark and oxide descriptors

Offline scripts. The app does not run them; it reads their outputs.
Results and their reading: `docs/OXIDE_DESCRIPTORS.md`.

Environments (kept apart because the two models need incompatible libraries):

    .venv-uma    fairchem-core, lmdb, torch_geometric, mp-api   (UMA; gated weights)
    .venv-mace   mace-torch                                      (MACE, MIT)

Order:

    # data: OC22 IS2RE-total (109 MB) and metadata into data/external/oc22/
    .venv-uma/bin/python pipelines/build_oc22_benchmark.py   data/external/oc22 results/oc22_benchmark
    .venv-uma/bin/python pipelines/export_oc22_structures.py data/external/oc22 results/oc22_benchmark
    .venv-mace/bin/python pipelines/run_oc22_benchmark.py results/oc22_benchmark mace-mpa-0
    .venv-uma/bin/python  pipelines/run_oc22_benchmark.py results/oc22_benchmark uma-s-1p2p1-oc22
    python pipelines/analyse_oc22_benchmark.py results/oc22_benchmark <model>

    .venv-uma/bin/python pipelines/fetch_mp_bulks.py data/external/mp
    .venv-uma/bin/python pipelines/compute_oxide_descriptors.py data/external/mp results/oxide_descriptors uma-s-1p2p1-oc22
    python pipelines/export_descriptor_table.py results/oxide_descriptors/uma-s-1p2p1-oc22_v2 \
        results/oc22_benchmark/summary_uma-s-1p2p1-oc22.json data/external/mp/bulks.json \
        results/oxide_descriptors/uma-s-1p2p1-oc22_v2/descriptor_table_exported.csv
    python pipelines/descriptor_yield_experiment.py results/oxide_descriptors/uma-s-1p2p1-oc22_v2 <out.json>

Every step caches and resumes; nothing is overwritten. `oc22_io.py` reads the
OC22 pickles through an allow-list unpickler. `results/oxide_descriptors/uma-s-1p2p1-oc22/`
(no suffix) is the first CeO2 trial, superseded by `_v2` and kept as a record.
