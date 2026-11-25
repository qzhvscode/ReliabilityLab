"""Register extra models after admission: user formulas and local Python plugins.

Loading a plugin **executes its code** with the user's own permissions. It only ever
happens for a local path the user names, through the CLI or ``RLAB_PLUGIN_DIR``; nothing
uploaded through the web interface is ever executed.
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from reliabilitylab.models.base import ReliabilityModel
from reliabilitylab.models.formula import KEY_PATTERN, formula_model, structure_issue
from reliabilitylab.models.registry import builtin_registry, register_model
from reliabilitylab.validation.admission import AdmissionReport, Check, admit

PLUGIN_ENV = "RLAB_PLUGIN_DIR"


@dataclass(frozen=True)
class PluginResult:
    """Outcome for one model of one plugin file."""

    path: Path
    key: str
    report: AdmissionReport | None
    error: str = ""

    @property
    def admitted(self) -> bool:
        return self.report is not None and self.report.admitted


def check_formula(key: str, expression: str) -> AdmissionReport:
    """Admission report for a formula; raises ``FormulaError`` when it cannot be parsed."""
    model = formula_model(key, expression)
    issue = structure_issue(model.formula)
    structure = Check("structure", "公式可以构成均值函数", not issue, issue)
    if issue:
        return AdmissionReport(key.upper(), (structure,))
    report = admit(model)
    return AdmissionReport(report.model, (structure, *report.checks))


def check_key(key: str) -> None:
    """Reject malformed keys and keys of built-in models."""
    if not KEY_PATTERN.fullmatch(key):
        raise ValueError("名称须为 2–16 位小写字母、数字或下划线，并以字母开头")
    if key in builtin_registry():
        raise ValueError(f"{key} 是内置模型的名称")


def load_plugin_file(path: Path, *, register: bool = True) -> list[PluginResult]:
    """Execute one plugin file exposing ``MODELS = {"key": Class}`` and admit its models."""
    path = Path(path).resolve()
    tag = hashlib.sha256(str(path).encode()).hexdigest()[:12]
    try:
        spec = importlib.util.spec_from_file_location(f"rlab_plugin_{tag}", path)
        if spec is None or spec.loader is None:
            raise ImportError("不是 Python 文件")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        models = module.MODELS
        if not isinstance(models, dict) or not models:
            raise TypeError("MODELS 必须是非空字典")
    except Exception as exc:  # noqa: BLE001 - plugin code may raise anything
        return [PluginResult(path, "", None, f"{type(exc).__name__}: {exc}")]
    out = []
    for key, factory in models.items():
        try:
            check_key(str(key))
            report = admit(factory)
            if report.model.upper() != str(key).upper():
                raise ValueError(f"模型的 name（{report.model}）须与键一致")
        except Exception as exc:  # noqa: BLE001
            out.append(PluginResult(path, str(key), None, f"{type(exc).__name__}: {exc}"))
            continue
        if report.admitted and register:
            register_model(str(key), _factory(factory))
        out.append(PluginResult(path, str(key), report))
    return out


def _factory(factory: Callable[[], ReliabilityModel]) -> Callable[[], ReliabilityModel]:
    return factory


def load_plugins_from_env() -> list[PluginResult]:
    """Load every ``*.py`` in ``RLAB_PLUGIN_DIR``; nothing happens when it is unset."""
    folder = os.environ.get(PLUGIN_ENV)
    if not folder:
        return []
    results = []
    for path in sorted(Path(folder).glob("*.py")):
        results.extend(load_plugin_file(path))
    return results
