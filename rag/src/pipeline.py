import json
from pathlib import Path

from src.extract_requirements import main as generate_requirements
from src.match_requirements import main as run_assessment
from src.score_risk import main as score_risk
from src.generate_recommendations import main as generate_recommendations

BASE_DIR = Path(__file__).resolve().parents[1]
RISK_REPORT_PATH = BASE_DIR / "data" / "processed" / "risk_report.json"
RECOMMENDATIONS_PATH = BASE_DIR / "data" / "processed" / "recommendations.json"
ASSESSMENT_PATH = BASE_DIR / "data" / "processed" / "compliance_assessment.json"

def run_analysis(input_data: dict) -> dict:
    """Run the full RAG compliance pipeline and return structured results."""
    print("Running full RAG pipeline...")

    # Step 1: Generate requirements from regulations
    generate_requirements()

    # Step 1.5: Filter requirements if a specific regulatory body is selected
    regulatory = input_data.get("regulatory", "All")
    if regulatory != "All":
        requirements_path = BASE_DIR / "data" / "processed" / "requirements.json"
        reqs = json.loads(requirements_path.read_text(encoding="utf-8"))
        filtered = [r for r in reqs if r.get("regulatory_body") == regulatory]
        requirements_path.write_text(json.dumps(filtered, indent=2), encoding="utf-8")
        print(f"Filtered requirements down to {len(filtered)} for {regulatory}")

    # Step 2: Match requirements to company data
    run_assessment()

    # Step 3: Score risks
    score_risk()

    # Step 4: Generate recommendations
    generate_recommendations()

    # Step 5: Load and return structured results
    risk_report = json.loads(RISK_REPORT_PATH.read_text(encoding="utf-8"))
    recommendations = json.loads(RECOMMENDATIONS_PATH.read_text(encoding="utf-8"))
    assessment = json.loads(ASSESSMENT_PATH.read_text(encoding="utf-8"))

    # Build dashboard-friendly response
    overall_score = risk_report.get("overall_risk_score", 50)
    overall_band = risk_report.get("overall_risk_band", "Medium")

    # Compliance score = inverse of risk score
    compliance_score = max(0, round(100 - overall_score))

    status_counts = assessment.get("status_counts", {})
    high_issues = status_counts.get("non_compliant", 0)
    medium_issues = status_counts.get("partial", 0)
    low_issues = status_counts.get("insufficient_data", 0)

    # Build issue list from recommendations
    issues = []
    for rec in recommendations.get("recommendations", []):
        priority = rec.get("priority", "Medium")
        level = "high" if priority == "Critical" else "medium" if priority == "High" else "low"
        issues.append({
            "level": level,
            "requirement_id": rec.get("requirement_id", ""),
            "regulatory_body": rec.get("regulatory_body", ""),
            "domain": rec.get("domain", ""),
            "title": rec.get("issue", "")[:120],
            "reason": rec.get("reason", ""),
            "fix": rec.get("recommended_action", ""),
            "owner": rec.get("owner", ""),
            "timeline": rec.get("timeline", ""),
            "risk_score": rec.get("risk_score", 0),
            "evidence": rec.get("evidence_reviewed", []),
            "missing_attributes": rec.get("missing_attributes", []),
            "source_document": rec.get("source_document", ""),
            "source_page": rec.get("source_page"),
        })

    # Per-regulatory-body scores
    body_scores = {}
    for body, details in risk_report.get("risk_by_regulatory_body", {}).items():
        body_score = max(0, round(100 - details.get("average_score", 50)))
        body_scores[body] = {
            "score": body_score,
            "risk_band": details.get("risk_band", "Medium"),
            "compliant": details["status_counts"]["compliant"],
            "partial": details["status_counts"]["partial"],
            "non_compliant": details["status_counts"]["non_compliant"],
        }

    # Top risk drivers
    top_risks = risk_report.get("top_risk_drivers", [])

    return {
        "complianceScore": compliance_score,
        "overallRiskScore": overall_score,
        "overallRiskBand": overall_band,
        "highIssues": high_issues,
        "mediumIssues": medium_issues,
        "lowIssues": low_issues,
        "issues": issues,
        "bodyScores": body_scores,
        "topRiskDrivers": top_risks,
        "totalRequirements": assessment.get("total_requirements", 0),
        "statusCounts": status_counts,
    }
