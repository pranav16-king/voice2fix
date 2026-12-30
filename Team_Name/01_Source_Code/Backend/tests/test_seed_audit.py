from pathlib import Path
from shutil import copyfile

import pytest

from seed.audit import load_datasets, read_rows

DATA = Path(__file__).resolve().parents[2] / "Database/datasets"


def test_reference_pack():
    departments, categories, history = load_datasets(DATA)
    assert (len(departments), len(categories), len(history)) == (28, 40, 800)
    assert {row["data_origin"] for row in history} == {"SYNTHETIC_ARCHIVE"}


@pytest.mark.parametrize("before,after,error", [
    ("GRV-00002", "GRV-00001", "duplicate ID"),
    ("SYNTHETIC_ARCHIVE", "", "missing data_origin"),
    ("FALSE", "unknown", "invalid boolean"),
    ("7/17/2025", "2025-07-17", "invalid submission_date"),
    ("C021", "missing", "unknown category_id"),
    ("D012", "D999", "unknown department_id"),
])
def test_invalid_history(tmp_path, before, after, error):
    for source in DATA.glob("*.csv"):
        copyfile(source, tmp_path / source.name)
    path = tmp_path / "mock_grievance_history.csv"
    content = path.read_text(encoding="utf-8")
    path.write_text(content.replace(before, after, 1), encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        load_datasets(tmp_path)


def test_strict_history_match_flags_master_drift():
    with pytest.raises(ValueError, match="History differs from master"):
        load_datasets(DATA, strict_history_match=True)


def test_csv_cleanup(tmp_path):
    path = tmp_path / "subset.csv"
    path.write_text(" id ,Unnamed: 1,\n,,\nA,,\n", encoding="utf-8-sig")
    assert read_rows(path, "id") == [{"id": "A"}]
