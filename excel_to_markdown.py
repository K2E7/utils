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
        # Do not rewrite something that was in the clipboard before monitoring began.
        self.last_seen = self.read()
        print("Watching for copied Excel tables. Copy cells, then paste Markdown. Ctrl+C to stop.")
        if not include_single_column:
            print("(For single-column ranges, use one-shot mode or --include-single-column.)")

        def poll() -> None:
            source = self.read()
            if source is not None and source != self.last_seen:
                self.last_seen = source
                # Default: only auto-convert tab-delimited selections to avoid
                # changing unrelated copied multiline paragraphs.
                candidate = "\t" in source or (
                    include_single_column and ("\r" in source or "\n" in source)
                )
                if candidate:
                    try:
                        markdown = excel_text_to_markdown(source)
                        self.write(markdown)
                        self.last_seen = markdown  # Don't process our own output.
                        print("Converted copied table to Markdown.", flush=True)
                    except (ValueError, tk.TclError):
                        pass
            self.root.after(75, poll)

        self.root.after(75, poll)
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert copied Excel data into a Markdown table.")
    parser.add_argument("--watch", action="store_true", help="Automatically convert newly copied tab-delimited tables")
    parser.add_argument(
        "--include-single-column",
        action="store_true",
        help="In watch mode, also convert newline-separated text (including one-column ranges)",
    )
    args = parser.parse_args()

    try:
        app = ClipboardApp()
    except tk.TclError as exc:
        print(f"Clipboard unavailable: {exc}", file=sys.stderr)
        return 1

    if args.watch:
        app.watch(args.include_single_column)
        return 0
    return app.once()


if __name__ == "__main__":
    raise SystemExit(main())
