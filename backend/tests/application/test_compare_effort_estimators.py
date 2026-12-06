import csv

from scripts import compare_effort_estimators as script


def test_writes_a_row_per_dataset_profile_and_estimator(tmp_path, monkeypatch):
    monkeypatch.setattr(script, "STUDENTS", 8)
    output = tmp_path / "comparison.csv"
    monkeypatch.setattr("sys.argv", ["compare", str(output)])

    script.main()

    with output.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    # 2 datasets x (4 profiles + all) x 3 estimators.
    assert len(rows) == 30
    assert {row["estimator"] for row in rows} == {
        "pass_through",
        "baseline",
        "personal",
    }
    assert all(float(row["mae_minutes"]) >= 0 for row in rows)


def test_only_the_personal_estimator_uses_the_model(monkeypatch):
    monkeypatch.setattr(script, "STUDENTS", 8)

    rows = script.summary_rows("uncapped", script.evaluate(capped=False))

    for row in rows:
        if row["estimator"] != "personal":
            assert row["model_used_percent"] == 0.0
