import json

import numpy as np
import pandas as pd
import pytest

from reliabilitylab.data import DataKind, PreprocessLog, flag_outliers, infer_kind, load_table


def test_inference_ambiguity_and_order():
    kind, confidence, reasons = infer_kind([1, 2, 3, 4])
    assert kind is DataKind.FAILURE_TIMES and confidence == "low" and reasons
    assert infer_kind([1.1, 3.0, 2.0])[0] is DataKind.INTERFAILURE_TIMES
    assert infer_kind([1, 3, 2])[1] == "low"
    assert infer_kind([0, 3, 1])[0] is DataKind.GROUPED_COUNTS
    with pytest.raises(ValueError):
        infer_kind([-1, 2])


def test_csv_and_excel(tmp_path):
    source = pd.DataFrame({"value": [1.0, 2.0, 3.0]})
    for ext in ("csv", "xlsx"):
        path = tmp_path / ("data." + ext)
        if ext == "csv":
            source.to_csv(path, index=False)
        else:
            source.to_excel(path, index=False)
        table = load_table(path)
        np.testing.assert_array_equal(table.values, [1, 2, 3])
        assert table.kind is DataKind.FAILURE_TIMES and table.confidence == "low"
        assert load_table(path, DataKind.INTERFAILURE_TIMES, 0).confidence == "high"
        assert load_table(path, column="value").log.entries[0]["rows"] == 3


def test_read_errors(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("a,b\n1,2\n", encoding="utf8")
    for col in (None, "missing", 4):
        with pytest.raises(ValueError):
            load_table(path, column=col)
    with pytest.raises(ValueError):
        load_table(path, kind="bad", column=0)
    path.write_text("a\nnope\n", encoding="utf8")
    with pytest.raises(ValueError):
        load_table(path)
    with pytest.raises(ValueError):
        load_table(tmp_path / "data.txt")


def test_outliers_and_log(tmp_path):
    data = [1, 1, 1, 1, 100]
    for method in ("iqr", "mad"):
        assert flag_outliers(data, method).tolist() == [False, False, False, False, True]
        assert data == [1, 1, 1, 1, 100]
    with pytest.raises(ValueError):
        flag_outliers(data, "bad")
    with pytest.raises(ValueError):
        flag_outliers([-1])
    log = PreprocessLog()
    log.record("outliers", count=1)
    path = tmp_path / "log.json"
    assert json.loads(log.to_json(path)) == json.loads(path.read_text(encoding="utf8"))
    with pytest.raises(ValueError):
        log.record("")


def test_nonnegative_ties_and_zero_outliers():
    assert infer_kind([0, 1, 1, 2])[0] is DataKind.FAILURE_TIMES
    assert flag_outliers([0, 1, 1, 1, 1]).tolist() == [True, False, False, False, False]


def test_log_chain(tmp_path):
    from reliabilitylab.data import from_intervals

    path = tmp_path / "data.csv"
    path.write_text("value\n3\n0\n5\n", encoding="utf8")
    table = load_table(path)
    event = from_intervals(table.values, unit="cpu_seconds", log=table.log)
    grouped = event.to_grouped([0, 3, 8])
    assert grouped.log is table.log
    assert [e["step"] for e in grouped.log.entries] == [
        "read",
        "kind",
        "zero_intervals",
        "to_grouped",
    ]
    assert grouped.log.entries[-1]["edges"] == [0, 3, 8]


def test_infer_confidence_for_noninteger_and_ties():
    assert infer_kind([3.2, 33.1, 146.7])[1] == "medium"
    assert infer_kind([1.1, 1.1, 2.2])[1] == "low"
    assert "integer time units" in infer_kind([3, 0, 5])[2][0]
