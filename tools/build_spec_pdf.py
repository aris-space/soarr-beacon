"""Builds the specification as one PDF, with pandoc and Typst.

Run it with `python tools/build_spec_pdf.py OUTPUT.pdf [--version V]`.
Needs pandoc 3 and typst on the PATH.
"""

import argparse
import re
import subprocess
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "spec"
PAGES = ["beacon-signals.md", "frame-format.md", "fields.md"]
REPOSITORY = "https://github.com/aris-space/soarr-beacon"
# Typst settings after pandoc's template: left-aligned text and table cells.
STYLE = "#set par(justify: false)\n#show table.cell: set align(left)"


def links(text, ref):
    """Links to the other pages become links inside the PDF; links to the
    rest of the repository point to GitHub at this version."""
    for page in PAGES:
        title = re.match(r"# (.+)", (SPEC / page).read_text(encoding="utf-8"))[1]
        text = text.replace(f"[{page}]", f"[{title}]")  # link text
        text = re.sub(rf"\]\({re.escape(page)}#", "](#", text)
        text = text.replace(f"]({page})", f"](#{Path(page).stem})")

    def absolute(match):
        target = match.group(1)
        if re.match(r"[a-z]+:|#", target):
            return match.group(0)
        path = (SPEC / target).resolve().relative_to(ROOT).as_posix()
        return f"]({REPOSITORY}/blob/{ref}/{path})"

    return re.sub(r"\]\(([^)\s]+)\)", absolute, text)


def document(version, ref):
    parts = [
        "---",
        "title: SOARR beacon specification",
        f"subtitle: Version {version}",
        f"date: {date.today():%d %B %Y}",
        "author: ARIS (Akademische Raumfahrt Initiative Schweiz)",
        "---",
        "",
    ]
    for page in PAGES:
        text = (SPEC / page).read_text(encoding="utf-8")
        text = re.sub(r"<!--.*?-->\n*", "", text, flags=re.S)
        # The page title becomes a chapter that the other pages can link to.
        text = re.sub(r"\A# (.+)", rf"# \1 {{#{Path(page).stem}}}", text)
        parts += [links(text, ref), ""]
    parts += [
        "# Licence",
        "",
        "This specification is licensed under the Creative Commons Attribution",
        "4.0 International licence (CC-BY-4.0). The source is at",
        f"<{REPOSITORY}>.",
    ]
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--version", default="draft")
    parser.add_argument("--ref", default="dev", help="git ref for links to files")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "spec.md"
        source.write_text(document(args.version, args.ref), encoding="utf-8")
        subprocess.run(
            [
                "pandoc", str(source), "--from", "commonmark_x",
                "--pdf-engine", "typst", "--toc", "--number-sections",
                "--variable", "papersize=a4", "--variable", "fontsize=10pt",
                "--variable", f"include-before={STYLE}",
                "--output", str(args.output),
            ],
            check=True,
        )  # fmt: skip


if __name__ == "__main__":
    main()
