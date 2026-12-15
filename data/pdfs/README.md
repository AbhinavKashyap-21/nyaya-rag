# Nyaya-RAG Legal Corpus PDFs

Place official Bare Act and Supreme Court neutral-citation PDFs into the subdirectories below before running the ingestion CLI:

- `active_statutes/`: `BNS_2023.pdf`, `BNSS_2023.pdf`, `BSA_2023.pdf`
- `repealed_statutes/`: `IPC_1860.pdf`, `CRPC_1973.pdf`, `IEA_1872.pdf`
- `judgments/`: Supreme Court e-SCR / neutral-citation PDFs (e.g., `2020_INSC_453_Arjun_Panditrao_Khotkar.pdf`)

## Dry-Run Coverage & Low-Text Check

```powershell
python -m backend.app.ingest_corpus `
  --active-statutes-dir data/pdfs/active_statutes `
  --repealed-statutes-dir data/pdfs/repealed_statutes `
  --judgments-dir data/pdfs/judgments `
  --corpus-version v2026.12-full `
  --dry-run
```

## Live Indexing

```powershell
python -m backend.app.ingest_corpus `
  --active-statutes-dir data/pdfs/active_statutes `
  --repealed-statutes-dir data/pdfs/repealed_statutes `
  --judgments-dir data/pdfs/judgments `
  --corpus-version v2026.12-full `
  --fail-on-error
```
