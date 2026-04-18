"""Calculate rule-based compliance risk scores."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parents[1]
ASSESSMENT_PATH = BASE_DIR / "data" / "processed" / "compliance_assessment.json"
OUTPUT_PATH = BASE_DIR / "data" / "processed" / "risk_report.json"

STATUS_BASE_SCORE = {
    "compliant": 0,
    "partial": 50,
    "non_compliant": 100,
    "insufficient_data": 70,
}

SEVERITY_WEIGHT = {
    "Low": 1.0,
    "Medium": 1.25,
    "High": 1.5,
}

RISK_BAND_THRESHOLDS = (
    (75, "High"),
    (40, "Medium"),
    (0, "Low"),
)


def load_assessment() -> dict[str, Any]:
    """Load the compliance assessment JSON from disk."""
    return json.loads(ASSESSMENT_PATH.read_text(encoding="utf-8"))


def clamp_score(value: float) -> float:
    """Keep scores within a 0-100 range."""
    return max(0.0, min(100.0, round(value, 2)))


def classify_risk(score: float) -> str:
    """Convert a numeric score into a friendly risk band."""
    for threshold, label in RISK_BAND_THRESHOLDS:
        if score >= threshold:
            return label
    return "Low"


def calculate_requirement_risk(assessment: dict[str, Any]) -> dict[str, Any]:
    """Score one requirement based on status and severity."""
    status = assessment["status"]
    severity = assessment["severity"]
    base_score = STATUS_BASE_SCORE.get(status, 70)
    weight = SEVERITY_WEIGHT.get(severity, 1.0)
    weighted_score = clamp_score(base_score * weight)

    return {
        "requirement_id": assessment["requirement_id"],
        "regulatory_body": assessment["regulatory_body"],
        "domain": assessment["domain"],
        "severity": severity,
        "status": status,
        "base_score": base_score,
        "severity_weight": weight,
        "risk_score": weighted_score,
        "risk_band": classify_risk(weighted_score),
        "requirement_text": assessment["requirement_text"],
        "missing_attributes": assessment["missing_attributes"],
        "failing_attributes": assessment.get("failing_attributes", []),
        "matched_attributes": assessment["matched_attributes"],
        "evaluation_reason": assessment.get("evaluation_reason", ""),
        "evaluation_evidence": assessment.get("evaluation_evidence", []),
        "source_document": assessment["source_document"],
        "source_page": assessment["source_page"],
    }


def average(values: list[float]) -> float:
    """Return the arithmetic average of a list or 0 for empty input."""
    if not values:
        return 0.0
    return round(sum(values) / len(values), 2)


def weighted_average(items: list[dict[str, Any]]) -> float:
    """Average risk scores with severity influence preserved."""
    if not items:
        return 0.0

    total_weight = sum(float(item.get("severity_weight", 1.0)) for item in items)
    if total_weight == 0:
        return 0.0

    weighted_sum = sum(float(item["risk_score"]) * float(item.get("severity_weight", 1.0)) for item in items)
    return round(weighted_sum / total_weight, 2)


def build_group_summary(requirement_scores: list[dict[str, Any]], group_key: str) -> dict[str, Any]:
    """Aggregate risk by regulatory body or domain."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in requirement_scores:
        grouped.setdefault(item[group_key], []).append(item)

    summary: dict[str, Any] = {}
    for group_name, items in grouped.items():
        group_score = weighted_average(items)
        summary[group_name] = {
            "average_score": group_score,
            "risk_band": classify_risk(group_score),
            "requirement_count": len(items),
            "status_counts": {
                "compliant": sum(entry["status"] == "compliant" for entry in items),
                "partial": sum(entry["status"] == "partial" for entry in items),
                "non_compliant": sum(entry["status"] == "non_compliant" for entry in items),
                "insufficient_data": sum(entry["status"] == "insufficient_data" for entry in items),
            },
        }
    return summary


def build_top_risk_drivers(requirement_scores: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    """Pick the highest-scoring requirement risks for explanation."""
    sorted_items = sorted(
        requirement_scores,
        key=lambda item: (item["risk_score"], item["severity"] == "High"),
        reverse=True,
    )
    drivers: list[dict[str, Any]] = []

    for item in sorted_items[:limit]:
        drivers.append(
            {
                "requirement_id": item["requirement_id"],
                "regulatory_body": item["regulatory_body"],
                "domain": item["domain"],
                "risk_score": item["risk_score"],
                "risk_band": item["risk_band"],
                "status": item["status"],
                "requirement_text": item["requirement_text"],
                "evaluation_reason": item.get("evaluation_reason", ""),
                "evaluation_evidence": item.get("evaluation_evidence", []),
                "missing_attributes": item["missing_attributes"],
                "failing_attributes": item.get("failing_attributes", []),
            }
        )

    return drivers


def main() -> None:
    assessment_data = load_assessment()
    assessments = assessment_data["assessments"]
    requirement_scores = [calculate_requirement_risk(item) for item in assessments]
    overall_score = weighted_average(requirement_scores)

    risk_report = {
        "company_data_source": assessment_data["company_data_source"],
        "total_requirements": assessment_data["total_requirements"],
        "overall_risk_score": overall_score,
        "overall_risk_band": classify_risk(overall_score),
        "status_counts": assessment_data["status_counts"],
        "risk_by_regulatory_body": build_group_summary(requirement_scores, "regulatory_body"),
        "risk_by_domain": build_group_summary(requirement_scores, "domain"),
        "top_risk_drivers": build_top_risk_drivers(requirement_scores),
        "requirement_scores": requirement_scores,
    }

    OUTPUT_PATH.write_text(json.dumps(risk_report, indent=2), encoding="utf-8")
    print(f"Saved risk report to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
