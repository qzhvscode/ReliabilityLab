"""Core support for T5.4: header autodetection and injected datasets."""

import pytest

from reliabilitylab.data.io import load_table
from reliabilitylab.data.registry import dataset_sha256, load_dataset
from reliabilitylab.experiment import ExperimentSpec, mean_curve, run_experiment


def test_csv_header_is_detected_from_the_first_row(tmp_path):
    """A numeric first row is data; a non-numeric first row is a header."""
    headerless = tmp_path / "headerless.csv"
    headerless.write_text("10\n20\n30\n", encoding="utf-8")
    assert list(load_table(headerless).values) == [10.0, 20.0, 30.0]

    with_header = tmp_path / "with_header.csv"
    with_header.write_text("interval\n10\n20\n30\n", encoding="utf-8")
    assert list(load_table(with_header).values) == [10.0, 20.0, 30.0]

    # Forcing header=False keeps the text row as data, which must fail loudly.
    with pytest.raises(ValueError, match="numeric"):
        load_table(with_header, header=False)


def test_injected_data_runs_without_the_registry():
    """Uploaded datasets are not in the registry; the core must accept the object."""
    data = load_dataset("ntds")
    checksum = dataset_sha256("ntds")
    result = run_experiment(
        ExperimentSpec("uploaded-name", ("go",), "holdout", n_train=26, n_test=5),
        data=data,
        sha256=checksum,
    )
    assert result.dataset_sha256 == checksum
    curve = result.curves["GO"]
    assert curve is not None and len(curve["t"]) == 200
    assert curve["t"][0] == 0.0
    assert curve["t"][-1] == pytest.approx(float(data.end_time) * 1.2)

    with pytest.raises(ValueError, match="sha256"):
        run_experiment(
            ExperimentSpec("uploaded-name", ("go",), "holdout", n_train=26, n_test=5),
            data=data,
        )


def test_mean_curve_is_none_without_a_closed_form():
    """BP has no ``mean_value``; the curve must be explicitly absent."""
    from reliabilitylab.models.bp import BP

    assert mean_curve(BP(), load_dataset("ntds")) is None
