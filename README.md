# Coloring Book Preflight

**Check your coloring pages for print problems *before* you upload to Amazon KDP.**

AI image generators love to hand you pages that look fine on screen but print badly: too small for 300 DPI, grey instead of pure black-and-white, artwork bleeding into the trim edge, or the same page twice. Coloring Book Preflight scans a folder of pages and tells you exactly which pages will cause trouble — and why — in seconds.

It only **reports**. It never modifies your images.

## What it checks

| Check | Why it matters |
|---|---|
| **Resolution** vs. your trim size at 300 DPI | Low-res pages print blurry |
| **Aspect ratio** vs. trim size | Mismatched pages get stretched or cropped |
| **Grey pixels** | Line art should be pure black on white; grey prints muddy |
| **Blank / nearly blank pages** | Easy to miss in a 60-page book |
| **Over-dark pages** (>45% ink) | Hard to color, heavy ink use |
| **Artwork in the edge margin** | May be trimmed off or sit too close to the page edge |
| **Duplicate / near-duplicate pages** | A classic AI-generation accident (perceptual hash) |

Each page gets **PASS**, **WARN**, or **FAIL** with a plain-English reason.

## Quick start

```bash
pip install -r requirements.txt

# Try it with built-in demo pages (one good, one grey/low-res, one blank, one duplicate)
python coloring_book_preflight.py --demo demo-pages/
python coloring_book_preflight.py demo-pages/ --html report.html

# Check your real pages (default trim: 8.5x11 in at 300 DPI)
python coloring_book_preflight.py my-pages/
```

Example output:

```
Coloring Book Preflight — trim 8.5x11in @ 300 DPI, 4 page(s) checked

[WARN] 01-good-house.png  2550x3300px  300 DPI  grey 0.0%  ink 1.6%
       WARN: near-duplicate of another page (hash distance 0)
[FAIL] 03-grey-lowres.png  850x1100px  100 DPI  grey 100.0%  ink 100.0%
       FAIL: low resolution: 850x1100px, need 2550x3300px for 8.5x11.0in at 300 DPI (effective 100 DPI) — will print blurry
       FAIL: 100.0% grey pixels — line art should be pure black on white; clean the page before uploading
[FAIL] 04-blank.png  2550x3300px  300 DPI  grey 0.0%  ink 0.0%
       FAIL: page looks blank (almost no ink)

Summary: 0 pass, 2 warning, 2 fail, 1 near-duplicate pair(s)
Fix the FAIL pages before uploading to KDP.
```

## Options

```
python coloring_book_preflight.py FOLDER [options]

  --trim SIZE      KDP trim size: 8.5x11 (default), 8x10, 8.5x8.5, 8x8,
                   6x9, 7x10, 5x8
  --dpi N          target print DPI (default 300)
  --margin-in N    safe edge margin in inches (default 0.25)
  --html FILE      also write a shareable HTML report
  --json FILE      also write a JSON report (for scripts/CI)
  --csv FILE       also write a CSV report (for spreadsheets)
  --demo           create demo pages in FOLDER instead of checking
```

Exit code is `0` when no page FAILs, `1` when at least one does, `2` for usage errors — so you can gate a build script or CI job on it.

Subfolders are scanned recursively, so a whole book folder works as-is. Supported formats: PNG, JPG/JPEG, WebP, BMP, TIFF.

## A complete free workflow

1. Generate page ideas with [ai-coloring-page-prompts](https://github.com/stickmancolorstudio/ai-coloring-page-prompts)
2. Clean grey/soft AI pages to pure black-and-white with [coloring-page-cleaner](https://github.com/stickmancolorstudio/coloring-page-cleaner)
3. **Preflight every page with this tool** until all PASS
4. Build the print-ready interior PDF with [kdp-coloring-book-maker](https://github.com/stickmancolorstudio/kdp-coloring-book-maker)

## Tests

```bash
python tests/test_preflight.py   # or: python -m pytest tests/ -q
```

## Support

If this tool saved you a rejected upload, consider sponsoring via the **Sponsor** button on this repo. Sponsorship is voluntary and helps keep these creator tools free.

## License

MIT — see [LICENSE](LICENSE). Made by Stickman Color Studio.
