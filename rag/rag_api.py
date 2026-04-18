from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Any, Optional
import sys
import os
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

app = FastAPI(title="Pharma Compliance RAG API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class InputData(BaseModel):
    company: dict
    compliance: dict
    regulatory: Optional[str] = "All"

class ChatRequest(BaseModel):
    question: str
    use_llm: Optional[bool] = False
    context: Optional[dict] = None
    language: Optional[str] = "en"

@app.get("/")
def home():
    return {"message": "Pharma Compliance RAG API is running"}

from src.pipeline import run_analysis
from src.copilot import answer_question
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ASSESSMENT_PATH = BASE_DIR / "data" / "processed" / "compliance_assessment.json"
RISK_REPORT_PATH = BASE_DIR / "data" / "processed" / "risk_report.json"
RECOMMENDATIONS_PATH = BASE_DIR / "data" / "processed" / "recommendations.json"
COMPANY_DATA_PATH = BASE_DIR / "data" / "company_samples" / "company_data.json"

latest_analysis_result = None

def load_json_file(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

@app.post("/analyze")
def analyze(data: InputData):
    global latest_analysis_result
    # Save company data from form to disk so pipeline can use it
    company_json = build_company_json(data.dict())
    COMPANY_DATA_PATH.write_text(json.dumps(company_json, indent=2), encoding="utf-8")
    result = run_analysis(data.dict())
    latest_analysis_result = result
    return result

@app.post("/chat")
def chat(req: ChatRequest):
    global latest_analysis_result
    try:
        if req.use_llm:
            try:
                from src.llm_explainer import answer_with_gemini
                answer = answer_with_gemini(req.question, context=req.context or latest_analysis_result, language=req.language)
                return {"answer": answer, "mode": "gemini"}
            except Exception as e:
                print(f"Gemini error: {e}")
                pass

        assessment_data = load_json_file(ASSESSMENT_PATH)
        risk_report = load_json_file(RISK_REPORT_PATH)
        recommendations_data = load_json_file(RECOMMENDATIONS_PATH)
        answer = answer_question(req.question, assessment_data, risk_report, recommendations_data)
        return {"answer": answer, "mode": "rule-based"}
    except Exception as e:
        return {"answer": f"I need to run an analysis first. Please complete the company setup form. ({str(e)})", "mode": "error"}

@app.get("/results")
def get_results():
    try:
        risk_report = load_json_file(RISK_REPORT_PATH)
        recommendations_data = load_json_file(RECOMMENDATIONS_PATH)
        assessment_data = load_json_file(ASSESSMENT_PATH)
        return {
            "ok": True,
            "risk_report": risk_report,
            "recommendations": recommendations_data,
            "assessment": assessment_data
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}

def build_company_json(input_data: dict) -> dict:
    """Map frontend form input to the pharma compliance company schema."""
    company = input_data.get("company", {})
    compliance = input_data.get("compliance", {})

    base = {
        "company_name": company.get("name", ""),
        "manufacturer_name": company.get("name", ""),
        "regulatory_scope": [],
        "licenses": [],
        "products": [],
        "batches": [],
        "quality_records": [],
        "raw_materials_and_vendors": [],
        "equipment_records": [],
        "deviations_and_capa": [],
        "inspection_records": [],
        "storage_records": [],
        "documents": [],
        "audit_trail_logs": []
    }

    # Map regulatory scope
    regulatory = input_data.get("regulatory", "All")
    primary = company.get("primary_compliance", "All")
    
    if regulatory and regulatory != "All":
        base["regulatory_scope"] = [regulatory]
    else:
        if primary == "All":
            base["regulatory_scope"] = ["CDSCO", "GMP", "NPPA", "SLA"]
        elif primary == "CDSCO (Central Drug Authority)":
            base["regulatory_scope"] = ["CDSCO"]
        elif primary == "GMP (Storage)":
            base["regulatory_scope"] = ["GMP"]
        elif primary == "SLA (Licence)":
            base["regulatory_scope"] = ["SLA"]
        elif primary == "NPPA (Pricing)":
            base["regulatory_scope"] = ["NPPA"]
        else:
            base["regulatory_scope"] = ["CDSCO", "GMP", "NPPA", "SLA"]

    # Map licenses
    if company.get("license_number"):
        base["licenses"].append({
            "license_number": company.get("license_number"),
            "license_issue_date": company.get("license_issue_date", ""),
            "license_expiry_date": company.get("license_expiry_date", ""),
            "issuing_authority": company.get("issuing_authority", "")
        })

    # Map products
    if compliance.get("product_name"):
        base["products"].append({
            "product_name": compliance.get("product_name"),
            "formulation_type": compliance.get("formulation_type", ""),
            "dosage_strength": compliance.get("dosage_strength", ""),
            "mrp": float(compliance.get("mrp", 0)) if compliance.get("mrp") else 0.0,
            "nppa_ceiling_price": float(compliance.get("nppa_ceiling_price", 0)) if compliance.get("nppa_ceiling_price") else 0.0,
            "price_to_retailer": float(compliance.get("mrp", 0)) * 0.8 if compliance.get("mrp") else 0.0,
        })

    # Map batches and quality records
    if compliance.get("batch_status"):
        batch_id = "BATCH-001"
        dist_status = compliance.get("distribution_status", "")
        base["batches"].append({
            "batch_id": batch_id,
            "product_name": compliance.get("product_name", ""),
            "manufacturing_date": "2026-01-01",
            "process_steps": compliance.get("process_steps", []),
            "approval_status": compliance.get("batch_status"),
            "distributor": "Demo Distributor" if dist_status == "Full" else "",
            "dispatch_details": "Demo Dispatch" if dist_status == "Full" else "",
            "sale_date": "2026-02-01" if dist_status == "Full" else "",
            "invoice_id": "INV-001" if dist_status == "Full" else "",
            "customer_type": "Retail" if dist_status == "Full" else ""
        })

        qc_status = compliance.get("qc_result", "")
        test_results = []
        approval_status = ""
        if qc_status == "All Pass":
            test_results = ["Pass", "Pass", "Pass"]
            approval_status = "Approved"
        elif qc_status == "Some Fail":
            test_results = ["Pass", "Fail", "Pass"]
            approval_status = "Not Approved"

        if qc_status != "Not Done":
            base["quality_records"].append({
                "batch_id": batch_id,
                "test_parameters": ["Assay", "Dissolution", "Uniformity"],
                "test_results": test_results,
                "approval_status": approval_status,
                "coa_reference": "COA-001" if approval_status == "Approved" else ""
            })

    # Map vendors
    vendor_status = compliance.get("vendor_status", "")
    if vendor_status == "All Approved":
        base["raw_materials_and_vendors"].append({
            "supplier_name": "Demo Supplier",
            "approval_status": "Approved",
            "specifications": ["Spec 1", "Spec 2"]
        })
    elif vendor_status == "Some Pending":
        base["raw_materials_and_vendors"].append({
            "supplier_name": "Demo Supplier",
            "approval_status": "Under review",
            "specifications": []
        })

    # Map equipment
    equip_status = compliance.get("equipment_status", "")
    if equip_status == "All Current":
        base["equipment_records"].append({
            "equipment_id": "EQ-001",
            "last_calibration_date": "2026-01-01",
            "next_due_date": "2027-01-01",
            "maintenance_status": "Active"
        })
    elif equip_status == "Some Overdue":
        base["equipment_records"].append({
            "equipment_id": "EQ-001",
            "last_calibration_date": "2024-01-01",
            "next_due_date": "2025-01-01",
            "maintenance_status": "Calibration overdue"
        })

    # Map CAPA
    capa_status = compliance.get("capa_status", "")
    if capa_status == "All Closed":
        base["deviations_and_capa"].append({
            "issue": "Demo Issue",
            "root_cause": "Demo Cause",
            "corrective_action": "Demo Action",
            "closure_status": "Closed"
        })
    elif capa_status == "Some Open":
        base["deviations_and_capa"].append({
            "issue": "Demo Issue",
            "root_cause": "Demo Cause",
            "corrective_action": "Demo Action",
            "closure_status": "Open"
        })

    # Map Storage
    storage_sys = compliance.get("storage_monitoring", "")
    temp_status = compliance.get("storage_temp_status", "")
    if storage_sys != "None":
        base["storage_records"].append({
            "product_name": compliance.get("product_name", ""),
            "batch_id": "BATCH-001",
            "storage_temperature": "25 C",
            "storage_temperature_range": "20-25 C" if temp_status == "Within Range" else "",
            "monitoring_system": storage_sys,
            "temperature_logs": ["24 C", "25 C"]
        })

    # Map Inspection
    insp_status = compliance.get("inspection_status", "")
    if insp_status != "None" and insp_status != "":
        base["inspection_records"].append({
            "inspection_date": compliance.get("inspection_date", "2026-01-01"),
            "inspector_name": "Demo Inspector",
            "inspection_observation": "Demo Observation",
            "compliance_status": insp_status
        })

    # Map Documents
    doc_control = compliance.get("document_control", "")
    if doc_control == "Full":
        base["documents"].append({
            "document_id": "DOC-001",
            "document_version": "v1.0",
            "record_changes": ["Initial release"]
        })
    elif doc_control == "Partial":
        base["documents"].append({
            "document_id": "DOC-001",
            "document_version": "",
            "record_changes": []
        })

    # Map Audit Trail
    audit = compliance.get("audit_trail", "")
    if audit == "Full":
        base["audit_trail_logs"].append({
            "user_id": "admin",
            "action": "Demo action",
            "timestamp": "2026-01-01T12:00:00",
            "record_changes": ["Demo change"]
        })
    elif audit == "Partial":
        base["audit_trail_logs"].append({
            "user_id": "admin",
            "action": "",
            "timestamp": "",
            "record_changes": []
        })

    return base
