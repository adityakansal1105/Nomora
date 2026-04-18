"""Gemini-backed explanation layer for the compliance copilot."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from settings import get_gemini_api_key, get_gemini_model


BASE_DIR = Path(__file__).resolve().parents[1]
ASSESSMENT_PATH = BASE_DIR / "data" / "processed" / "compliance_assessment.json"
RISK_REPORT_PATH = BASE_DIR / "data" / "processed" / "risk_report.json"
RECOMMENDATIONS_PATH = BASE_DIR / "data" / "processed" / "recommendations.json"


def load_json(path: Path) -> Any:
    """Load JSON from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


def build_context_bundle() -> dict[str, Any]:
    """Build a compact grounded context for Gemini."""
    assessment_data = load_json(ASSESSMENT_PATH)
    risk_data = load_json(RISK_REPORT_PATH)
    recommendation_data = load_json(RECOMMENDATIONS_PATH)

    flagged_assessments = [
        item
        for item in assessment_data.get("assessments", [])
        if item["status"] in {"partial", "non_compliant", "insufficient_data"}
    ]

    compact_assessments = [
        {
            "requirement_id": item["requirement_id"],
            "regulatory_body": item["regulatory_body"],
            "domain": item["domain"],
            "status": item["status"],
            "severity": item["severity"],
            "reason": item["evaluation_reason"],
            "evidence": item.get("evaluation_evidence", []),
            "missing_attributes": item.get("missing_attributes", []),
            "failing_attributes": item.get("failing_attributes", []),
            "source_document": item["source_document"],
            "source_page": item["source_page"],
        }
        for item in flagged_assessments
    ]

    compact_recommendations = [
        {
            "requirement_id": item["requirement_id"],
            "regulatory_body": item["regulatory_body"],
            "priority": item["priority"],
            "recommended_action": item["recommended_action"],
            "owner": item["owner"],
            "timeline": item["timeline"],
        }
        for item in recommendation_data.get("recommendations", [])
    ]

    return {
        "overall_risk_score": risk_data.get("overall_risk_score"),
        "overall_risk_band": risk_data.get("overall_risk_band"),
        "risk_by_regulatory_body": risk_data.get("risk_by_regulatory_body", {}),
        "risk_by_domain": risk_data.get("risk_by_domain", {}),
        "top_risk_drivers": risk_data.get("top_risk_drivers", []),
        "flagged_assessments": compact_assessments,
        "recommendations": compact_recommendations,
    }


def answer_with_gemini(question: str, context: dict[str, Any] | None = None, language: str = "en") -> str:
    """Answer a compliance question using Gemini with grounded structured context."""
    api_key = get_gemini_api_key()
    if not api_key:
        raise RuntimeError(
            "Gemini API key not found. Add GEMINI_API_KEY to pharma-compliance/.env."
        )

    try:
        from google import genai
    except ImportError as exc:
        raise RuntimeError(
            "Gemini SDK not installed. Run: pip install google-genai"
        ) from exc

    context_bundle = context if context is not None else build_context_bundle()
    prompt = (
        "You are a pharma compliance expert.\n"
        "Analyze input based on regulatory frameworks.\n"
        "Answer only from the provided compliance context.\n"
        "Do not invent regulations, violations, scores, or actions.\n"
        "If the context is insufficient, say so clearly.\n"
        "Return your response strictly structured as follows:\n"
        "1. Risk Summary\n"
        "2. Violations (include severity tagging if possible)\n"
        "3. Regulatory References (include regulation names)\n"
        "4. Recommendations\n\n"
        f"User question:\n{question}\n\n"
        "Grounded compliance context JSON:\n"
        f"{json.dumps(context_bundle, indent=2)}"
    )

    if language == "hi":
        prompt += "\n\nIMPORTANT: You MUST respond entirely in Hindi (Devanagari script), translating your analysis and response to Hindi accurately."

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=get_gemini_model(),
        contents=prompt,
    )
    return (response.text or "").strip()
