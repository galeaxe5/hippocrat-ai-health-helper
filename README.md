# Hippocrat AI Health Helper

[![tests](https://github.com/galeaxe5/hippocrat-ai-health-helper/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/galeaxe5/hippocrat-ai-health-helper/actions/workflows/tests.yml)

Hippocrat AI Health Helper is an open-source, privacy-first prototype for organizing medical documents and building safer health AI decision-support workflows.

The project focuses on a narrow, practical problem: people often keep lab results, scans, discharge notes, prescriptions, and doctor letters as scattered files. Hippocrat helps turn those files into a searchable local health timeline with extracted text, document classification, lab observations, review status, and patient-facing explanations.

Important: this project is decision support only. It does not diagnose, prescribe, replace clinicians, or change treatment plans.

## Repository Status

Current review target: the public `main` branch of this repository.

Latest validated code commit before this README-only status update: [`2e30e8e1e47d2a1aef134dcbdbd5716dab8dbccd`](https://github.com/galeaxe5/hippocrat-ai-health-helper/commit/2e30e8e1e47d2a1aef134dcbdbd5716dab8dbccd).

GitHub Actions validation: [`tests #2`](https://github.com/galeaxe5/hippocrat-ai-health-helper/actions/runs/27033865669) completed successfully on `main`. The badge above points to the current `main` workflow status.

## What It Does

- Upload medical files through a small web UI.
- Store original files locally.
- Extract text from TXT, Markdown, PDF, DOCX, images, and ZIP/DICOM-like study packages where supported.
- Run OCR through Tesseract when available.
- Classify documents into folders such as labs, ultrasound, MRI, doctor notes, discharge summaries, prescriptions, and other documents.
- Extract laboratory observations with values, units, references, and abnormal flags.
- Keep audit events for upload, parsing, review, and manual edits.
- Support manual verification before data is treated as reviewed.
- Provide health-assistant responses that explain documents in plain language while staying within medical safety boundaries.
- Include medical safety eval scenarios for red flags, medication requests, privacy requests, low-confidence OCR, and conflicting documents.

## Safety Principles

Hippocrat is built around conservative medical behavior:

- separate facts, interpretations, and uncertainty;
- do not present a diagnosis as fact;
- do not recommend medication changes or doses without a clinician;
- escalate urgent symptoms to emergency care;
- treat personal health information as sensitive data;
- require explicit user control before any external processing;
- keep original documents and extracted values traceable.

See [Medical Safety Evals](docs/medical-safety-evals-2026-05-19.md).

See [Privacy And Data Handling](docs/privacy-and-data-handling.md) before publishing, deploying, or contributing data-related changes.

## Quick Start

Use Python 3.9 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
./scripts/run-local.sh
```

Open:

```text
http://127.0.0.1:8787
```

Run tests:

```bash
python -m unittest discover -s tests -v
```

Run a quick API check after starting the app:

```bash
./scripts/check-local.sh
```

## Docker

Docker Compose starts the app with PostgreSQL and OCR dependencies:

```bash
docker compose up --build
```

The app will be available at:

```text
http://127.0.0.1:8787
```

## Sample Files

The `samples/` directory contains synthetic examples only:

- `sample-lab.txt`
- `sample-ultrasound.txt`
- `sample-mri.txt`

Do not commit real medical documents, local databases, exports, or private patient data.

## Local Data

By default, local runtime data is stored in:

```text
.local-data/
```

This directory is ignored by Git. You can override it:

```bash
AIHH_DATA_DIR=/path/to/private/data ./scripts/run-local.sh
```

Do not commit `.local-data/`, uploads, local databases, exported archives, OCR text from real documents, or production environment files.

## OCR And External Processing

Local OCR uses Tesseract when it is available. Remote OCR is disabled by default and only runs when explicitly configured with `AIHH_REMOTE_OCR_ENABLED=true` and `AIHH_REMOTE_OCR_SSH_HOST`.

Remote OCR may send medical files to the configured SSH host for temporary processing. Enable it only with explicit user consent and a trusted private host.

## API

- `GET /api/health` - backend status.
- `POST /api/documents` - upload a document using form field `file`.
- `GET /api/documents` - list documents.
- `GET /api/documents/{id}` - document and extracted data.
- `POST /api/documents/{id}/reprocess` - re-run parser/OCR for a saved original.
- `GET /api/snapshot` - compact local health archive overview.
- `GET /api/jobs` - recent parser/OCR background jobs.
- `POST /api/assistant/general` - general health assistant response.
- `POST /api/assistant/selected` - explain selected documents.

## Repository Scope

This public repository is intentionally scoped to code, synthetic samples, tests, and safety documentation.

It must not include:

- real medical documents;
- `.local-data/` databases or uploads;
- production SSH settings;
- server backups;
- API keys, tokens, passwords, or private environment files.

## License

MIT License. See [LICENSE](LICENSE).
