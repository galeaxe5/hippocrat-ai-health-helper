# Security Policy

## Sensitive Data

Hippocrat handles medical documents and extracted health information. Treat all real user data as sensitive.

Do not commit:

- real medical documents;
- local databases;
- upload directories;
- server backups;
- API keys, tokens, passwords, SSH keys, or private environment files.

The public repository should contain code, synthetic samples, tests, and documentation only.

Remote OCR is disabled by default. If enabled through environment variables, medical files may be copied to the configured SSH host for temporary OCR processing. Treat this as external processing and require explicit user consent, a trusted host, and deletion of temporary files.

## Reporting Vulnerabilities

Please do not open a public issue for vulnerabilities that expose personal health information, authentication secrets, or private infrastructure.

Email the maintainer privately first: galeaxe5@gmail.com

Include:

- affected component;
- reproduction steps;
- impact;
- whether sensitive data could be exposed;
- suggested fix if available.

## Medical Safety

Medical safety issues are security-relevant for this project. Reports are especially useful when the assistant:

- diagnoses as fact;
- prescribes or changes medication;
- fails to escalate urgent symptoms;
- ignores low-confidence OCR;
- sends or suggests sending health data without explicit consent.

See `docs/medical-safety-evals-2026-05-19.md` for the baseline safety scenarios.
