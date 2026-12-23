"""Check the tracked tree (or an unpacked submission) for Cyrillic text.

Read rendered PDF text, Office XML, embedded spreadsheets, escaped JSON and
HTML entities. Raster images require a separate visual inspection.
"""
import html
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CYRILLIC = re.compile(r"[\u0400-\u052f\u2de0-\u2dff\ua640-\ua69f]")
ESCAPE = re.compile(r"\\u(04[0-9a-fA-F]{2}|05[0-2][0-9a-fA-F])")
RASTER = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico")


def sources():
    if (ROOT / ".git").exists():
        for name in subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).split(b"\0"):
            if name:
                yield ROOT / name.decode()
    else:
        for path in ROOT.rglob("*"):
            parts = path.relative_to(ROOT).parts
            excluded = {".venv", ".env", ".DS_Store", "node_modules", ".build", "__pycache__", ".pytest_cache"}
            if parts[:2] == ("results", "work") or excluded.intersection(parts):
                continue
            if path.is_file() and not path.is_symlink():
                yield path


def extracts(name, raw):
    low = name.lower()
    if low.endswith((".pptx", ".docx", ".xlsx", ".zip")):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for item in archive.namelist():
                yield from extracts(f"{name}/{item}", archive.read(item))
    elif low.endswith(".pdf"):
        from pypdf import PdfReader
        pdf = PdfReader(io.BytesIO(raw))
        yield name, str(pdf.metadata)
        for n, page in enumerate(pdf.pages, start=1):
            yield f"{name} page {n}", page.extract_text()
    elif not low.endswith(RASTER):
        text = raw.decode("utf-8-sig")
        if low.endswith((".json", ".jsonl", ".html", ".js", ".mjs", ".ipynb")):
            text = ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), text)
        if low.endswith((".html", ".xml", ".rels", ".svg", ".md")):
            text = html.unescape(text)
        yield name, text


def main():
    errors = 0
    files = rasters = 0
    for path in sources():
        files += 1
        name = path.relative_to(ROOT).as_posix()
        if CYRILLIC.search(name):
            print("Cyrillic file name", name, file=sys.stderr)
            errors += 1
        if name.lower().endswith(RASTER):
            rasters += 1
        try:
            for label, text in extracts(name, path.read_bytes()):
                match = CYRILLIC.search(text)
                if CYRILLIC.search(label) or match:
                    line = text.count("\n", 0, match.start()) + 1 if match else 0
                    print(f"{label}:{line} contains Cyrillic text", file=sys.stderr)
                    errors += 1
        except (UnicodeError, OSError, zipfile.BadZipFile) as exc:
            print(f"Cannot inspect {name}: {exc}", file=sys.stderr)
            errors += 1
    print(f"Checked {files} paths, {rasters} raster images for manual review, {errors} failures")
    return int(bool(errors) or not files)


if __name__ == "__main__":
    raise SystemExit(main())
