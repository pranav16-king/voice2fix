from datetime import date

import pytest

from app.services.policy_snapshot_preview import SnapshotError, preview_case, validate_snapshot


@pytest.fixture
def files():
    return {
        "department_directory.csv": "department_id,department_name\nD001,Public Works\nD021,Road Cell\n",
        "fields.csv": ("field_id,field_type,prompt,min_value,max_value,allowed_values\n"
                       "landmark,text,Landmark?,,,\n"
                       "affected_sites,integer,How many?,1,100,\n"
                       "blocked,boolean,Blocked?,,,\n"
                       "impact,enum,Impact?,,,single|street|area\n"),
        "grievance_category_master.csv": (
            "category_id,responsible_department_id,sla_days,sensitive,identity_hiding,"
            "auto_resolution_allowed,required_fields,evidence_mode,escalation_hours\n"
            "C001,D021,3,False,False,True,landmark|affected_sites|blocked|impact,before_after,12|6\n"
            "C002,D001,2,True,True,False,landmark,officer_note,\n"),
        "local_rules.csv": ("category_id,taluka,department_id,sla_days,require_review\n"
                            "C001,Bhokar,D001,4,False\nC002,Bhokar,D021,1,False\n"),
    }


def run(files, category="C001", taluka="Bhokar", answers=None):
    return preview_case(validate_snapshot(files), version="V4", category_id=category, taluka=taluka,
                        submitted_on=date(2026, 12, 29), answers=answers or {})


def test_local_and_default_routing(files):
    local = run(files)
    assert (local["department_id"], local["due_on"], local["local_rule_applied"]) == ("D001", "2027-01-02", True)
    default = run(files, taluka="Nanded")
    assert (default["department_id"], default["due_on"], default["local_rule_applied"]) == ("D021", "2027-01-01", False)
    assert local["escalation_hours"] == [12, 6]


def test_protections_cannot_be_removed_by_local_rule(files):
    result = run(files, category="C002", answers={"landmark": "Bridge"})
    assert result["require_review"] and result["identity_hiding"]
    assert result["evidence_mode"] == "officer_note"
    assert result["escalation_hours"] == [24, 12]


def test_typed_answers_and_changed_range(files):
    result = run(files, answers={"landmark": "  ", "affected_sites": 101, "blocked": "false", "impact": "Area"})
    assert [q["field_id"] for q in result["questions"]] == ["landmark", "affected_sites", "blocked", "impact"]
    assert not run(files, answers={"landmark": "Bridge", "affected_sites": 100, "blocked": False, "impact": "area"})["questions"]
    assert run(files, answers={"landmark": "Bridge", "affected_sites": True})["questions"][0]["field_id"] == "affected_sites"


@pytest.mark.parametrize(("filename", "old", "new", "field"), [
    ("department_directory.csv", "D021,Road Cell", "D001,Road Cell", "department_id"),
    ("grievance_category_master.csv", "C001,D021", "C001,D999", "responsible_department_id"),
    ("grievance_category_master.csv", "landmark|affected_sites", "floor_number|affected_sites", "required_fields"),
    ("grievance_category_master.csv", "C002,D001,2,True,True,False", "C002,D001,2,True,True,True", "auto_resolution_allowed"),
    ("local_rules.csv", "C001,Bhokar,D001,4", "C001,Bhokar,D001,0", "sla_days"),
])
def test_invalid_candidate_reports_row_and_field(files, filename, old, new, field):
    files[filename] = files[filename].replace(old, new)
    with pytest.raises(SnapshotError) as exc:
        validate_snapshot(files)
    assert exc.value.issue["file"] == filename
    assert exc.value.issue["row"] >= 2
    assert exc.value.issue["field"] == field


def test_bom_and_duplicate_local_pair(files):
    files["fields.csv"] = "\ufeff" + files["fields.csv"]
    files["local_rules.csv"] += "C001,Bhokar,D021,2,True\n"
    with pytest.raises(SnapshotError, match="Duplicate key"):
        validate_snapshot(files)


def test_alternate_column_names(files):
    files["fields.csv"] = (files["fields.csv"].replace("field_id,field_type,prompt", "field_key,data_type,question")
                            .replace("min_value,max_value,allowed_values", "min,max,options"))
    files["local_rules.csv"] = files["local_rules.csv"].replace(
        "department_id,sla_days", "override_department_id,override_sla_days")
    assert run(files)["department_id"] == "D001"


def test_unknown_category_does_not_fall_back(files):
    with pytest.raises(ValueError, match="Unknown category_id"):
        run(files, category="C999")
