"""The published catalog stays in the supported formula grammar."""

import pytest

from reliabilitylab.models.catalog import CATALOG, FEATURES, match_catalog
from reliabilitylab.models.formula import formula_model
from reliabilitylab.models.registry import builtin_registry
from reliabilitylab.validation.admission import admit


def test_catalog_order_and_feature_match():
    assert len(CATALOG) >= 10
    assert len({entry.key for entry in CATALOG}) == len(CATALOG)
    assert not ({entry.key for entry in CATALOG} & builtin_registry().keys())
    assert list(entry.key for entry in CATALOG) == sorted(entry.key for entry in CATALOG)
    rows = match_catalog("event", "STABLE", ("fault_introduction",))
    assert rows[0].key == "fault_linear"
    with pytest.raises(ValueError):
        match_catalog("event", "STABLE", ("unknown",))


@pytest.mark.parametrize("entry", CATALOG, ids=lambda item: item.key)
def test_each_catalog_formula_passes_admission(entry):
    factory = formula_model(entry.key, entry.expression)
    assert {parameter.name for parameter in entry.parameters} == set(factory.formula.params)
    assert set(entry.tags) <= set(FEATURES)
    assert set(entry.data_kinds) <= {"event", "grouped"}
    assert any(source.doi for source in entry.references)
    report = admit(factory)
    assert report.admitted, [check.detail for check in report.checks if not check.passed]
