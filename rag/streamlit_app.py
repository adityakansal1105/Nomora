"""Streamlit prototype for the pharma compliance copilot."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import streamlit as st


BASE_DIR = Path(__file__).resolve().parent
SRC_DIR = BASE_DIR / "src"
PROCESSED_DIR = BASE_DIR / "data" / "processed"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from copilot import answer_question  # noqa: E402
from llm_explainer import answer_with_gemini  # noqa: E402


ASSESSMENT_PATH = PROCESSED_DIR / "compliance_assessment.json"
RISK_REPORT_PATH = PROCESSED_DIR / "risk_report.json"
RECOMMENDATIONS_PATH = PROCESSED_DIR / "recommendations.json"
COMPANY_DATA_PATH = BASE_DIR / "data" / "company_samples" / "company_data.json"


st.set_page_config(
    page_title="Pharma Compliance Copilot",
    page_icon="P",
    layout="wide",
)


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON from disk or return an empty dict."""
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def rerun_pipeline() -> tuple[bool, str]:
    """Rebuild assessment, risk, and recommendation outputs."""
    commands = [
        [sys.executable, str(SRC_DIR / "match_requirements.py")],
        [sys.executable, str(SRC_DIR / "score_risk.py")],
        [sys.executable, str(SRC_DIR / "generate_recommendations.py")],
    ]

    outputs: list[str] = []
    for command in commands:
        result = subprocess.run(
            command,
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        outputs.append((result.stdout or "").strip())
        if result.returncode != 0:
            error_text = (result.stderr or result.stdout or "").strip()
            return False, error_text

    return True, "\n".join(item for item in outputs if item)


def risk_badge(score: float, band: str) -> str:
    """Return a compact label for risk."""
    return f"{score:.2f} ({band})"


def body_summary_rows(risk_report: dict[str, Any]) -> list[dict[str, Any]]:
    """Build body summary table rows."""
    rows: list[dict[str, Any]] = []
    for body, details in risk_report.get("risk_by_regulatory_body", {}).items():
        rows.append(
            {
                "Regulatory Body": body,
                "Average Score": details["average_score"],
                "Risk Band": details["risk_band"],
                "Compliant": details["status_counts"]["compliant"],
                "Partial": details["status_counts"]["partial"],
                "Non-Compliant": details["status_counts"]["non_compliant"],
            }
        )
    return rows


def domain_summary_rows(risk_report: dict[str, Any]) -> list[dict[str, Any]]:
    """Build domain summary table rows."""
    rows: list[dict[str, Any]] = []
    for domain, details in risk_report.get("risk_by_domain", {}).items():
        rows.append(
            {
                "Domain": domain,
                "Average Score": details["average_score"],
                "Risk Band": details["risk_band"],
                "Compliant": details["status_counts"]["compliant"],
                "Partial": details["status_counts"]["partial"],
                "Non-Compliant": details["status_counts"]["non_compliant"],
            }
        )
    return rows


def filtered_findings(assessment_data: dict[str, Any], selected_body: str, selected_status: str) -> list[dict[str, Any]]:
    """Filter assessment rows by body and status."""
    findings = assessment_data.get("assessments", [])
    if selected_body != "All":
        findings = [item for item in findings if item["regulatory_body"] == selected_body]
    if selected_status != "All":
        findings = [item for item in findings if item["status"] == selected_status]
    return findings


def render_overview(risk_report: dict[str, Any], recommendations_data: dict[str, Any]) -> None:
    """Show key risk metrics and top actions."""
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Overall Risk", risk_badge(risk_report.get("overall_risk_score", 0.0), risk_report.get("overall_risk_band", "Unknown")))

    counts = risk_report.get("status_counts", {})
    col2.metric("Compliant", counts.get("compliant", 0))
    col3.metric("Partial", counts.get("partial", 0))
    col4.metric("Non-Compliant", counts.get("non_compliant", 0))

    st.subheader("Top Risk Drivers")
    top_risks = risk_report.get("top_risk_drivers", [])
    if not top_risks:
        st.info("No risk report found yet. Use the refresh button to generate outputs.")
    else:
        for item in top_risks[:5]:
            with st.container(border=True):
                st.markdown(
                    f"**{item['requirement_id']}** | {item['regulatory_body']} | {item['domain']} | "
                    f"{item['risk_band']} {item['risk_score']}"
                )
                st.write(item["evaluation_reason"])
                if item.get("evaluation_evidence"):
                    st.caption("Evidence reviewed: " + ", ".join(item["evaluation_evidence"]))

    st.subheader("Priority Actions")
    recommendations = recommendations_data.get("recommendations", [])
    if recommendations:
        for item in recommendations[:5]:
            with st.container(border=True):
                st.markdown(
                    f"**{item['priority']}** | {item['requirement_id']} | {item['regulatory_body']} | {item['owner']}"
                )
                st.write(item["recommended_action"])
                st.caption(f"Timeline: {item['timeline']}")


def render_findings(assessment_data: dict[str, Any]) -> None:
    """Show detailed compliance findings."""
    left, right = st.columns([1, 1])
    with left:
        body_options = ["All", "CDSCO", "GMP", "NPPA", "SLA"]
        selected_body = st.selectbox("Filter by regulatory body", body_options)
    with right:
        status_options = ["All", "non_compliant", "partial", "compliant", "insufficient_data"]
        selected_status = st.selectbox("Filter by status", status_options)

    findings = filtered_findings(assessment_data, selected_body, selected_status)
    st.caption(f"{len(findings)} findings shown")

    for item in findings:
        with st.expander(f"{item['requirement_id']} | {item['regulatory_body']} | {item['status']} | {item['domain']}"):
            st.write(item["requirement_text"])
            st.write(f"Reason: {item['evaluation_reason']}")
            st.write(f"Severity: {item['severity']}")
            st.write(f"Coverage ratio: {item['coverage_ratio']}")
            st.write(f"Source: {item['source_document']} page {item['source_page']}")
            if item.get("evaluation_evidence"):
                st.write("Evidence reviewed:")
                for evidence in item["evaluation_evidence"]:
                    st.write(f"- {evidence}")
            if item.get("failing_attributes"):
                st.write("Failing attributes:")
                for attribute in item["failing_attributes"]:
                    st.write(f"- {attribute}")
            if item.get("missing_attributes"):
                st.write("Missing attributes:")
                for attribute in item["missing_attributes"]:
                    st.write(f"- {attribute}")


def render_recommendations(recommendations_data: dict[str, Any]) -> None:
    """Show prioritized corrective actions."""
    recommendations = recommendations_data.get("recommendations", [])
    if not recommendations:
        st.info("No recommendations found yet.")
        return

    priority_order = ["Critical", "High", "Medium", "Low"]
    selected_priority = st.selectbox("Filter by priority", ["All"] + priority_order)
    filtered = recommendations
    if selected_priority != "All":
        filtered = [item for item in recommendations if item["priority"] == selected_priority]

    for item in filtered:
        with st.container(border=True):
            st.markdown(
                f"**{item['priority']}** | {item['requirement_id']} | "
                f"{item['regulatory_body']} | owner: {item['owner']}"
            )
            st.write(item["recommended_action"])
            st.caption(f"Timeline: {item['timeline']} | Risk score: {item['risk_score']}")
            st.write(f"Reason: {item['reason']}")
            if item.get("evidence_reviewed"):
                st.write("Evidence reviewed: " + ", ".join(item["evidence_reviewed"]))


def render_data_views(risk_report: dict[str, Any], company_data: dict[str, Any]) -> None:
    """Show summary tables and uploaded company data."""
    st.subheader("Risk By Regulatory Body")
    st.dataframe(body_summary_rows(risk_report), use_container_width=True)

    st.subheader("Risk By Domain")
    st.dataframe(domain_summary_rows(risk_report), use_container_width=True)

    st.subheader("Current Company Dataset")
    st.json(company_data)


def render_copilot(
    assessment_data: dict[str, Any],
    risk_report: dict[str, Any],
    recommendations_data: dict[str, Any],
) -> None:
    """Interactive chat interface for deterministic and LLM modes."""
    mode = st.radio(
        "Copilot mode",
        ["Deterministic", "Gemini LLM"],
        horizontal=True,
        help="Deterministic mode uses your local rule outputs. Gemini mode uses the explanation layer on top of the same grounded data.",
    )

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    for item in st.session_state.chat_history:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])

    prompt = st.chat_input("Ask about risk, violations, or what to fix first")
    if not prompt:
        return

    st.session_state.chat_history.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking through the compliance context..."):
            if mode == "Gemini LLM":
                try:
                    response = answer_with_gemini(prompt)
                except RuntimeError as exc:
                    response = str(exc)
            else:
                response = answer_question(prompt, assessment_data, risk_report, recommendations_data)
            st.markdown(response)

    st.session_state.chat_history.append({"role": "assistant", "content": response})


def main() -> None:
    """Render the Streamlit prototype."""
    st.title("Pharma Compliance Copilot")
    st.caption("Prototype dashboard for risk scoring, compliance findings, recommendations, and grounded copilot Q&A.")

    with st.sidebar:
        st.header("Controls")
        if st.button("Refresh Pipeline", use_container_width=True):
            with st.spinner("Rebuilding compliance outputs..."):
                success, message = rerun_pipeline()
            if success:
                st.success("Pipeline refreshed successfully.")
                if message:
                    st.code(message)
            else:
                st.error("Pipeline refresh failed.")
                st.code(message)

        st.markdown("**Data files**")
        st.caption(str(COMPANY_DATA_PATH))
        st.caption(str(RISK_REPORT_PATH))
        st.caption(str(RECOMMENDATIONS_PATH))

    assessment_data = load_json(ASSESSMENT_PATH)
    risk_report = load_json(RISK_REPORT_PATH)
    recommendations_data = load_json(RECOMMENDATIONS_PATH)
    company_data = load_json(COMPANY_DATA_PATH)

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        ["Overview", "Findings", "Recommendations", "Copilot", "Data"]
    )

    with tab1:
        render_overview(risk_report, recommendations_data)
    with tab2:
        render_findings(assessment_data)
    with tab3:
        render_recommendations(recommendations_data)
    with tab4:
        render_copilot(assessment_data, risk_report, recommendations_data)
    with tab5:
        render_data_views(risk_report, company_data)


if __name__ == "__main__":
    main()
