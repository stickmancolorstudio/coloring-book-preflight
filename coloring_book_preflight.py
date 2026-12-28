#!/usr/bin/env python3
"""Coloring Book Preflight — check coloring pages before you upload to Amazon KDP.

Scans a folder of coloring-page images and reports the problems that most
often cause blurry books, KDP preview warnings, or unhappy buyers:

* resolution too low for your trim size at 300 DPI
* aspect ratio that does not match the trim size (pages will stretch/crop)
* grey pixels instead of pure black-and-white line art
* blank or nearly blank pages, and pages that are far too dark to color
* artwork touching the page edge (inside the safe margin)
* duplicate / near-duplicate pages (a common AI-generation accident)

It only *reports* — it never modifies your images. Fix grey pages with a
cleaner tool, then run preflight again until every page passes.

Examples:
    python coloring_book_preflight.py my-pages/
    python coloring_book_preflight.py my-pages/ --trim 8x10 --html report.html
    python coloring_book_preflight.py --demo demo-pages/
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PIL import Image

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}

# Common KDP paperback trim sizes (width x height, inches).
TRIM_SIZES = {
    "8.5x11": (8.5, 11.0),
    "8x10": (8.0, 10.0),
    "8.5x8.5": (8.5, 8.5),
    "8x8": (8.0, 8.0),
    "6x9": (6.0, 9.0),
    "7x10": (7.0, 10.0),
    "5x8": (5.0, 8.0),
}


@dataclass
class PageReport:
    file: str
    width: int
    height: int
    effective_dpi: float
    grey_percent: float
    ink_percent: float
    edge_ink_percent: float
    dhash: str
    status: str = "PASS"
    issues: list = field(default_factory=list)


def dhash(image: Image.Image, hash_size: int = 8) -> int:
    """Difference hash: robust fingerprint for near-duplicate detection."""
    small = image.convert("L").resize((hash_size + 1, hash_size), Image.LANCZOS)
    pixels = list(small.getdata())
    value = 0
    for row in range(hash_size):
        for col in range(hash_size):
            left = pixels[row * (hash_size + 1) + col]
            right = pixels[row * (hash_size + 1) + col + 1]
            value = (value << 1) | (1 if left > right else 0)
    return value


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def analyse_page(path: Path, trim_w: float, trim_h: float, target_dpi: int,
                 margin_in: float) -> PageReport:
    with Image.open(path) as img:
        width, height = img.size
        grey_img = img.convert("L")
        # Full-resolution histogram: exact percentages, still fast.
        hist = grey_img.histogram()  # 256 bins, one per grey level
        total = width * height
        grey = sum(hist[31:225])
        ink = sum(hist[:226])
        # Edge zone = outer margin band; count ink there via cropped histograms.
        mx = max(1, int(width * margin_in / trim_w))
        my = max(1, int(height * margin_in / trim_h))
        bands = [
            grey_img.crop((0, 0, width, my)),               # top
            grey_img.crop((0, height - my, width, height)),  # bottom
            grey_img.crop((0, my, mx, height - my)),        # left
            grey_img.crop((width - mx, my, width, height - my)),  # right
        ]
        edge_total = sum(b.width * b.height for b in bands)
        edge_ink = sum(sum(b.histogram()[:226]) for b in bands)
        page_hash = dhash(grey_img)

    effective_dpi = min(width / trim_w, height / trim_h)
    report = PageReport(
        file=path.name,
        width=width,
        height=height,
        effective_dpi=round(effective_dpi, 1),
        grey_percent=round(100 * grey / total, 2),
        ink_percent=round(100 * ink / total, 2),
        edge_ink_percent=round(100 * edge_ink / edge_total, 2) if edge_total else 0.0,
        dhash=f"{page_hash:016x}",
    )

    def fail(msg: str) -> None:
        report.issues.append(("FAIL", msg))

    def warn(msg: str) -> None:
        report.issues.append(("WARN", msg))

    required_w, required_h = int(trim_w * target_dpi), int(trim_h * target_dpi)
    if width < required_w or height < required_h:
        fail(f"low resolution: {width}x{height}px, need {required_w}x{required_h}px "
             f"for {trim_w}x{trim_h}in at {target_dpi} DPI "
             f"(effective {report.effective_dpi:.0f} DPI) — will print blurry")
    page_ratio, trim_ratio = width / height, trim_w / trim_h
    if abs(page_ratio - trim_ratio) / trim_ratio > 0.02:
        warn(f"aspect ratio {page_ratio:.3f} does not match trim ratio "
             f"{trim_ratio:.3f} — page will be stretched or cropped")
    if report.grey_percent > 5:
        fail(f"{report.grey_percent:.1f}% grey pixels — line art should be pure "
             "black on white; clean the page before uploading")
    elif report.grey_percent > 1:
        warn(f"{report.grey_percent:.1f}% grey pixels — mostly clean, "
             "but pure black-and-white prints sharper")
    if report.ink_percent < 0.1:
        fail("page looks blank (almost no ink)")
    elif report.ink_percent > 45:
        warn(f"page is {report.ink_percent:.0f}% ink — very dark pages are "
             "hard to color and use heavy toner/ink")
    if report.edge_ink_percent > 2:
        warn(f"artwork reaches into the {margin_in}in edge margin "
             f"({report.edge_ink_percent:.1f}% of the margin band has ink) — "
             "it may be trimmed or sit too close to the page edge")

    if any(level == "FAIL" for level, _ in report.issues):
        report.status = "FAIL"
    elif report.issues:
        report.status = "WARN"
    return report


def find_duplicates(reports: list[PageReport], max_distance: int = 5) -> list[tuple[str, str, int]]:
    pairs = []
    for i in range(len(reports)):
        for j in range(i + 1, len(reports)):
            dist = hamming(int(reports[i].dhash, 16), int(reports[j].dhash, 16))
            if dist <= max_distance:
                pairs.append((reports[i].file, reports[j].file, dist))
                for r in (reports[i], reports[j]):
                    msg = f"near-duplicate of another page (hash distance {dist})"
                    if not any(m == msg for _, m in r.issues):
                        r.issues.append(("WARN", msg))
                    if r.status == "PASS":
                        r.status = "WARN"
    return pairs


def collect_images(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*")
                  if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)


def run_preflight(folder: Path, trim: str, dpi: int, margin_in: float):
    trim_w, trim_h = TRIM_SIZES[trim]
    images = collect_images(folder)
    reports, errors = [], []
    for path in images:
        try:
            reports.append(analyse_page(path, trim_w, trim_h, dpi, margin_in))
        except Exception as exc:  # unreadable/corrupt file is itself a finding
            errors.append((path.name, str(exc)))
    duplicates = find_duplicates(reports)
    return reports, duplicates, errors


def print_console(reports, duplicates, errors, trim, dpi) -> None:
    print(f"Coloring Book Preflight — trim {trim}in @ {dpi} DPI, "
          f"{len(reports)} page(s) checked\n")
    for r in reports:
        mark = {"PASS": "OK  ", "WARN": "WARN", "FAIL": "FAIL"}[r.status]
        print(f"[{mark}] {r.file}  {r.width}x{r.height}px  "
              f"{r.effective_dpi:.0f} DPI  grey {r.grey_percent:.1f}%  "
              f"ink {r.ink_percent:.1f}%")
        for level, msg in r.issues:
            print(f"       {level}: {msg}")
    for name, err in errors:
        print(f"[FAIL] {name}  could not be read: {err}")
    passed = sum(1 for r in reports if r.status == "PASS")
    warned = sum(1 for r in reports if r.status == "WARN")
    failed = sum(1 for r in reports if r.status == "FAIL") + len(errors)
    print(f"\nSummary: {passed} pass, {warned} warning, {failed} fail"
          + (f", {len(duplicates)} near-duplicate pair(s)" if duplicates else ""))
    if failed:
        print("Fix the FAIL pages before uploading to KDP.")
    elif warned:
        print("No blockers. Review the warnings, then you are good to upload.")
    else:
        print("All pages pass. Ready to build your KDP interior PDF.")


def write_json(path: Path, reports, duplicates, errors, trim, dpi) -> None:
    data = {
        "trim_inches": trim, "target_dpi": dpi,
        "pages": [asdict(r) for r in reports],
        "near_duplicates": [{"a": a, "b": b, "hash_distance": d}
                            for a, b, d in duplicates],
        "unreadable_files": [{"file": n, "error": e} for n, e in errors],
    }
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def write_csv(path: Path, reports) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["file", "status", "width", "height", "effective_dpi",
                         "grey_percent", "ink_percent", "edge_ink_percent", "issues"])
        for r in reports:
            writer.writerow([r.file, r.status, r.width, r.height, r.effective_dpi,
                             r.grey_percent, r.ink_percent, r.edge_ink_percent,
                             "; ".join(f"{lvl}: {m}" for lvl, m in r.issues)])


def write_html(path: Path, reports, duplicates, errors, trim, dpi) -> None:
    colors = {"PASS": "#1a7f37", "WARN": "#9a6700", "FAIL": "#cf222e"}
    rows = []
    for r in reports:
        issues = "<br>".join(f"<b>{lvl}</b>: {html.escape(m)}" for lvl, m in r.issues) or "—"
        rows.append(
            f"<tr><td>{html.escape(r.file)}</td>"
            f"<td style='color:{colors[r.status]}'><b>{r.status}</b></td>"
            f"<td>{r.width}×{r.height}</td><td>{r.effective_dpi:.0f}</td>"
            f"<td>{r.grey_percent:.1f}%</td><td>{r.ink_percent:.1f}%</td>"
            f"<td>{issues}</td></tr>")
    for name, err in errors:
        rows.append(f"<tr><td>{html.escape(name)}</td>"
                    f"<td style='color:{colors['FAIL']}'><b>FAIL</b></td>"
                    f"<td colspan='5'>Could not be read: {html.escape(err)}</td></tr>")
    dup = "".join(f"<li>{html.escape(a)} ≈ {html.escape(b)} (distance {d})</li>"
                  for a, b, d in duplicates)
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Coloring Book Preflight Report</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem;color:#1f2328}}
table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #d0d7de;
padding:.45rem .6rem;text-align:left;vertical-align:top}}th{{background:#f6f8fa}}</style>
</head><body>
<h1>Coloring Book Preflight Report</h1>
<p>Trim {trim} in at {dpi} DPI · {len(reports)} page(s) checked</p>
<table><tr><th>File</th><th>Status</th><th>Pixels</th><th>Effective DPI</th>
<th>Grey</th><th>Ink</th><th>Issues</th></tr>
{''.join(rows)}</table>
{('<h2>Near-duplicate pages</h2><ul>' + dup + '</ul>') if dup else ''}
<p><small>Generated by coloring-book-preflight (Stickman Color Studio).</small></p>
</body></html>"""
    path.write_text(doc, encoding="utf-8")


def make_demo(folder: Path) -> None:
    """Create sample pages: one good, one grey/low-res, one duplicate."""
    from PIL import ImageDraw
    folder.mkdir(parents=True, exist_ok=True)

    def page(draw_fn, size=(2550, 3300)):
        img = Image.new("L", size, 255)
        draw_fn(ImageDraw.Draw(img), size)
        return img

    def house(d, size):
        w, h = size
        d.rectangle([w * .25, h * .4, w * .75, h * .8], outline=0, width=14)
        d.polygon([(w * .2, h * .4), (w * .5, h * .18), (w * .8, h * .4)], outline=0, width=14)
        d.ellipse([w * .42, h * .55, w * .58, h * .68], outline=0, width=12)

    page(house).save(folder / "01-good-house.png")
    page(house).save(folder / "02-duplicate-house.png")
    grey = page(house, size=(850, 1100)).point(lambda p: 200 if p == 255 else 120)
    grey.save(folder / "03-grey-lowres.png")
    Image.new("L", (2550, 3300), 255).save(folder / "04-blank.png")
    print(f"Demo pages written to {folder}/ — now run:")
    print(f"  python coloring_book_preflight.py {folder}/ --html report.html")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Check coloring pages for KDP print problems before uploading.")
    parser.add_argument("folder", help="folder containing your coloring-page images")
    parser.add_argument("--trim", choices=sorted(TRIM_SIZES), default="8.5x11",
                        help="KDP trim size in inches (default: 8.5x11)")
    parser.add_argument("--dpi", type=int, default=300,
                        help="target print DPI (default: 300)")
    parser.add_argument("--margin-in", type=float, default=0.25,
                        help="safe edge margin in inches (default: 0.25)")
    parser.add_argument("--json", metavar="FILE", help="also write a JSON report")
    parser.add_argument("--csv", metavar="FILE", help="also write a CSV report")
    parser.add_argument("--html", metavar="FILE", help="also write an HTML report")
    parser.add_argument("--demo", action="store_true",
                        help="create demo pages in FOLDER instead of checking")
    args = parser.parse_args(argv)

    folder = Path(args.folder)
    if args.demo:
        make_demo(folder)
        return 0
    if not folder.is_dir():
        print(f"Error: {folder} is not a folder.", file=sys.stderr)
        return 2
    if not collect_images(folder):
        print(f"Error: no images found in {folder} "
              f"(looked for {', '.join(sorted(IMAGE_EXTENSIONS))}).", file=sys.stderr)
        return 2

    reports, duplicates, errors = run_preflight(folder, args.trim, args.dpi, args.margin_in)
    print_console(reports, duplicates, errors, args.trim, args.dpi)
    if args.json:
        write_json(Path(args.json), reports, duplicates, errors, args.trim, args.dpi)
        print(f"JSON report: {args.json}")
    if args.csv:
        write_csv(Path(args.csv), reports)
        print(f"CSV report: {args.csv}")
    if args.html:
        write_html(Path(args.html), reports, duplicates, errors, args.trim, args.dpi)
        print(f"HTML report: {args.html}")

    if errors or any(r.status == "FAIL" for r in reports):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
