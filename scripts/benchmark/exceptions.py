"""Load, validate, and match reviewed exceptions for benchmark comparisons."""

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

EXCEPTIONS_VERSION = 1
VALID_STRATEGIES: tuple[str, ...] = ("floor-boundary", "paired-edges", "auto")
_TOP_LEVEL_KEYS = frozenset({"version", "exceptions"})
_ENTRY_KEYS = frozenset(
    {"reference", "reference_fingerprint", "case", "strategy", "metric", "bound", "reason"}
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ExceptionError(ValueError):
    """Raised when an exceptions file is malformed or mismatched (CLI exit code 2)."""


@dataclass(frozen=True)
class ReviewedException:
    reference: str
    reference_fingerprint: str
    case: str
    strategy: str
    metric: str
    bound: float | int
    reason: str


def reference_report_fingerprint(report: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 fingerprint of an immutable reference report."""
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf8")).hexdigest()


def _require_non_empty_str(
    entry: dict[str, Any], field: str, index: int, *, strip: bool = False
) -> str:
    value = entry.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ExceptionError(f"Exception #{index}: '{field}' must be a non-empty string.")
    if strip:
        return value.strip()
    if value != value.strip():
        raise ExceptionError(
            f"Exception #{index}: '{field}' must not have leading or trailing whitespace."
        )
    return value


def parse_exceptions(payload: Any) -> list[ReviewedException]:
    """Parse and validate the structural schema of a reviewed-exceptions payload."""
    if not isinstance(payload, dict):
        raise ExceptionError("Invalid exceptions payload: expected a JSON object.")
    unknown_top = set(payload.keys()) - _TOP_LEVEL_KEYS
    if unknown_top:
        raise ExceptionError(
            f"Invalid exceptions payload: unexpected field(s) {', '.join(sorted(unknown_top))}."
        )
    version = payload.get("version")
    if isinstance(version, bool) or version != EXCEPTIONS_VERSION:
        raise ExceptionError(
            f"Unsupported exceptions version: {version!r} (expected {EXCEPTIONS_VERSION})."
        )
    raw_items = payload.get("exceptions")
    if not isinstance(raw_items, list):
        raise ExceptionError("Invalid exceptions payload: 'exceptions' must be a list.")

    parsed: list[ReviewedException] = []
    for idx, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            raise ExceptionError(f"Exception #{idx}: expected an object.")
        missing = _ENTRY_KEYS - set(raw.keys())
        if missing:
            raise ExceptionError(
                f"Exception #{idx}: missing required field(s) {', '.join(sorted(missing))}."
            )
        unknown = set(raw.keys()) - _ENTRY_KEYS
        if unknown:
            raise ExceptionError(
                f"Exception #{idx}: unexpected field(s) {', '.join(sorted(unknown))}."
            )

        reference = _require_non_empty_str(raw, "reference", idx)
        reference_fingerprint = _require_non_empty_str(raw, "reference_fingerprint", idx)
        if not _SHA256_RE.match(reference_fingerprint):
            raise ExceptionError(
                f"Exception #{idx}: 'reference_fingerprint' must be a 64-character lowercase "
                f"hex SHA-256 digest, got {reference_fingerprint!r}."
            )
        case = _require_non_empty_str(raw, "case", idx)
        strategy = _require_non_empty_str(raw, "strategy", idx)
        if strategy not in VALID_STRATEGIES:
            raise ExceptionError(
                f"Exception #{idx}: unknown strategy {strategy!r} "
                f"(expected one of {', '.join(VALID_STRATEGIES)})."
            )
        metric = _require_non_empty_str(raw, "metric", idx)
        reason = _require_non_empty_str(raw, "reason", idx, strip=True)

        bound = raw["bound"]
        if isinstance(bound, bool) or not isinstance(bound, (int, float)):
            raise ExceptionError(f"Exception #{idx}: 'bound' must be a finite number.")
        if math.isnan(float(bound)) or math.isinf(float(bound)):
            raise ExceptionError(f"Exception #{idx}: 'bound' must be a finite number.")

        parsed.append(
            ReviewedException(
                reference=reference,
                reference_fingerprint=reference_fingerprint,
                case=case,
                strategy=strategy,
                metric=metric,
                bound=bound,
                reason=reason,
            )
        )
    return parsed


def load_exceptions(path: Path | str) -> list[ReviewedException]:
    """Read and parse a reviewed-exceptions JSON file."""
    file_path = Path(path)
    try:
        raw = json.loads(file_path.read_text(encoding="utf8"))
    except (OSError, json.JSONDecodeError) as err:
        raise ExceptionError(f"Invalid exceptions file at {file_path}: {err}") from err
    return parse_exceptions(raw)


def validate_exceptions(
    exceptions: list[ReviewedException],
    *,
    reference_revision: str,
    reference_fingerprint: str,
    case_ids: list[str],
    metric_kinds: dict[str, str],
) -> dict[tuple[str, str, str], ReviewedException]:
    """Validate exceptions against the comparison's reference, cases, and metric specs."""
    case_set = set(case_ids)
    indexed: dict[tuple[str, str, str], ReviewedException] = {}
    for idx, exc in enumerate(exceptions):
        if exc.reference != reference_revision:
            raise ExceptionError(
                f"Exception #{idx}: mismatched reference {exc.reference!r} "
                f"(comparison reference is {reference_revision!r})."
            )
        if exc.reference_fingerprint != reference_fingerprint:
            raise ExceptionError(
                f"Exception #{idx}: mismatched reference_fingerprint "
                f"{exc.reference_fingerprint[:12]!r} "
                f"(comparison reference report fingerprint is {reference_fingerprint[:12]!r})."
            )
        if exc.case not in case_set:
            raise ExceptionError(
                f"Exception #{idx}: case {exc.case!r} is not in the compared cases "
                f"({', '.join(case_ids)})."
            )
        if exc.metric not in metric_kinds:
            raise ExceptionError(
                f"Exception #{idx}: unknown metric {exc.metric!r} "
                f"(expected one of {', '.join(sorted(metric_kinds))})."
            )
        kind = metric_kinds[exc.metric]
        if kind == "int":
            if isinstance(exc.bound, bool) or not isinstance(exc.bound, int):
                raise ExceptionError(
                    f"Exception #{idx}: 'bound' for integer metric {exc.metric!r} "
                    f"must be an integer, got {exc.bound!r}."
                )
            if exc.bound < 0:
                raise ExceptionError(
                    f"Exception #{idx}: 'bound' for {exc.metric!r} must be >= 0, got {exc.bound!r}."
                )
        else:
            bound_val = float(exc.bound)
            if exc.metric.startswith(("structural_walls.", "walls.")):
                if bound_val < 0.0 or bound_val > 1.0:
                    raise ExceptionError(
                        f"Exception #{idx}: 'bound' for {exc.metric!r} must be in [0, 1], "
                        f"got {exc.bound!r}."
                    )
            elif bound_val < 0.0:
                raise ExceptionError(
                    f"Exception #{idx}: 'bound' for {exc.metric!r} must be >= 0, got {exc.bound!r}."
                )

        key = (exc.case, exc.strategy, exc.metric)
        if key in indexed:
            raise ExceptionError(
                f"Exception #{idx}: duplicate exception for "
                f"({exc.case!r}, {exc.strategy!r}, {exc.metric!r})."
            )
        indexed[key] = exc
    return indexed


def bound_allows(
    value: float | int, bound: float | int, direction: Literal["higher", "lower"]
) -> bool:
    """Return True if the unrounded value is within the permitted bound."""
    if direction == "higher":
        return value >= bound
    return value <= bound
