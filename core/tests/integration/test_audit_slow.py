"""L3: leakage audit on sys1, NTDS and sys3 with the standard windows."""

import pytest

from reliabilitylab.ensemble.audit import AuditSpec, improvement
from reliabilitylab.experiment import run_audit


@pytest.mark.slow
def test_three_datasets_report_a_b_c_rows():
    windows = {
        "sys1": AuditSpec(100, 36),
        "ntds": AuditSpec(26, 5, tail=4),
        "sys3": AuditSpec(25, 13),
    }
    reports = {name: run_audit(name, spec) for name, spec in windows.items()}
    for name, report in reports.items():
        assert len(report.rows) == 12, f"{name} should report 3 approaches × 4 methods"
        assert {row.approach for row in report.rows} == {"A", "B", "C"}
        for method in report.spec.methods:
            leaky = report.row("A", method)
            assert leaky.metrics.mae is not None
        assert report.best_single()[1].mae is not None

    # The leaky weights must never look worse than the honest ones on the same data
    # for the same method: they are fitted on the very points that are scored.
    for report in reports.values():
        best = report.best_single()[1]
        for method in report.spec.methods:
            leaky = report.row("A", method)
            honest = report.row("B", method)
            if leaky.metrics.mae is None or honest.metrics.mae is None:
                continue
            assert leaky.metrics.mae <= honest.metrics.mae + 1e-9
            assert improvement(leaky.metrics, best) is not None
