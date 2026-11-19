"""T6.2 page endpoints: comparison, prequential, profile and conclusion (P1–P5)."""

import pytest
from fastapi.testclient import TestClient
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.decision.conclusion import conclusion_card
from reliabilitylab.experiment import ExperimentSpec, run_experiment
from reliabilitylab.models.go import GO
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.prequential import prequential_table
from reliabilitylab.validation.profile import go_profile, jm_profile
from reliabilitylab.validation.rolling import RollingSpec, compare_rolling
from sqlalchemy import update
from sqlalchemy.orm import Session

from reliabilitylab_api.models import Experiment

ROLLING = {
    "dataset": "ntds",
    "models": ["jm", "go"],
    "mode": "rolling",
    "rolling": {"start": 20},
}


def _rolling(client: TestClient) -> dict:
    response = client.post("/experiments", json=ROLLING)
    assert response.status_code == 201, response.text
    return response.json()


def _core_rolling():
    spec = ExperimentSpec("ntds", ("jm", "go"), "rolling", rolling=RollingSpec(20))
    return run_experiment(spec, record_logpdf=True, record_prequential=True)


def test_prequential_matches_the_core_diagnostics(client_with_data: TestClient):
    """P1: u/logpdf are persisted and D, direction and PLR equal ``rlab diagnose``."""
    created = _rolling(client_with_data)
    response = client_with_data.get(f"/experiments/{created['id']}/prequential")
    assert response.status_code == 200, response.text
    body = response.json()

    core = _core_rolling()
    rows, matrix = prequential_table(core.results)
    by_name = {row.model: row for row in rows}

    assert body["plr"]["reference"] == "JM"
    assert body["common_steps"] == by_name["JM"].log_lik_steps
    for item in body["models"]:
        row = by_name[item["model"]]
        assert item["n"] == row.n
        assert item["log_likelihood"] == pytest.approx(row.log_likelihood, rel=1e-12)
        assert item["log_lik_steps"] == row.log_lik_steps
        assert item["u_plot"]["d"] == pytest.approx(row.u_d, rel=1e-12)
        assert item["u_plot"]["direction"] == row.u_direction
        assert len(item["u_plot"]["points"]) == item["n"]

    for pair in body["plr_matrix"]:
        expected = matrix[(pair["first"], pair["second"])]
        assert pair["final"] == pytest.approx(expected, rel=1e-12)

    curves = {curve["model"]: curve for curve in body["plr"]["curves"]}
    assert "GO" in curves
    assert curves["GO"]["values"][-1] == pytest.approx(matrix[("GO", "JM")], rel=1e-12)


def test_prequential_rejects_holdout_and_old_experiments(
    client_with_data: TestClient, engine
):
    """P2: holdout → 422 not_rolling; old rows → 409 prequential_unavailable."""
    holdout = client_with_data.post(
        "/experiments",
        json={
            "dataset": "ntds",
            "models": ["jm"],
            "mode": "holdout",
            "n_train": 26,
            "n_test": 5,
        },
    )
    assert holdout.status_code == 201
    response = client_with_data.get(f"/experiments/{holdout.json()['id']}/prequential")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "not_rolling"

    comparison = client_with_data.get(f"/experiments/{holdout.json()['id']}/comparison")
    assert comparison.status_code == 200
    scopes = comparison.json()["scopes"]
    assert scopes["all"]["indices"] == []
    assert scopes["common"]["models"] == []
    assert scopes["common"]["cumulative_abs_error"] == []

    created = _rolling(client_with_data)
    with Session(engine) as session, session.begin():
        session.execute(
            update(Experiment)
            .where(Experiment.id == created["id"])
            .values(prequential_available=False)
        )
    response = client_with_data.get(f"/experiments/{created['id']}/prequential")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "prequential_unavailable"

    unknown = client_with_data.get("/experiments/9999/prequential")
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "unknown_experiment"


def test_comparison_agrees_with_compare_rolling(client_with_data: TestClient):
    """P3: ranks and cumulative errors agree with ``compare_rolling``."""
    created = _rolling(client_with_data)
    response = client_with_data.get(f"/experiments/{created['id']}/comparison")
    assert response.status_code == 200, response.text
    body = response.json()

    core = _core_rolling()
    board = compare_rolling(core.results)
    scopes = body["scopes"]

    assert body["mode"] == "rolling"
    assert scopes["all"]["indices"] == []
    assert scopes["all"]["cumulative_abs_error"] == []
    assert [item["rank"] for item in scopes["all"]["models"]] == [1, 2]

    assert scopes["common"]["indices"] == list(board.indices)
    assert scopes["comparable"]["indices"] == list(board.comparable_indices)
    for item in scopes["common"]["models"]:
        assert item["rank"] == board.ranks[item["model"]]
        assert item["metrics"]["mae"] == pytest.approx(
            board.common[item["model"]].mae, rel=1e-12
        )
        assert item["n_used"] == board.common[item["model"]].n_used
    for item in scopes["comparable"]["models"]:
        assert item["rank"] == board.comparable_ranks[item["model"]]

    for scope_name in ("common", "comparable"):
        scope = scopes[scope_name]
        indices = scope["indices"]
        assert {curve["model"] for curve in scope["cumulative_abs_error"]} == {
            item["model"] for item in scope["models"]
        }
        for curve in scope["cumulative_abs_error"]:
            assert len(curve["values"]) == len(indices)
            assert curve["values"][-1] == pytest.approx(
                sum(
                    abs(
                        next(
                            point.actual
                            for point in core.results[curve["model"]].points
                            if point.index == index
                        )
                        - next(
                            point.forecast.point
                            for point in core.results[curve["model"]].points
                            if point.index == index
                        )
                    )
                    for index in indices
                ),
                rel=1e-9,
            )

    assert len(body["residual_tests"]) == 2


def test_profile_matches_the_core_and_reports_the_hpp_boundary(
    client_with_data: TestClient,
):
    """P4: GO/JM profiles equal the core; HPP data has no MLE and no surface."""
    go = client_with_data.get("/datasets/ntds/profile", params={"model": "go"})
    assert go.status_code == 200, go.text
    body = go.json()
    a_profile, b_profile, surface = go_profile(load_dataset("ntds"))
    assert [item["parameter"] for item in body["parameters"]] == ["a", "b"]
    for item, core in zip(body["parameters"], (a_profile, b_profile), strict=True):
        assert item["mle"] == pytest.approx(core.mle, rel=1e-10)
        assert item["loglik_max"] == pytest.approx(core.loglik_max, rel=1e-12)
        assert item["threshold"] == pytest.approx(core.threshold)
        interval = item["interval"]
        assert interval["lower"] == pytest.approx(core.interval.lower, rel=1e-10)
        assert interval["upper"] == pytest.approx(core.interval.upper, rel=1e-10)
        assert item["wald"]["lower"] == pytest.approx(core.wald_lower, rel=1e-10)
    assert body["surface"]["mle"] == pytest.approx(list(surface.mle), rel=1e-10)
    assert len(body["surface"]["delta"]) == len(surface.b_values)

    jm = client_with_data.get("/datasets/ntds/profile", params={"model": "jm"})
    assert jm.status_code == 200
    core_jm = jm_profile(load_dataset("ntds"))
    assert jm.json()["parameters"][0]["mle"] == pytest.approx(core_jm.mle, rel=1e-10)
    assert jm.json()["surface"] is None
    assert "二维曲面" in jm.json()["surface_note"]

    intervals = [10.0] * 60
    uploaded = client_with_data.post(
        "/datasets",
        files={
            "file": (
                "hpp.csv",
                ("\n".join(str(value) for value in intervals) + "\n").encode(),
                "text/csv",
            )
        },
        data={"name": "hpp_case", "data_kind": "interfailure_times", "unit": "h"},
    )
    assert uploaded.status_code == 201, uploaded.text
    hpp = client_with_data.get("/datasets/hpp_case/profile", params={"model": "go"})
    assert hpp.status_code == 200, hpp.text
    payload = hpp.json()
    assert payload["parameters"][0]["mle"] is None
    assert payload["surface"] is None
    assert payload["surface_note"]


def test_profile_loglik_max_matches_the_go_lnl_and_marks_the_threshold(
    client_with_data: TestClient,
):
    """#77: loglik_max is GO's lnL, so ℓ_max − threshold is the threshold line."""
    data = load_dataset("ntds")
    response = client_with_data.get("/datasets/ntds/profile", params={"model": "go"})
    assert response.status_code == 200, response.text
    body = response.json()
    fit = GO().fit(data, default_fit_config())
    a_profile, b_profile, _ = go_profile(data)
    for item, core in zip(body["parameters"], (a_profile, b_profile), strict=True):
        assert item["loglik_max"] == pytest.approx(fit.log_lik, abs=1e-9)
        target = item["loglik_max"] - item["threshold"]
        for side, endpoint in (
            ("lower", core.interval.lower_loglik),
            ("upper", core.interval.upper_loglik),
        ):
            if item["interval"][side] is None:
                assert endpoint is None
                continue
            # The core's endpoint value is the profile at the root, so a line
            # drawn at loglik_max − threshold passes through it.
            assert endpoint == pytest.approx(target, abs=1e-6)


def test_profile_boundary_keeps_loglik_max_and_explains_it(
    client_with_data: TestClient,
):
    """#77: a boundary supremum has no mle but still reports loglik_max and a note."""
    uploaded = client_with_data.post(
        "/datasets",
        files={
            "file": (
                "hpp.csv",
                ("\n".join(str(10.0) for _ in range(60)) + "\n").encode(),
                "text/csv",
            )
        },
        data={"name": "hpp_boundary", "data_kind": "interfailure_times", "unit": "h"},
    )
    assert uploaded.status_code == 201, uploaded.text
    response = client_with_data.get(
        "/datasets/hpp_boundary/profile", params={"model": "go"}
    )
    assert response.status_code == 200, response.text
    for item in response.json()["parameters"]:
        assert item["mle"] is None
        assert item["loglik_max"] is not None
        assert any("loglik_max" in note for note in item["notes"])

    bad = client_with_data.get("/datasets/ntds/profile", params={"model": "bp"})
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "unsupported_model"


def test_conclusion_matches_the_core_and_validates_limits(client_with_data: TestClient):
    """P5: NTDS GO equals ``rlab conclude``; BP and B > 1000 are 422."""
    response = client_with_data.get(
        "/datasets/ntds/conclusion",
        params={"model": "go", "mission": 7.0, "bootstrap": 50, "seed": 0},
    )
    assert response.status_code == 200, response.text
    body = response.json()

    data = load_dataset("ntds")
    card = conclusion_card(
        data, "GO", mission=7.0, dataset="ntds", bootstrap=50, seed=0
    )
    assert body["n"] == card.n and body["end_time"] == pytest.approx(card.end_time)
    by_key = {item.key: item for item in card.quantities}
    for item in body["quantities"]:
        core = by_key[item["key"]]
        assert item["value"] == pytest.approx(core.value, rel=1e-12)
        if core.delta is None:
            assert item["delta"] is None
        else:
            assert item["delta"]["lower"] == pytest.approx(core.delta[0], rel=1e-12)
            assert item["delta"]["upper"] == pytest.approx(core.delta[1], rel=1e-12)
        if core.bootstrap is None:
            assert item["bootstrap"] is None
        else:
            for side, value in zip(("lower", "upper"), core.bootstrap, strict=True):
                if value is None:
                    assert item["bootstrap"][side] is None
                else:
                    assert item["bootstrap"][side] == pytest.approx(value, rel=1e-12)
    assert body["bootstrap"]["b"] == 50
    assert body["bootstrap"]["failed"] == card.bootstrap_failed

    bp = client_with_data.get(
        "/datasets/ntds/conclusion", params={"model": "bp", "mission": 7.0}
    )
    assert bp.status_code == 422
    assert bp.json()["error"]["code"] == "unsupported_model"

    too_many = client_with_data.get(
        "/datasets/ntds/conclusion",
        params={"model": "go", "mission": 7.0, "bootstrap": 2000},
    )
    assert too_many.status_code == 422
    assert too_many.json()["error"]["code"] == "invalid_parameter"

    grouped = client_with_data.get(
        "/datasets/tohma/conclusion", params={"model": "go", "mission": 7.0}
    )
    assert grouped.status_code == 422
    assert grouped.json()["error"]["code"] == "not_applicable"
