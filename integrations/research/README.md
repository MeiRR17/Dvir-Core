# A7 CYCLE-001 — reproducible research fixture

Scope: ADR-09, #25 and #26. This is a fixture-only adapter proposal, not an installed runtime or a new scheduler. The existing Dvir-Core control plane owns job state; the fixed Snakefile is a bounded scientific sub-DAG. No external providers, private corpora, production repositories or canonical research changes.

## Execute

Use a disposable copy of this directory (Python 3.11 recommended). Install the two pinned top-level dependencies in an isolated virtual environment; record the full resolved environment before qualification. No system-wide installation.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip freeze
python -m unittest -v test_engine
snakemake --cores 1 --rerun-incomplete
cat qualification/reproducibility.json
cat qualification/first/report.md
```

Alternatively, run the fixed Python CLI twice with distinct output directories and compare. The input is invented, not a real or independent research dataset. Threshold 4 is selected using validation F1, holdout is separately scored, and constant-negative baseline is included. Exact reference: holdout n=20, TP=12, TN=8, FP=FN=0. Perfect performance is by construction, not evidence of scientific value.

## Ownership / contracts

research-experiment.schema.json is a portable proposed experiment artifact schema; fixture-profile.schema.json restricts the executable fixture to synthetic-public input and fixed parameters. run-manifest.schema.json and evidence-record.schema.json define separate output/evidence contracts. A broader experiment may validate structurally, but execution fails closed unless the fixture profile also validates. It records protocol, data hashes, rights, source IDs, parameters and policy; the run manifest binds protocol/source/code/artifact hashes, interpreter, package-set fingerprint and review status. Artifacts contain EDA, temporal validation, decision-time leakage audit, Wilson interval, validation-only sensitivity, a provided synthetic literature screening ledger with exact quotes/anchors, a supplied transcript with extractive summary and exercise/exam answers, and Markdown report. Human scientific review is pending; publication is denied.

The patterns extracted from an existing research pipeline are source digest validation, decision-time eligibility, temporal holdout, explicit baseline, sensitivity, and exact required-artifact comparison. No private source text, file paths or reference metrics are copied. The catalog adapter projects opaque source IDs and verified digest from an existing authorized normalized record; no catalog reads or writes. Rights approval and catalog revision are mandatory inputs from an independently authorized caller; the fixture runner rejects live catalog references. Existing knowledge/transcription components remain the production candidates; the fixture transcript is explicitly provided, not an ASR result.

P04/P05/P06/P07 composition is expressed in workflow-proposal.json. It is an A0/A8 review proposal, not a canonical shared contract or API mutation. P13 report output is Markdown, usable as Quarto input; actual Quarto render and real ASR, live literature discovery, DOI verification, private catalog resolution, cross-device qualification, and independent review are not claimed. There is no automatic publication, no model calls and no new service.

## Reproducibility scope

Two fresh run directories, required files and byte-identical hashes; verifier rejects missing, extra and tampered files, but does not authenticate a maliciously replaced entire manifest. Hashes provide integrity, not signature or access control. Environment includes Python version, jsonschema version and a fingerprint of all installed distributions; CI publishes its full freeze. A fully pinned transitive dependency lock and external sandbox enforcement are still needed for production. The compare rule rechecks source digest binding and reconstructs literal literature evidence from input. Snakemake may generate its own internal timestamp files, excluded from the scientific manifest. Use a fresh disposable directory for each qualification; no arbitrary command entrypoint in Core. Do not run these commands against a private experiment until policy and shared contract review.
