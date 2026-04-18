"""Company-specific compliance copilot entry point."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from llm_explainer import answer_with_gemini


BASE_DIR = Path(__file__).resolve().parents[1]
ASSESSMENT_PATH = BASE_DIR / "data" / "processed" / "compliance_assessment.json"
RISK_REPORT_PATH = BASE_DIR / "data" / "processed" / "risk_report.json"
RECOMMENDATIONS_PATH = BASE_DIR / "data" / "processed" / "recommendations.json"
KNOWN_BODIES = ("CDSCO", "GMP", "NPPA", "SLA")


def load_json(path: Path) -> Any:
    """Load JSON from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


def detect_body(question: str) -> str | None:
    """Identify a regulatory body mentioned in the question."""
    upper = question.upper()
    for body in KNOWN_BODIES:
        if body in upper:
            return body
    return None


def format_bullets(lines: list[str]) -> str:
    """Join lines into a compact bullet list."""
    return "\n".join(f"- {line}" for line in lines)


def answer_summary(risk_report: dict[str, Any]) -> str:
    """Summarize the overall compliance posture."""
    counts = risk_report["status_counts"]
    body_lines = []
    for body, details in risk_report["risk_by_regulatory_body"].items():
        body_lines.append(
            f"{body}: score {details['average_score']} ({details['risk_band']}), "
            f"compliant {details['status_counts']['compliant']}, "
            f"partial {details['status_counts']['partial']}, "
            f"non-compliant {details['status_counts']['non_compliant']}"
        )

    return (
        f"Overall risk score is {risk_report['overall_risk_score']} ({risk_report['overall_risk_band']}).\n"
        f"Status counts: compliant {counts['compliant']}, partial {counts['partial']}, "
        f"non-compliant {counts['non_compliant']}, insufficient data {counts['insufficient_data']}.\n"
        f"By regulatory body:\n{format_bullets(body_lines)}"
    )


def answer_top_risks(risk_report: dict[str, Any]) -> str:
    """Return the highest-priority risks."""
    drivers = risk_report.get("top_risk_drivers", [])[:5]
    if not drivers:
        return "No risk drivers are available yet."

    lines = []
    for item in drivers:
        lines.append(
            f"{item['requirement_id']} ({item['regulatory_body']}, {item['domain']}): "
            f"{item['risk_band']} risk {item['risk_score']} because {item['evaluation_reason']}"
        )
    return "Top risk drivers:\n" + format_bullets(lines)


def answer_body_question(
    body: str,
    assessments: list[dict[str, Any]],
    risk_report: dict[str, Any],
    recommendations: list[dict[str, Any]],
) -> str:
    """Answer questions focused on a specific regulatory body."""
    body_assessments = [item for item in assessments if item["regulatory_body"] == body]
    body_recommendations = [item for item in recommendations if item["regulatory_body"] == body]
    body_risk = risk_report["risk_by_regulatory_body"].get(body)

    if not body_assessments or body_risk is None:
        return f"No assessment data found for {body}."

    lines = [
        f"{body} score is {body_risk['average_score']} ({body_risk['risk_band']}).",
        (
            f"{body} status counts: compliant {body_risk['status_counts']['compliant']}, "
            f"partial {body_risk['status_counts']['partial']}, "
            f"non-compliant {body_risk['status_counts']['non_compliant']}."
        ),
    ]

    failing = [item for item in body_assessments if item["status"] != "compliant"]
    if failing:
        lines.append("Main issues:")
        for item in failing[:5]:
            lines.append(
                f"{item['requirement_id']}: {item['status']} because {item['evaluation_reason']}"
            )

    if body_recommendations:
        lines.append("Recommended next actions:")
        for item in body_recommendations[:3]:
            lines.append(
                f"{item['priority']}: {item['recommended_action']} "
                f"(owner: {item['owner']}, timeline: {item['timeline']})"
            )

    return "\n".join(lines)


def answer_fix_first(recommendations: list[dict[str, Any]]) -> str:
    """Return the most urgent actions."""
    if not recommendations:
        return "No recommendations are available yet."

    lines = []
    for item in recommendations[:5]:
        lines.append(
            f"{item['priority']} - {item['requirement_id']} ({item['regulatory_body']}): "
            f"{item['recommended_action']} "
            f"[reason: {item['reason']}]"
        )
    return "Fix these first:\n" + format_bullets(lines)


def answer_why_high(question: str, risk_report: dict[str, Any], recommendations: list[dict[str, Any]]) -> str:
    """Explain a high-risk body or domain."""
    body = detect_body(question)
    lower = question.lower()

    if body:
        details = risk_report["risk_by_regulatory_body"].get(body)
        if details is None:
            return f"No risk data found for {body}."
        related = [item for item in recommendations if item["regulatory_body"] == body][:3]
        lines = [f"{body} is at score {details['average_score']} ({details['risk_band']})."]
        for item in related:
            lines.append(
                f"{item['requirement_id']}: {item['reason']} Action: {item['recommended_action']}"
            )
        return "\n".join(lines)

    for domain, details in risk_report["risk_by_domain"].items():
        if domain in lower:
            lines = [f"{domain.title()} risk is {details['average_score']} ({details['risk_band']})."]
            related = [item for item in recommendations if item["domain"] == domain][:3]
            for item in related:
                lines.append(f"{item['requirement_id']}: {item['reason']}")
            return "\n".join(lines)

    return answer_top_risks(risk_report)


def answer_question(
    question: str,
    assessment_data: dict[str, Any],
    risk_report: dict[str, Any],
    recommendations_data: dict[str, Any],
) -> str:
    """Route a user question to the best grounded answer."""
    normalized = question.strip().lower()
    assessments = assessment_data["assessments"]
    recommendations = recommendations_data["recommendations"]

    if not normalized:
        return (
            "Ask something like:\n"
            "- What are our top 5 compliance risks?\n"
            "- Why are we non-compliant with NPPA?\n"
            "- What should we fix first?\n"
            "- Give me a compliance summary."
        )

    if "summary" in normalized or "overall" in normalized:
        return answer_summary(risk_report)

    if "top" in normalized and "risk" in normalized:
        return answer_top_risks(risk_report)

    if "fix first" in normalized or "what should we fix" in normalized or "recommend" in normalized:
        return answer_fix_first(recommendations)

    if "why" in normalized and ("high" in normalized or "non-compliant" in normalized or "non compliant" in normalized):
        return answer_why_high(question, risk_report, recommendations)

    body = detect_body(question)
    if body:
        return answer_body_question(body, assessments, risk_report, recommendations)

    # Fallback to LLM if available
    try:
        from llm_explainer import answer_with_gemini
        return answer_with_gemini(question)
    except Exception:
        pass

    return (
        "I can answer grounded compliance questions from the current assessment. Try one of these:\n"
        "- Give me a compliance summary.\n"
        "- What are our top 5 compliance risks?\n"
        "- Why are we non-compliant with NPPA?\n"
        "- What should we fix first?\n"
        "- Show GMP issues."
    )


def parse_cli_args(argv: list[str]) -> tuple[bool, str]:
    """Parse CLI flags for copilot mode and question text."""
    use_llm = False
    parts: list[str] = []

    for arg in argv:
        if arg == "--llm":
            use_llm = True
        else:
            parts.append(arg)

    return use_llm, " ".join(parts).strip()


def main() -> None:
    assessment_data = load_json(ASSESSMENT_PATH)
    risk_report = load_json(RISK_REPORT_PATH)
    recommendations_data = load_json(RECOMMENDATIONS_PATH)

    use_llm, question = parse_cli_args(sys.argv[1:])
    if not question:
        try:
            question = input("Ask the compliance copilot: ").strip()
        except EOFError:
            question = ""

    if use_llm:
        try:
            print(answer_with_gemini(question))
        except RuntimeError as exc:
            print(str(exc))
        return

    print(answer_question(question, assessment_data, risk_report, recommendations_data))


if __name__ == "__main__":
    main()
