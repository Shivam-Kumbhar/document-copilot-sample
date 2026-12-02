# Data

Local data artifacts for development live here.

- `downloads/` holds raw source files fetched from SEC EDGAR, grouped by year.
- `markdown/` holds Docling's Markdown conversions, preserving the `downloads/` year
  structure.
- Downloaded payloads are gitignored because the corpus can get large.
- Fetch a sample corpus with `uv run data/download.py` 

Convert the downloaded HTML filings with the Docling dev dependency from the
backend project:

```bash
uv run --project backend data/convert_to_markdown.py
```

The converter reads `data/downloads/**/*.htm` and `data/downloads/**/*.html`
and writes matching `.md` files under `data/markdown/`. Override either
directory with `--input-dir` or `--output-dir`.

Load the exported Markdown into the `source_documents` database table:

```bash
uv run --project backend data/ingest_documents.py
```

This uses `data/downloads/manifest.json` for SEC metadata and safely upserts
by accession number, so rerunning it does not create duplicate documents.

After source documents are loaded, create section-aware chunks and embeddings:

```bash
uv run --project backend data/ingest_chunks.py
```

The script uses the configured LM Studio embedding endpoint and Qwen3 model in
`backend/.env`, embeds chunks in bounded batches, and stores chunk checksums,
source offsets, and section headings.

After applying an embedding-dimension migration, rerun this script to regenerate
the vectors; the migration clears embeddings created with the previous model.
