"""Seed demo experiments through the public API; safe to run repeatedly."""

import sys

import httpx

from reliabilitylab.data.registry import load_dataset

base = sys.argv[1]
with httpx.Client(base_url=base, timeout=600) as client:
    names = {row["name"] for row in client.get("/datasets").raise_for_status().json()}
    if "ntds26" not in names:
        body = "\n".join(str(float(x)) for x in load_dataset("ntds").intervals[:26])
        client.post(
            "/datasets",
            data={"name": "ntds26", "data_kind": "interfailure_times", "unit": "days"},
            files={"file": ("ntds26.csv", body.encode(), "text/csv")},
        ).raise_for_status()
    done = {
        (row["dataset"], row["mode"])
        for row in client.get("/experiments").raise_for_status().json()
    }
    wanted = [
        {
            "dataset": "sys1",
            "mode": "rolling",
            "rolling": {"start": 68},
            "models": ["go", "mo", "jm", "iss", "arima"],
        },
        {
            "dataset": "sys1",
            "mode": "holdout",
            "n_train": 100,
            "n_test": 36,
            "models": ["go", "mo", "jm", "arima"],
        },
    ]
    for spec in wanted:
        if (spec["dataset"], spec["mode"]) not in done:
            row = client.post("/experiments", json=spec).raise_for_status().json()
            print(
                f"experiment #{row['id']} {spec['dataset']} {spec['mode']}: {row['status']}"
            )
print("seed done")
