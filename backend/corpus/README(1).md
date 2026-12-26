# Legal Corpus Directory

Download official Indian land-governance statutes here before running `ingest_corpus.py`.
**Never generate or synthesize statute text with an AI.**

## RFCTLARR Act, 2013

1. Download the official PDF of *The Right to Fair Compensation and Transparency in Land Acquisition, Rehabilitation and Resettlement Act, 2013* from India Code (`https://www.indiacode.nic.in/`).
2. Save it as:
   ```text
   backend/corpus/rfctlarr.pdf
   ```
3. Run ingestion inside the backend container:
   ```bash
   docker compose exec backend python -m app.scripts.ingest_corpus corpus/rfctlarr.pdf
   ```

> `*.pdf` is ignored by `.gitignore`, so official PDFs stay local and are not committed to Git.
