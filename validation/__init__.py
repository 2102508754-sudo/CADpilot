"""CADPilot Validation Rule Engine Package.

Provides modular, independently testable geometric validation rules for
B-Rep inspection outputs (`inspect_brep`) and end-to-end benchmark execution.
"""

from .rules import (
    RuleResult,
    ValidationReport,
    ExtractedGeometry,
    extract_geometry_from_brep,
    compute_expected_volume_from_spec,
    validate_volume,
    validate_hole_count,
    validate_bounding_box,
    validate_hole_geometries,
    validate_edge_clearance,
    ValidationEngine,
)
from .benchmark_runner import (
    BenchmarkRunResult,
    check_bridge_health,
    run_benchmark_prompt,
    run_benchmark_suite,
)


def __getattr__(name):
    if name in {"categorize_error", "run_oneshot_baseline_prompt", "run_comparative_evaluation"}:
        from . import evaluation
        return getattr(evaluation, name)
    raise AttributeError(f"module 'validation' has no attribute {name!r}")

__all__ = [
    "RuleResult",
    "ValidationReport",
    "ExtractedGeometry",
    "extract_geometry_from_brep",
    "compute_expected_volume_from_spec",
    "validate_volume",
    "validate_hole_count",
    "validate_bounding_box",
    "validate_hole_geometries",
    "validate_edge_clearance",
    "ValidationEngine",
    "BenchmarkRunResult",
    "check_bridge_health",
    "run_benchmark_prompt",
    "run_benchmark_suite",
    "categorize_error",
    "run_oneshot_baseline_prompt",
    "run_comparative_evaluation",
]
