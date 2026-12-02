"""Convert downloaded HTML filings to Markdown with Docling."""

from __future__ import annotations

import argparse
from pathlib import Path

from docling.document_converter import DocumentConverter

DATA_DIR = Path(__file__).resolve().parent
DEFAULT_INPUT_DIR = DATA_DIR / "downloads"
DEFAULT_OUTPUT_DIR = DATA_DIR / "markdown"
HTML_SUFFIXES = {".htm", ".html"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert HTML files under data/downloads to Markdown."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_INPUT_DIR,
        help="Directory containing downloaded HTML files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for Markdown files.",
    )
    return parser.parse_args()


def html_files(input_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in input_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in HTML_SUFFIXES
    )


def convert_files(input_dir: Path, output_dir: Path) -> int:
    files = html_files(input_dir)
    if not files:
        raise FileNotFoundError(f"No HTML files found under {input_dir}")

    converter = DocumentConverter()
    for source_path in files:
        relative_path = source_path.relative_to(input_dir).with_suffix(".md")
        output_path = output_dir / relative_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        document = converter.convert(source_path).document
        output_path.write_text(document.export_to_markdown(), encoding="utf-8")
        print(f"Converted {source_path} -> {output_path}")

    return len(files)


def main() -> None:
    args = parse_args()
    converted_count = convert_files(args.input_dir, args.output_dir)
    print(f"Converted {converted_count} HTML file(s) to {args.output_dir}")


if __name__ == "__main__":
    main()
