# Pharma Compliance

Starter structure for a pharma manufacturing compliance system.

Initial focus:
- store regulatory requirements in a structured format
- define the expected company data schema
- prepare scripts for text extraction, requirement extraction, matching, scoring, and copilot flows
- keep rule-based compliance logic as the source of truth
- use Gemini only as the explanation and Q&A layer on top of compliance outputs

Next immediate task:
- fill `schemas/compliance_matrix.csv` with 10-15 requirements from one regulatory body
- refine `schemas/company_schema.json` with the exact company attributes you shortlisted

LLM explanation layer:
- put your Gemini key in `pharma-compliance/.env`
- install the official SDK with `pip install google-genai`
- test grounded LLM answers with `python .\pharma-compliance\src\copilot.py --llm "Why are we non-compliant with NPPA?"`

Streamlit prototype:
- install Streamlit with `pip install streamlit`
- run `streamlit run .\pharma-compliance\streamlit_app.py`
- use the app to refresh the pipeline, inspect risk/findings/recommendations, and chat in deterministic or Gemini-backed mode
