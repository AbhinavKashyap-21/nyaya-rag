# Nyaya-RAG Legal Corpus PDFs

Place official Bare Act and Supreme Court neutral-citation PDFs into the subdirectories below before running the ingestion CLI:

- `active/`: `BNS_2023.pdf`, `BNSS_2023.pdf`, `BSA_2023.pdf`
- `repealed_statutes/`: `IPC_1860.pdf`, `CRPC_1973.pdf`, `IEA_1872.pdf`
- `judgements/`: Supreme Court e-SCR / neutral-citation PDFs (e.g., `2020_INSC_453_Arjun_Panditrao_Khotkar.pdf`), and older ones named as in `backend/app/ingestion/older_judgments.py` (e.g., `1996_SCR_284.pdf`)
- `replaced/`: older copies kept aside. Nothing here is indexed; keep only one copy of an Act in the folders above.

## Dry-Run Coverage & Low-Text Check

```powershell
python -m backend.app.ingest_corpus `
  --active-statutes-dir data/pdfs/active `
  --repealed-statutes-dir data/pdfs/repealed_statutes `
  --judgments-dir data/pdfs/judgements `
  --corpus-version v2026.12-full `
  --dry-run
```

## Live Indexing

```powershell
python -m backend.app.ingest_corpus `
  --active-statutes-dir data/pdfs/active `
  --repealed-statutes-dir data/pdfs/repealed_statutes `
  --judgments-dir data/pdfs/judgements `
  --corpus-version v2026.12-full `
  --fail-on-error
```
