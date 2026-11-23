#!/usr/bin/env python3
"""Convert copied Excel cells (tab-separated clipboard text) to Markdown.

Usage:
    python excel_to_markdown.py             # Convert the current clipboard once
    python excel_to_markdown.py --watch     # Convert copied tables automatically
    python excel_to_markdown.py --watch --include-single-column

Requires only Python 3 and tkinter (included with most Windows Python installs).
The first copied row becomes the header. For a single row, generic headers are added
so that the copied values are preserved as a data row.
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import sys
import tkinter as tk
from typing import Optional


def excel_text_to_markdown(text: str) -> str:
    """Convert Excel's plain-text, tab-delimited clipboard content to Markdown."""
    if not text:
        raise ValueError("The clipboard is empty.")

    # csv.reader understands Excel's quoted fields, including embedded newlines.
    reader = csv.reader(io.StringIO(text, newline=""), delimiter="\t", quotechar='"')
    rows = [row for row in reader]
    if not rows:
        raise ValueError("The clipboard has no cells.")
    if len(rows) == 1 and len(rows[0]) == 1:
        raise ValueError("Copy a range of at least two cells from Excel.")

    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]

    if len(rows) == 1:
        # A one-row selection has no obvious header: keep every value as data.
        header = [f"Column {i}" for i in range(1, width + 1)]
        data = rows
    else:
        header, *data = rows
        header = [value if value.strip() else f"Column {i}" for i, value in enumerate(header, 1)]

    def cell(value: str) -> str:
        # Render raw strings safely; avoid starting a new Markdown cell or row.
        value = html.escape(value, quote=False)
        value = value.replace("\\", "\\\\").replace("|", "\\|")
        return value.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")

    def md_row(values: list[str]) -> str:
        return "| " + " | ".join(cell(v) for v in values) + " |"

    return "\n".join(
        [md_row(header), "| " + " | ".join(["---"] * width) + " |"]
        + [md_row(row) for row in data]
    )


class ClipboardApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        self.last_seen: Optional[str] = None

    def read(self) -> Optional[str]:
        try:
            return self.root.clipboard_get()
        except tk.TclError:
            return None  # Empty clipboard, non-text data, or temporarily busy.

    def write(self, text: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()  # Publish the new clipboard value before returning.

    def once(self) -> int:
        source = self.read()
        if source is None:
            print("No text found on the clipboard. Copy an Excel range first.", file=sys.stderr)
            return 1
        try:
            markdown = excel_text_to_markdown(source)
            self.write(markdown)
        except (ValueError, tk.TclError) as exc:
            print(f"Could not convert clipboard: {exc}", file=sys.stderr)
            return 1
        print(markdown)
        print("\nMarkdown table copied to clipboard. Paste with Ctrl+V.", file=sys.stderr)
        return 0

    def watch(self, include_single_column: bool = False) -> None:
