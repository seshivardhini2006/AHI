"""Reproducible dataset export for WP03.

Outputs (all explicitly synthetic):

* ``graph.json`` - physical configurations, topology and scenario definitions.
* ``truth.parquet`` - solver-derived simulated truth in long format.
* ``observations.parquet`` - imperfect synthetic sensor observations.
* ``split_manifest.json`` - group-level train/validation/test metadata.
* ``generator_manifest.json`` - versions, seeds, hashes, counts and failures.
"""

from __future__ import annotations

import json
import platform
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from ahi.synthetic.config import (
    GENERATOR_NAME,
    GENERATOR_VERSION,
    config_dict,
    config_hash,
    content_hash,
)
from ahi.synthetic.dataset import SyntheticDataset
from ahi.synthetic.observations import OBSERVATION_PROVENANCE
from ahi.synthetic.truth import TRUTH_PROVENANCE

TRUTH_COLUMNS: tuple[str, ...] = (
    "timestamp",
    "scenario_id",
    "configuration_id",
    "family",
    "trajectory_kind",
    "element_type",
    "element_id",
    "pump_state",
    "speed",
    "flow_m3_s",
    "head_m",
    "pressure_m",
    "pressure_ok",
    "head_gain_m",
    "head_loss_m",
    "velocity_m_s",
    "hydraulic_power_w",
    "pump_efficiency",
    "shaft_power_w",
    "motor_efficiency",
    "drive_efficiency",
    "drive_type",
    "electrical_power_w",
    "solver_status",
    "feasible",
    "violations",
    "warnings",
    "unit_system",
    "provenance",
)

OBSERVATION_COLUMNS: tuple[str, ...] = (
    "observation_id",
    "sensor_id",
    "scenario_id",
    "configuration_id",
    "quantity",
    "element_type",
    "element_id",
    "value",
    "unit",
    "event_timestamp",
    "arrival_timestamp",
    "quality",
    "missing_reason",
    "outage_id",
    "noise_model",
    "noise_sigma",
    "bias",
    "delay_s",
    "source",
    "unit_system",
)

_TRUTH_STRING_FIELDS = {
    "scenario_id",
    "configuration_id",
    "family",
    "trajectory_kind",
    "element_type",
    "element_id",
    "pump_state",
    "drive_type",
    "solver_status",
    "violations",
    "warnings",
    "unit_system",
    "provenance",
}
_TRUTH_FLOAT_FIELDS = {
    "speed",
    "flow_m3_s",
    "head_m",
    "pressure_m",
    "head_gain_m",
    "head_loss_m",
    "velocity_m_s",
    "hydraulic_power_w",
    "pump_efficiency",
    "shaft_power_w",
    "motor_efficiency",
    "drive_efficiency",
    "electrical_power_w",
}
_TRUTH_BOOL_FIELDS = {"pressure_ok", "feasible"}

_OBSERVATION_STRING_FIELDS = {
    "observation_id",
    "sensor_id",
    "scenario_id",
    "configuration_id",
    "quantity",
    "element_type",
    "element_id",
    "unit",
    "quality",
    "missing_reason",
    "outage_id",
    "noise_model",
    "source",
    "unit_system",
}
_OBSERVATION_FLOAT_FIELDS = {"value", "noise_sigma", "bias", "delay_s"}


def _truth_schema() -> pa.Schema:
    fields: list[pa.Field] = []
    for name in TRUTH_COLUMNS:
        if name == "timestamp":
            fields.append(pa.field(name, pa.timestamp("us", tz="UTC"), nullable=False))
        elif name in _TRUTH_STRING_FIELDS:
            fields.append(pa.field(name, pa.string()))
        elif name in _TRUTH_FLOAT_FIELDS:
            fields.append(pa.field(name, pa.float64()))
        elif name in _TRUTH_BOOL_FIELDS:
            fields.append(pa.field(name, pa.bool_()))
        else:  # pragma: no cover - schema and column list are kept in sync
            raise AssertionError(f"Unhandled truth column {name!r}")
    return pa.schema(fields)


def _observation_schema() -> pa.Schema:
    fields: list[pa.Field] = []
    for name in OBSERVATION_COLUMNS:
        if name in {"event_timestamp", "arrival_timestamp"}:
            fields.append(pa.field(name, pa.timestamp("us", tz="UTC"), nullable=False))
        elif name in _OBSERVATION_STRING_FIELDS:
            fields.append(pa.field(name, pa.string()))
        elif name in _OBSERVATION_FLOAT_FIELDS:
            fields.append(pa.field(name, pa.float64()))
        else:  # pragma: no cover - schema and column list are kept in sync
            raise AssertionError(f"Unhandled observation column {name!r}")
    return pa.schema(fields)


TRUTH_SCHEMA = _truth_schema()
OBSERVATION_SCHEMA = _observation_schema()

REQUIRED_FILES: tuple[str, ...] = (
    "graph.json",
    "truth.parquet",
    "observations.parquet",
    "split_manifest.json",
    "generator_manifest.json",
)


@dataclass(frozen=True, slots=True)
class ExportResult:
    """Paths and row counts from one export."""

    output_dir: Path
    files: tuple[str, ...]
    truth_rows: int
    observation_rows: int

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "output_dir": str(self.output_dir),
            "files": list(self.files),
            "truth_rows": self.truth_rows,
            "observation_rows": self.observation_rows,
        }


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _package_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def _dependency_versions() -> dict[str, str | None]:
    return {
        "python": platform.python_version(),
        "pyarrow": _package_version("pyarrow"),
        "wntr": _package_version("wntr"),
        "numpy": _package_version("numpy"),
        "pandas": _package_version("pandas"),
        "scipy": _package_version("scipy"),
    }


def _solver_manifest(dataset: SyntheticDataset) -> dict[str, object] | None:
    solver = dataset.solver
    if solver is None:
        return None
    return {
        "solver_name": solver.solver_name,
        "wntr_version": solver.wntr_version,
        "epanet_version": solver.epanet_version,
        "epanet_numeric_version": solver.epanet_numeric_version,
        "headloss_model": solver.headloss_model,
        "friction_formula": solver.friction_formula,
        "demand_model": solver.demand_model,
        "input_flow_units": solver.input_flow_units,
        "density_kg_m3": solver.density_kg_m3,
        "gravity_m_s2": solver.gravity_m_s2,
        "kinematic_viscosity_m2_s": solver.kinematic_viscosity_m2_s,
    }


def _graph_payload(dataset: SyntheticDataset) -> dict[str, object]:
    return {
        "dataset_id": dataset.dataset_id,
        "synthetic": True,
        "generator": {"name": GENERATOR_NAME, "version": GENERATOR_VERSION},
        "unit_system": "SI",
        "provenance": "synthetic_scenario_definition",
        "solver": _solver_manifest(dataset),
        "configurations": [
            parameters.to_dict() | {"topology": parameters.topology()}
            for parameters in dataset.configurations
        ],
        "scenarios": [scenario.to_dict() for scenario in dataset.scenarios],
        "excluded_capabilities": [
            "tanks",
            "valves",
            "complex branches",
            "multi-station coupling",
            "transient hydraulics",
            "equipment control",
        ],
    }


def _generator_manifest(dataset: SyntheticDataset, export: ExportResult) -> dict[str, object]:
    diagnostics = dataset.diagnostics
    rejected = sorted({failure.scenario_id for failure in dataset.failures})
    return {
        "dataset_id": dataset.dataset_id,
        "synthetic": True,
        "generator": {"name": GENERATOR_NAME, "version": GENERATOR_VERSION},
        "seeds": {
            "scenario_seed": dataset.config.scenarios.seed,
            "observation_seed": dataset.config.observations.seed,
            "split_seed": dataset.config.splits.seed,
        },
        "solver": _solver_manifest(dataset),
        "dependencies": _dependency_versions(),
        "configuration_hash": f"sha256:{config_hash(dataset.config)}",
        "configuration": config_dict(dataset.config),
        "configuration_hashes": {
            parameters.configuration_id: f"sha256:{content_hash(parameters.to_dict())}"
            for parameters in dataset.configurations
        },
        "counts": {
            "configurations": len(dataset.configurations),
            "scenarios": len(dataset.scenarios),
            "truth_rows": export.truth_rows,
            "observation_rows": export.observation_rows,
            "pump_truth_rows": sum(1 for record in dataset.truth if record.element_type == "pump"),
            "failures": len(dataset.failures),
            "rejected_scenarios": len(rejected),
        },
        "numerical_diagnostics": diagnostics.to_dict(),
        "failures": [failure.to_dict() for failure in dataset.failures],
        "rejected_scenarios": rejected,
        "provenance": {
            "truth": TRUTH_PROVENANCE,
            "observations": OBSERVATION_PROVENANCE,
            "hydraulics": "simulated_with_epanet_2_2",
            "energy": "calculated_by_ahi_from_simulated_hydraulics",
        },
        "units": "SI",
    }


def export_dataset(dataset: SyntheticDataset, output_dir: Path) -> ExportResult:
    """Write the five required WP03 artifacts and return their row counts."""

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    truth_table = pa.Table.from_pylist(
        [record.to_row() for record in dataset.truth],
        schema=TRUTH_SCHEMA,
    )
    observation_table = pa.Table.from_pylist(
        [record.to_row() for record in dataset.observations],
        schema=OBSERVATION_SCHEMA,
    )
    pq.write_table(truth_table, output_dir / "truth.parquet")
    pq.write_table(observation_table, output_dir / "observations.parquet")

    export = ExportResult(
        output_dir=output_dir,
        files=REQUIRED_FILES,
        truth_rows=truth_table.num_rows,
        observation_rows=observation_table.num_rows,
    )
    _write_json(output_dir / "graph.json", _graph_payload(dataset))
    _write_json(output_dir / "split_manifest.json", dataset.splits.to_dict())
    _write_json(
        output_dir / "generator_manifest.json",
        _generator_manifest(dataset, export),
    )
    return export


def read_truth(path: Path) -> pa.Table:
    """Reopen an exported truth table."""

    return pq.read_table(Path(path))


def read_observations(path: Path) -> pa.Table:
    """Reopen an exported observation table."""

    return pq.read_table(Path(path))
