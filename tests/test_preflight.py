"""Tests for coloring_book_preflight. Run: python -m pytest tests/ -q
(or plain: python tests/test_preflight.py)"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from coloring_book_preflight import main, run_preflight  # noqa: E402


def test_demo_pages_are_flagged_correctly():
    with tempfile.TemporaryDirectory() as tmp:
        demo = Path(tmp) / "demo"
        assert main(["--demo", str(demo)]) == 0
        reports, duplicates, errors = run_preflight(demo, "8.5x11", 300, 0.25)
        by_name = {r.file: r for r in reports}
        assert not errors and len(reports) == 4
        # Good page: full res, pure B/W -> only the duplicate warning.
        assert by_name["01-good-house.png"].effective_dpi == 300
        assert by_name["01-good-house.png"].grey_percent == 0
        assert by_name["01-good-house.png"].status == "WARN"  # near-duplicate
        assert duplicates and duplicates[0][2] == 0
        # Grey + low-res page must FAIL on both counts.
        bad = by_name["03-grey-lowres.png"]
        assert bad.status == "FAIL"
        assert any("low resolution" in m for _, m in bad.issues)
        assert any("grey" in m for _, m in bad.issues)
        # Blank page must FAIL.
        assert by_name["04-blank.png"].status == "FAIL"
        assert any("blank" in m for _, m in by_name["04-blank.png"].issues)


def test_clean_folder_passes_and_reports_write():
    with tempfile.TemporaryDirectory() as tmp:
        demo = Path(tmp) / "demo"
        main(["--demo", str(demo)])
        clean = Path(tmp) / "clean"
        clean.mkdir()
        (clean / "page.png").write_bytes((demo / "01-good-house.png").read_bytes())
        html = Path(tmp) / "report.html"
        js = Path(tmp) / "report.json"
        csv_file = Path(tmp) / "report.csv"
        code = main([str(clean), "--html", str(html), "--json", str(js),
                     "--csv", str(csv_file)])
        assert code == 0
        assert "PASS" in html.read_text() and "page.png" in js.read_text()
        assert "page.png" in csv_file.read_text()


def test_missing_folder_errors():
    assert main(["/nonexistent-folder-xyz"]) == 2


if __name__ == "__main__":
    test_demo_pages_are_flagged_correctly()
    test_clean_folder_passes_and_reports_write()
    test_missing_folder_errors()
    print("All tests passed.")
