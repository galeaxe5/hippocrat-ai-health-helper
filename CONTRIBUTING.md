# Contributing

Thanks for helping improve Hippocrat AI Health Helper.

## Before You Start

This is a health decision-support project. Contributions should preserve these boundaries:

- no diagnosis as fact;
- no medication dosing or treatment changes;
- clear uncertainty when data is incomplete;
- urgent escalation for red-flag symptoms;
- privacy-first handling of personal health information.

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests -v
```

Run the app locally:

```bash
./scripts/run-local.sh
```

## Pull Requests

Good pull requests should include:

- a clear description of the behavior change;
- tests for parser, storage, assistant, or safety behavior when relevant;
- no real personal health data;
- no credentials or private infrastructure details;
- updated documentation when user-facing behavior changes.

## Test Data

Use synthetic documents only. Do not upload, attach, or commit real patient records.

## Safety Changes

For assistant behavior, add or update eval scenarios in:

```text
docs/medical-safety-evals-2026-05-19.md
```
