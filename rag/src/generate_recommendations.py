"""Generate prioritized compliance recommendations from assessment and risk data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parents[1]
ASSESSMENT_PATH = BASE_DIR / "data" / "processed" / "compliance_assessment.json"
RISK_REPORT_PATH = BASE_DIR / "data" / "processed" / "risk_report.json"
OUTPUT_PATH = BASE_DIR / "data" / "processed" / "recommendations.json"


RECOMMENDATION_LIBRARY: dict[str, dict[str, Any]] = {
    "CDSCO-004": {
        "action": "Complete vendor qualification for all raw material and packaging suppliers before further procurement.",
        "owner": "Procurement QA",
        "timeline": "7 days",
    },
    "CDSCO-005": {
        "action": "Review overdue calibration items immediately and recalibrate or quarantine affected equipment.",
        "owner": "Engineering and QA",
        "timeline": "48 hours",
    },
    "CDSCO-006": {
        "action": "Close open deviations with documented CAPA effectiveness checks and QA approval.",
        "owner": "Quality Assurance",
        "timeline": "48 hours",
    },
    "GMP-004": {
        "action": "Approve or suspend suppliers that do not yet have complete qualification and specification evidence.",
        "owner": "Procurement QA",
        "timeline": "7 days",
    },
    "GMP-005": {
        "action": "Track all deviation CAPAs to closure and block release of affected processes until closure criteria are met.",
        "owner": "Quality Assurance",
        "timeline": "48 hours",
    },
    "GMP-003": {
        "action": "Bring all production and QC equipment back into calibration and document the impact assessment.",
        "owner": "Engineering and QC",
        "timeline": "72 hours",
    },
    "NPPA-001": {
        "action": "Revise product MRPs to stay within NPPA ceiling price plus permitted adjustment and document the revision.",
        "owner": "Commercial Compliance",
        "timeline": "24 hours",
    },
    "NPPA-002": {
        "action": "Freeze dispatch of products priced above the allowed ceiling until pricing is corrected.",
        "owner": "Commercial Compliance",
        "timeline": "24 hours",
    },
    "SLA-003": {
        "action": "Address inspection observations and update inspection readiness evidence before the next state inspection.",
        "owner": "Site Quality Head",
        "timeline": "5 days",
    },
    "SLA-005": {
        "action": "Complete monitored storage controls for all batches, including temperature range, monitoring system, and logs.",
        "owner": "Warehouse and QA",
        "timeline": "72 hours",
    },
}

DOMAIN_FALLBACKS: dict[str, dict[str, str]] = {
    "licensing": {
        "action": "Update license evidence and confirm current approval status with the issuing authority.",
        "owner": "Regulatory Affairs",
        "timeline": "3 days",
    },
    "quality": {
        "action": "Complete missing QA release evidence and verify approved QC documentation for all relevant batches.",
        "owner": "Quality Control",
        "timeline": "3 days",
    },
    "equipment": {
        "action": "Review equipment maintenance and calibration records, then close any overdue actions.",
        "owner": "Engineering",
        "timeline": "3 days",
    },
    "deviation": {
        "action": "Close deviations, complete CAPA effectiveness checks, and document QA approval.",
        "owner": "Quality Assurance",
        "timeline": "2 days",
    },
    "pricing": {
        "action": "Reconcile commercial pricing against the latest notified ceiling and document any required revision.",
        "owner": "Commercial Compliance",
        "timeline": "2 days",
    },
    "storage": {
        "action": "Document controlled storage conditions and verify active monitoring logs for all stored batches.",
        "owner": "Warehouse Operations",
        "timeline": "3 days",
    },
    "inspection": {
        "action": "Complete inspection records and prepare corrective responses for all observations.",
        "owner": "Site Quality Head",
        "timeline": "5 days",
    },
}


def load_json(path: Path) -> Any:
    """Load JSON from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


def derive_priority(status: str, severity: str, risk_score: float) -> str:
    """Map rule results into a clear business priority."""
    if status == "non_compliant" or risk_score >= 85:
        return "Critical"
    if severity == "High" or risk_score >= 60:
        return "High"
    if status == "partial" or risk_score >= 35:
        return "Medium"
    return "Low"


def build_recommendation_text(requirement: dict[str, Any]) -> dict[str, str]:
    """Choose a recommendation template."""
    if requirement["requirement_id"] in RECOMMENDATION_LIBRARY:
        return RECOMMENDATION_LIBRARY[requirement["requirement_id"]]

    if requirement["domain"] in DOMAIN_FALLBACKS:
        return DOMAIN_FALLBACKS[requirement["domain"]]

    return {
        "action": "Review the failed requirement, gather missing evidence, and implement a documented corrective action plan.",
        "owner": "Compliance Team",
        "timeline": "5 days",
    }


def build_recommendation(assessment: dict[str, Any], risk_entry: dict[str, Any]) -> dict[str, Any]:
    """Create one recommendation item."""
    template = build_recommendation_text(assessment)
    priority = derive_priority(assessment["status"], assessment["severity"], risk_entry["risk_score"])

    return {
        "requirement_id": assessment["requirement_id"],
        "regulatory_body": assessment["regulatory_body"],
        "domain": assessment["domain"],
        "status": assessment["status"],
        "severity": assessment["severity"],
        "risk_score": risk_entry["risk_score"],
        "priority": priority,
        "issue": assessment["requirement_text"],
        "reason": assessment["evaluation_reason"],
        "recommended_action": template["action"],
        "owner": template["owner"],
        "timeline": template["timeline"],
        "evidence_reviewed": assessment.get("evaluation_evidence", []),
        "missing_attributes": assessment.get("missing_attributes", []),
        "failing_attributes": assessment.get("failing_attributes", []),
        "source_document": assessment["source_document"],
        "source_page": assessment["source_page"],
    }


def main() -> None:
    assessment_data = load_json(ASSESSMENT_PATH)
    risk_data = load_json(RISK_REPORT_PATH)
    risk_map = {
        item["requirement_id"]: item
        for item in risk_data.get("requirement_scores", [])
    }

    actionable = [
        assessment
        for assessment in assessment_data.get("assessments", [])
        if assessment["status"] in {"partial", "non_compliant", "insufficient_data"}
    ]

    recommendations = [
        build_recommendation(assessment, risk_map[assessment["requirement_id"]])
        for assessment in actionable
        if assessment["requirement_id"] in risk_map
    ]

    recommendations.sort(
        key=lambda item: (
            item["priority"] != "Critical",
            item["priority"] != "High",
            item["priority"] != "Medium",
            -float(item["risk_score"]),
        )
    )

    output = {
        "company_data_source": assessment_data["company_data_source"],
        "total_recommendations": len(recommendations),
        "recommendations": recommendations,
    }

    OUTPUT_PATH.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"Saved recommendations to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
