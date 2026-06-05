# Privacy And Data Handling

Hippocrat AI Health Helper is designed for sensitive health data, but this public repository must not contain personal health information.

## Public Repository Boundary

The public repository may contain:

- application source code;
- database migrations;
- tests;
- synthetic sample documents;
- safety eval scenarios;
- documentation.

The public repository must not contain:

- real medical documents;
- OCR text from real documents;
- local SQLite databases;
- upload folders;
- exported archives;
- production `.env` files;
- SSH configs, private keys, tokens, or API keys;
- server backups or deployment-specific paths.

## Local Runtime Data

By default, runtime data is stored under:

```text
.local-data/
```

This directory is ignored by Git and should stay private. It can include original uploads, OCR text, extracted observations, assistant reports, and local SQLite state.

## Synthetic Data Only

The files in `samples/` and the medical-looking strings in `tests/` are synthetic. They exist to verify parser behavior, medical safety boundaries, and privacy-sensitive cases such as ignoring a date of birth when extracting a document date.

Do not replace them with real patient records.

## OCR And External Processing

Local OCR uses Tesseract when installed.

Remote OCR is disabled by default. It only runs if these environment variables are explicitly configured:

```text
AIHH_REMOTE_OCR_ENABLED=true
AIHH_REMOTE_OCR_SSH_HOST=<host>
```

Enabling remote OCR may send medical files to the configured SSH host for temporary processing. Do not enable it without explicit user consent, a trusted host, private transport, and a retention policy that deletes temporary files after processing.

## Publication Checklist

Before making a repository public, run these checks:

```bash
find . -type f \( -name '*.pdf' -o -name '*.jpg' -o -name '*.jpeg' -o -name '*.png' -o -name '*.zip' -o -name '*.sqlite' -o -name '*.db' -o -name '*.env' -o -name '*.pem' -o -name '*.key' \) -print
```

```bash
rg -n "(api[_-]?key|secret|token|password|private key|BEGIN OPENSSH|BEGIN RSA|/srv/|\.local-data|uploads)" .
```

Review any hits manually. Some expected hits are documentation warnings and local development configuration. Real secrets, real medical files, and local runtime data are blockers.
