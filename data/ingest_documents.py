"""Load exported Markdown filings into the source_documents table."""

# The script adds the backend project to sys.path before importing its settings.
# ruff: noqa: I001

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy.dialects.postgresql import insert

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.database.session import SessionLocal, engine
from app.database.source_document import SourceDocument


DATA_DIR = Path(__file__).resolve().parent
DEFAULT_MARKDOWN_DIR = DATA_DIR / "markdown"
DEFAULT_MANIFEST_PATH = DATA_DIR / "downloads" / "manifest.json"
COMPANY_NAMES = {
    "AAPL": "Apple",
    "AMZN": "Amazon",
    "GOOGL": "Alphabet",
    "MSFT": "Microsoft",
    "NVDA": "NVIDIA",
}


def parse_args() -> argparse.Namespace:
    """Parse ingestion paths."""
    parser = argparse.ArgumentParser(
        description="Upsert exported Markdown filings into source_documents."
    )
    parser.add_argument(
        "--markdown-dir",
        type=Path,
        default=DEFAULT_MARKDOWN_DIR,
        help="Directory containing exported Markdown files.",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="SEC download manifest used for document metadata.",
    )
    return parser.parse_args()


def load_manifest(manifest_path: Path) -> dict[str, Mapping[str, Any]]:
    """Return manifest entries keyed by their downloaded relative path."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = manifest.get("filings")
    if not isinstance(entries, list):
        raise TypeError(f"Manifest has no filings list: {manifest_path}")

    result: dict[str, Mapping[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("local_path"), str):
            raise TypeError(f"Manifest contains an invalid filing entry: {entry!r}")
        result[entry["local_path"]] = entry
    return result


def markdown_metadata(
    markdown_path: Path,
    markdown_dir: Path,
    manifest_entries: Mapping[str, Mapping[str, Any]],
) -> Mapping[str, Any]:
    """Resolve a Markdown file to its SEC manifest metadata."""
    relative_path = markdown_path.relative_to(markdown_dir)
    manifest_key = str(relative_path.with_suffix(".htm"))
    entry = manifest_entries.get(manifest_key)
    if entry is None:
        manifest_key = str(relative_path.with_suffix(".html"))
        entry = manifest_entries.get(manifest_key)
    if entry is None:
        raise ValueError(f"No manifest entry found for {markdown_path}")
    return entry


def document_values(markdown_path: Path, metadata: Mapping[str, Any]) -> dict[str, Any]:
    """Build the database values for one exported filing."""
    ticker = metadata.get("ticker")
    filing_date = metadata.get("filing_date")
    accession_number = metadata.get("accession_number")
    source_url = metadata.get("source_url")
    filing_type = metadata.get("form")
    report_date = metadata.get("report_date")
    if not all(
        isinstance(value, str)
        for value in (
            ticker,
            filing_date,
            accession_number,
            source_url,
            filing_type,
            report_date,
        )
    ):
        raise ValueError(f"Manifest metadata is incomplete for {markdown_path}")

    return {
        "company_name": COMPANY_NAMES.get(ticker, ticker),
        "ticker": ticker,
        "filing_type": filing_type,
        "fiscal_year": date.fromisoformat(report_date).year,
        "filing_date": date.fromisoformat(filing_date),
        "accession_number": accession_number,
        "source_url": source_url,
        "content_markdown": markdown_path.read_text(encoding="utf-8"),
        "metadata": {
            "report_date": report_date,
            "markdown_path": str(markdown_path.relative_to(DATA_DIR)),
            "source_path": metadata.get("local_path"),
            "primary_document": metadata.get("primary_document"),
        },
    }


async def ingest_documents(markdown_dir: Path, manifest_path: Path) -> int:
    """Upsert all exported Markdown filings and return the processed count."""
    manifest_entries = load_manifest(manifest_path)
    markdown_files = sorted(markdown_dir.rglob("*.md"))
    if not markdown_files:
        raise FileNotFoundError(f"No Markdown files found under {markdown_dir}")

    values = [
        document_values(
            markdown_path,
            markdown_metadata(markdown_path, markdown_dir, manifest_entries),
        )
        for markdown_path in markdown_files
    ]
    statement = insert(SourceDocument).values(values)
    update_values = {
        column: getattr(statement.excluded, column)
        for column in (
            "company_name",
            "ticker",
            "filing_type",
            "fiscal_year",
            "filing_date",
            "source_url",
            "content_markdown",
        )
    }
    update_values["metadata"] = statement.excluded.metadata
    statement = statement.on_conflict_do_update(
        index_elements=[SourceDocument.accession_number],
        set_=update_values,
    )

    async with SessionLocal() as session:
        await session.execute(statement)
        await session.commit()
    await engine.dispose()
    return len(values)


async def run(markdown_dir: Path, manifest_path: Path) -> None:
    """Run ingestion and report its result."""
    count = await ingest_documents(markdown_dir, manifest_path)
    print(f"Upserted {count} source document(s) from {markdown_dir}")


if __name__ == "__main__":
    arguments = parse_args()
    asyncio.run(run(arguments.markdown_dir, arguments.manifest))
