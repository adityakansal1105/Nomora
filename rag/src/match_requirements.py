"""Match regulatory requirements to company evidence and attributes."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable


BASE_DIR = Path(__file__).resolve().parents[1]
REQUIREMENTS_PATH = BASE_DIR / "data" / "processed" / "requirements.json"
COMPANY_DATA_PATH = BASE_DIR / "data" / "company_samples" / "company_data.json"
FALLBACK_SCHEMA_PATH = BASE_DIR / "schemas" / "company_schema.json"
OUTPUT_PATH = BASE_DIR / "data" / "processed" / "compliance_assessment.json"
REFERENCE_DATE = date(2026, 4, 17)

AssessmentFn = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]


def load_json_file(path: Path) -> Any:
    """Load JSON from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


def is_meaningful(value: Any) -> bool:
    """Treat blank placeholders as missing data."""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, list):
        return any(is_meaningful(item) for item in value)
    if isinstance(value, dict):
        return any(is_meaningful(item) for item in value.values())
    return bool(value)


def collect_attribute_values(data: Any, attribute_name: str) -> list[Any]:
    """Recursively collect values for a target attribute from nested JSON."""
    matches: list[Any] = []

    if isinstance(data, dict):
        for key, value in data.items():
            if key == attribute_name and is_meaningful(value):
                matches.append(value)
            matches.extend(collect_attribute_values(value, attribute_name))
    elif isinstance(data, list):
        for item in data:
            matches.extend(collect_attribute_values(item, attribute_name))

    return matches


def summarize_values(values: list[Any]) -> list[str]:
    """Create short evidence snippets for the output JSON."""
    summaries: list[str] = []

    for value in values[:3]:
        if isinstance(value, list):
            summaries.append(", ".join(str(item) for item in value[:3]))
        elif isinstance(value, dict):
            snippets = []
            for key, item in list(value.items())[:3]:
                snippets.append(f"{key}={item}")
            summaries.append(", ".join(snippets))
        else:
            summaries.append(str(value))

    return summaries


def parse_date(value: str) -> date | None:
    """Parse an ISO-like date safely."""
    if not isinstance(value, str) or not value.strip():
        return None

    cleaned = value.strip().split("T")[0]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def build_attribute_summary(company_data: dict[str, Any], required_attributes: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    """Collect evidence snippets for required attributes."""
    matched_attributes: list[dict[str, Any]] = []
    missing_attributes: list[str] = []

    for attribute_name in required_attributes:
        values = collect_attribute_values(company_data, attribute_name)
        if values:
            matched_attributes.append(
                {
                    "attribute": attribute_name,
                    "sample_values": summarize_values(values),
                }
            )
        else:
            missing_attributes.append(attribute_name)

    return matched_attributes, missing_attributes


def make_result(
    status: str,
    reason: str,
    evidence: list[str] | None = None,
    missing: list[str] | None = None,
    failing: list[str] | None = None,
    coverage_ratio: float | None = None,
) -> dict[str, Any]:
    """Return a normalized rule-evaluation payload."""
    return {
        "status": status,
        "reason": reason,
        "evidence": evidence or [],
        "missing_attributes": missing or [],
        "failing_attributes": failing or [],
        "coverage_ratio": coverage_ratio,
    }


def all_fields_present(records: list[dict[str, Any]], fields: list[str]) -> bool:
    """Check whether all records contain all target fields."""
    if not records:
        return False
    for record in records:
        for field in fields:
            if not is_meaningful(record.get(field)):
                return False
    return True


def released_batches(company_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return batches that appear commercially released."""
    return [
        batch
        for batch in company_data.get("batches", [])
        if str(batch.get("approval_status", "")).strip().lower() == "released"
    ]


def approved_quality_records(company_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Index quality records by batch for approved batches."""
    indexed: dict[str, dict[str, Any]] = {}
    for record in company_data.get("quality_records", []):
        batch_id = record.get("batch_id")
        if is_meaningful(batch_id):
            indexed[str(batch_id)] = record
    return indexed


def valid_license_check(company_data: dict[str, Any], authority_hint: str | None = None) -> dict[str, Any]:
    """Check whether a current license exists."""
    licenses = company_data.get("licenses", [])
    if not licenses:
        return make_result("non_compliant", "No license records found.", missing=["license_number", "license_issue_date", "license_expiry_date"])

    valid_licenses: list[str] = []
    expired_licenses: list[str] = []

    for license_record in licenses:
        number = str(license_record.get("license_number", "")).strip()
        issue_date = parse_date(str(license_record.get("license_issue_date", "")))
        expiry_date = parse_date(str(license_record.get("license_expiry_date", "")))
        authority = str(license_record.get("issuing_authority", "")).strip().lower()
        matches_authority = authority_hint is None or authority_hint.lower() in authority

        if number and issue_date and expiry_date and expiry_date >= REFERENCE_DATE and matches_authority:
            valid_licenses.append(number)
        elif number and expiry_date and matches_authority:
            expired_licenses.append(number)

    if valid_licenses:
        return make_result("compliant", "At least one current valid manufacturing license is present.", evidence=valid_licenses, coverage_ratio=1.0)
    if expired_licenses:
        return make_result("non_compliant", "License records exist but the relevant license is expired.", evidence=expired_licenses, missing=["license_expiry_date"], coverage_ratio=0.33)
    return make_result("partial", "License data exists but does not fully prove current validity.", missing=["license_number", "license_issue_date", "license_expiry_date"], coverage_ratio=0.33)


def evaluate_batch_records(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check BMR completeness for all batches."""
    batches = company_data.get("batches", [])
    if not batches:
        return make_result("non_compliant", "No batch records found.", missing=["batch_id", "manufacturing_date", "process_steps"])

    incomplete = [
        str(batch.get("batch_id", "unknown"))
        for batch in batches
        if not (is_meaningful(batch.get("batch_id")) and is_meaningful(batch.get("manufacturing_date")) and is_meaningful(batch.get("process_steps")))
    ]

    if not incomplete:
        return make_result("compliant", "All batches contain core manufacturing record fields.", evidence=[str(batch.get("batch_id")) for batch in batches], coverage_ratio=1.0)
    if len(incomplete) < len(batches):
        return make_result("partial", "Some batches have incomplete manufacturing record data.", evidence=incomplete, missing=["batch_id", "manufacturing_date", "process_steps"], coverage_ratio=round((len(batches) - len(incomplete)) / len(batches), 2))
    return make_result("non_compliant", "All visible batch records are incomplete.", evidence=incomplete, missing=["batch_id", "manufacturing_date", "process_steps"], coverage_ratio=0.0)


def evaluate_quality_release(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check whether released batches have approved quality evidence."""
    released = released_batches(company_data)
    quality_map = approved_quality_records(company_data)

    if not released:
        return make_result("insufficient_data", "No released batches found to assess quality release.", missing=["batch_id", "approval_status"])

    missing_quality: list[str] = []
    partial_quality: list[str] = []

    for batch in released:
        batch_id = str(batch.get("batch_id", "unknown"))
        record = quality_map.get(batch_id)
        if record is None:
            missing_quality.append(batch_id)
            continue

        approved = str(record.get("approval_status", "")).strip().lower() == "approved"
        complete = is_meaningful(record.get("test_parameters")) and is_meaningful(record.get("test_results"))
        if not (approved and complete):
            partial_quality.append(batch_id)

    if not missing_quality and not partial_quality:
        return make_result("compliant", "All released batches have approved quality evidence.", evidence=[str(batch["batch_id"]) for batch in released], coverage_ratio=1.0)
    if len(missing_quality) + len(partial_quality) < len(released):
        return make_result("partial", "Some released batches are missing complete approved quality evidence.", evidence=missing_quality + partial_quality, missing=["test_parameters", "test_results", "approval_status"], coverage_ratio=round((len(released) - len(missing_quality) - len(partial_quality)) / len(released), 2))
    return make_result("non_compliant", "Released batches lack complete approved quality evidence.", evidence=missing_quality + partial_quality, missing=["test_parameters", "test_results", "approval_status"], coverage_ratio=0.0)


def evaluate_vendor_qualification(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check vendor approval and specification completeness."""
    vendors = company_data.get("raw_materials_and_vendors", [])
    if not vendors:
        return make_result("non_compliant", "No raw material or vendor qualification data found.", missing=["supplier_name", "approval_status", "specifications"])

    approved_complete = 0
    issues: list[str] = []

    for vendor in vendors:
        supplier = str(vendor.get("supplier_name", "unknown"))
        approved = str(vendor.get("approval_status", "")).strip().lower() == "approved"
        specs_present = is_meaningful(vendor.get("specifications"))
        if approved and specs_present:
            approved_complete += 1
        else:
            issues.append(supplier)

    if approved_complete == len(vendors):
        return make_result("compliant", "All vendors are approved with specifications.", evidence=[str(vendor.get("supplier_name")) for vendor in vendors], coverage_ratio=1.0)
    if approved_complete > 0:
        return make_result("partial", "Some vendors are not fully qualified or lack specifications.", evidence=issues, failing=["approval_status", "specifications"], coverage_ratio=round(approved_complete / len(vendors), 2))
    return make_result("non_compliant", "No vendor appears fully qualified against the visible records.", evidence=issues, failing=["approval_status", "specifications"], coverage_ratio=0.0)


def evaluate_equipment_calibration(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check whether equipment records are calibrated and not overdue."""
    equipment_records = company_data.get("equipment_records", [])
    if not equipment_records:
        return make_result("non_compliant", "No equipment calibration records found.", missing=["equipment_id", "last_calibration_date", "next_due_date"])

    overdue_or_incomplete: list[str] = []
    compliant_count = 0

    for record in equipment_records:
        equipment_id = str(record.get("equipment_id", "unknown"))
        next_due = parse_date(str(record.get("next_due_date", "")))
        last_done = parse_date(str(record.get("last_calibration_date", "")))
        status_text = str(record.get("maintenance_status", "")).strip().lower()
        overdue = next_due is None or last_done is None or next_due < REFERENCE_DATE or "overdue" in status_text
        if overdue:
            overdue_or_incomplete.append(equipment_id)
        else:
            compliant_count += 1

    if compliant_count == len(equipment_records):
        return make_result("compliant", "All equipment records appear calibrated and in-date.", evidence=[str(record.get("equipment_id")) for record in equipment_records], coverage_ratio=1.0)
    if compliant_count > 0:
        return make_result("partial", "Some equipment records are overdue or incomplete.", evidence=overdue_or_incomplete, failing=["last_calibration_date", "next_due_date"], coverage_ratio=round(compliant_count / len(equipment_records), 2))
    return make_result("non_compliant", "No visible equipment record is clearly in calibration.", evidence=overdue_or_incomplete, failing=["last_calibration_date", "next_due_date"], coverage_ratio=0.0)


def evaluate_capa_closure(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check deviation and CAPA closure discipline."""
    deviations = company_data.get("deviations_and_capa", [])
    if not deviations:
        return make_result("insufficient_data", "No deviation or CAPA records found.", missing=["issue", "root_cause", "corrective_action", "closure_status"])

    closed = 0
    open_items: list[str] = []

    for record in deviations:
        issue = str(record.get("issue", "unknown"))
        complete = all(
            is_meaningful(record.get(field))
            for field in ("issue", "root_cause", "corrective_action", "closure_status")
        )
        status_text = str(record.get("closure_status", "")).strip().lower()
        if complete and status_text in {"closed", "completed"}:
            closed += 1
        else:
            open_items.append(issue)

    if closed == len(deviations):
        return make_result("compliant", "All deviations have complete CAPA records and are closed.", evidence=[str(record.get("issue")) for record in deviations], coverage_ratio=1.0)
    if closed > 0:
        return make_result("partial", "Some deviations remain open or incompletely documented.", evidence=open_items, failing=["closure_status"], coverage_ratio=round(closed / len(deviations), 2))
    return make_result("non_compliant", "No deviation record is fully closed with complete CAPA evidence.", evidence=open_items, failing=["closure_status"], coverage_ratio=0.0)


def evaluate_distribution_traceability(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check released-batch distribution traceability."""
    released = released_batches(company_data)
    if not released:
        return make_result("insufficient_data", "No released batches found to assess distribution traceability.", missing=["batch_id", "distributor", "dispatch_details"])

    incomplete = [
        str(batch.get("batch_id", "unknown"))
        for batch in released
        if not all(is_meaningful(batch.get(field)) for field in ("batch_id", "distributor", "dispatch_details"))
    ]

    if not incomplete:
        return make_result("compliant", "Released batches have distributor and dispatch traceability.", evidence=[str(batch.get("batch_id")) for batch in released], coverage_ratio=1.0)
    if len(incomplete) < len(released):
        return make_result("partial", "Some released batches have incomplete distribution records.", evidence=incomplete, missing=["distributor", "dispatch_details"], coverage_ratio=round((len(released) - len(incomplete)) / len(released), 2))
    return make_result("non_compliant", "Released batches lack usable distribution traceability.", evidence=incomplete, missing=["distributor", "dispatch_details"], coverage_ratio=0.0)


def evaluate_audit_trail(company_data: dict[str, Any], require_document_link: bool = False) -> dict[str, Any]:
    """Check data integrity evidence."""
    logs = company_data.get("audit_trail_logs", [])
    documents = company_data.get("documents", [])

    log_ok = all_fields_present(logs, ["user_id", "action", "timestamp", "record_changes"])
    doc_ok = all_fields_present(documents, ["document_id", "document_version"])

    if log_ok and (doc_ok or not require_document_link):
        return make_result("compliant", "Audit trail and document-control evidence is present.", evidence=["audit_trail_logs", "documents"], coverage_ratio=1.0)
    if log_ok or doc_ok:
        missing = []
        if not log_ok:
            missing.extend(["user_id", "action", "timestamp", "record_changes"])
        if require_document_link and not doc_ok:
            missing.extend(["document_id", "document_version"])
        return make_result("partial", "Only part of the expected data-integrity evidence is present.", missing=missing, coverage_ratio=0.5)
    missing = ["user_id", "action", "timestamp", "record_changes"]
    if require_document_link:
        missing.extend(["document_id", "document_version"])
    return make_result("non_compliant", "No usable audit-trail evidence was found.", missing=missing, coverage_ratio=0.0)


def evaluate_nppa_ceiling(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check whether MRP stays within allowed ceiling price."""
    products = company_data.get("products", [])
    if not products:
        return make_result("non_compliant", "No product pricing data found.", missing=["product_name", "nppa_ceiling_price", "mrp"])

    compliant_count = 0
    breaches: list[str] = []

    for product in products:
        name = str(product.get("product_name", "unknown"))
        ceiling = product.get("nppa_ceiling_price")
        mrp = product.get("mrp")
        wpi_adjustment = product.get("wpi_adjustment", 0)

        if not isinstance(ceiling, (int, float)) or not isinstance(mrp, (int, float)):
            breaches.append(name)
            continue

        allowed_price = ceiling + float(wpi_adjustment)
        if mrp <= allowed_price:
            compliant_count += 1
        else:
            breaches.append(name)

    if compliant_count == len(products):
        return make_result("compliant", "All products are within NPPA ceiling after the configured adjustment.", evidence=[str(product.get("product_name")) for product in products], coverage_ratio=1.0)
    if compliant_count > 0:
        return make_result("partial", "Some products exceed the allowed NPPA ceiling price.", evidence=breaches, failing=["nppa_ceiling_price", "mrp", "wpi_adjustment"], coverage_ratio=round(compliant_count / len(products), 2))
    return make_result("non_compliant", "All visible products breach or fail to prove NPPA ceiling compliance.", evidence=breaches, failing=["nppa_ceiling_price", "mrp", "wpi_adjustment"], coverage_ratio=0.0)


def evaluate_nppa_trade(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check retailer pricing and sale traceability."""
    products = company_data.get("products", [])
    sold_batches = [batch for batch in company_data.get("batches", []) if is_meaningful(batch.get("invoice_id"))]

    if not products or not sold_batches:
        return make_result("insufficient_data", "Pricing or sold-batch trade records are incomplete.", missing=["price_to_retailer", "sale_date", "invoice_id", "customer_type"])

    product_ok = all(isinstance(product.get("price_to_retailer"), (int, float)) and product.get("price_to_retailer", 0) > 0 for product in products)
    batch_ok = all(all(is_meaningful(batch.get(field)) for field in ("sale_date", "invoice_id", "customer_type")) for batch in sold_batches)

    if product_ok and batch_ok:
        return make_result("compliant", "Trade pricing and sold-batch traceability are present.", evidence=[str(batch.get("batch_id")) for batch in sold_batches], coverage_ratio=1.0)
    if product_ok or batch_ok:
        return make_result("partial", "Trade records are only partially complete.", missing=["price_to_retailer", "sale_date", "invoice_id", "customer_type"], coverage_ratio=0.5)
    return make_result("non_compliant", "Trade pricing and sold-batch traceability are not proven.", missing=["price_to_retailer", "sale_date", "invoice_id", "customer_type"], coverage_ratio=0.0)


def evaluate_nppa_batch_traceability(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check sales traceability to batch and manufacturer."""
    sold_batches = [batch for batch in company_data.get("batches", []) if is_meaningful(batch.get("invoice_id"))]
    manufacturer = is_meaningful(company_data.get("manufacturer_name"))

    if not sold_batches:
        return make_result("insufficient_data", "No sold batch records found for NPPA traceability.", missing=["batch_id", "sale_date", "invoice_id"])

    complete = [
        batch
        for batch in sold_batches
        if all(is_meaningful(batch.get(field)) for field in ("batch_id", "sale_date", "invoice_id", "product_name"))
    ]

    if len(complete) == len(sold_batches) and manufacturer:
        return make_result("compliant", "Sold product records are traceable to batch and manufacturer.", evidence=[str(batch.get("batch_id")) for batch in sold_batches], coverage_ratio=1.0)
    if complete:
        return make_result("partial", "Some sold product records are not fully traceable.", evidence=[str(batch.get("batch_id")) for batch in sold_batches if batch not in complete], missing=["manufacturer_name", "batch_id", "sale_date", "invoice_id"], coverage_ratio=round(len(complete) / len(sold_batches), 2))
    return make_result("non_compliant", "Sold product records are not fully traceable to batch and manufacturer.", missing=["manufacturer_name", "batch_id", "sale_date", "invoice_id"], coverage_ratio=0.0)


def evaluate_inspection_records(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check inspection completeness."""
    records = company_data.get("inspection_records", [])
    if not records:
        return make_result("non_compliant", "No inspection records found.", missing=["inspection_date", "inspector_name", "inspection_observation"])

    complete = [record for record in records if all(is_meaningful(record.get(field)) for field in ("inspection_date", "inspector_name", "inspection_observation"))]
    if len(complete) == len(records):
        return make_result("compliant", "Inspection records contain date, inspector, and observations.", evidence=[str(record.get("inspection_date")) for record in records], coverage_ratio=1.0)
    if complete:
        return make_result("partial", "Some inspection records are incomplete.", missing=["inspection_date", "inspector_name", "inspection_observation"], coverage_ratio=round(len(complete) / len(records), 2))
    return make_result("non_compliant", "Inspection records are too incomplete to support compliance.", missing=["inspection_date", "inspector_name", "inspection_observation"], coverage_ratio=0.0)


def evaluate_inspection_status(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check facility compliance status from inspections."""
    records = company_data.get("inspection_records", [])
    if not records:
        return make_result("insufficient_data", "No inspection status records found.", missing=["compliance_status"])

    statuses = [str(record.get("compliance_status", "")).strip().lower() for record in records if is_meaningful(record.get("compliance_status"))]
    if not statuses:
        return make_result("insufficient_data", "Inspection records do not include compliance status.", missing=["compliance_status"])
    if all(status in {"compliant", "satisfactory", "acceptable"} for status in statuses):
        return make_result("compliant", "Inspection status is acceptable across visible records.", evidence=statuses, coverage_ratio=1.0)
    if any(status in {"minor observations", "conditional", "partially compliant"} for status in statuses):
        return make_result("partial", "Inspection records show minor observations or conditional status.", evidence=statuses, failing=["compliance_status"], coverage_ratio=0.5)
    return make_result("non_compliant", "Inspection records show non-compliant or adverse status.", evidence=statuses, failing=["compliance_status"], coverage_ratio=0.0)


def evaluate_storage_controls(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check storage monitoring completeness."""
    records = company_data.get("storage_records", [])
    if not records:
        return make_result("non_compliant", "No storage records found.", missing=["storage_temperature", "storage_temperature_range", "monitoring_system"])

    complete_count = 0
    issues: list[str] = []

    for record in records:
        batch_id = str(record.get("batch_id", "unknown"))
        complete = all(is_meaningful(record.get(field)) for field in ("storage_temperature", "storage_temperature_range", "monitoring_system"))
        logs_present = is_meaningful(record.get("temperature_logs"))
        if complete and logs_present:
            complete_count += 1
        else:
            issues.append(batch_id)

    if complete_count == len(records):
        return make_result("compliant", "All storage records show monitored controlled storage.", evidence=[str(record.get("batch_id")) for record in records], coverage_ratio=1.0)
    if complete_count > 0:
        return make_result("partial", "Some storage records are missing range, monitoring, or logs.", evidence=issues, missing=["storage_temperature", "storage_temperature_range", "monitoring_system"], failing=["temperature_logs"], coverage_ratio=round(complete_count / len(records), 2))
    return make_result("non_compliant", "No storage record clearly proves controlled monitored storage.", evidence=issues, missing=["storage_temperature", "storage_temperature_range", "monitoring_system"], failing=["temperature_logs"], coverage_ratio=0.0)


def evaluate_document_control(company_data: dict[str, Any]) -> dict[str, Any]:
    """Check document versioning and traceability."""
    documents = company_data.get("documents", [])
    if not documents:
        return make_result("non_compliant", "No controlled document records found.", missing=["document_id", "document_version"])

    complete = [
        document
        for document in documents
        if all(is_meaningful(document.get(field)) for field in ("document_id", "document_version"))
    ]
    if len(complete) == len(documents):
        return make_result("compliant", "Controlled documents are versioned and identifiable.", evidence=[str(document.get("document_id")) for document in documents], coverage_ratio=1.0)
    if complete:
        return make_result("partial", "Some documents are missing ID or version traceability.", missing=["document_id", "document_version"], coverage_ratio=round(len(complete) / len(documents), 2))
    return make_result("non_compliant", "Document control records are incomplete.", missing=["document_id", "document_version"], coverage_ratio=0.0)


def default_attribute_evaluation(requirement: dict[str, Any], company_data: dict[str, Any]) -> dict[str, Any]:
    """Fallback if no explicit rule is defined."""
    matched_attributes, missing_attributes = build_attribute_summary(company_data, requirement["required_company_attributes"])
    present_count = len(matched_attributes)
    required_count = len(requirement["required_company_attributes"])

    if required_count == 0:
        return make_result("insufficient_data", "Requirement has no mapped attributes.", coverage_ratio=0.0)
    if present_count == required_count:
        return make_result("compliant", "All mapped attributes are present.", coverage_ratio=1.0)
    if present_count > 0:
        return make_result("partial", "Only some mapped attributes are present.", missing=missing_attributes, coverage_ratio=round(present_count / required_count, 2))
    return make_result("non_compliant", "Mapped attributes are not present in company data.", missing=missing_attributes, coverage_ratio=0.0)


RULES: dict[str, AssessmentFn] = {
    "CDSCO-001": lambda req, data: valid_license_check(data),
    "CDSCO-002": lambda req, data: evaluate_batch_records(data),
    "CDSCO-003": lambda req, data: evaluate_quality_release(data),
    "CDSCO-004": lambda req, data: evaluate_vendor_qualification(data),
    "CDSCO-005": lambda req, data: evaluate_equipment_calibration(data),
    "CDSCO-006": lambda req, data: evaluate_capa_closure(data),
    "CDSCO-007": lambda req, data: evaluate_distribution_traceability(data),
    "CDSCO-008": lambda req, data: evaluate_audit_trail(data),
    "GMP-001": lambda req, data: evaluate_batch_records(data),
    "GMP-002": lambda req, data: evaluate_quality_release(data),
    "GMP-003": lambda req, data: evaluate_equipment_calibration(data),
    "GMP-004": lambda req, data: evaluate_vendor_qualification(data),
    "GMP-005": lambda req, data: evaluate_capa_closure(data),
    "GMP-006": lambda req, data: evaluate_audit_trail(data),
    "NPPA-001": lambda req, data: evaluate_nppa_ceiling(data),
    "NPPA-002": lambda req, data: evaluate_nppa_ceiling(data),
    "NPPA-003": lambda req, data: evaluate_nppa_trade(data),
    "NPPA-004": lambda req, data: evaluate_nppa_batch_traceability(data),
    "SLA-001": lambda req, data: valid_license_check(data, authority_hint="fda"),
    "SLA-002": lambda req, data: evaluate_inspection_records(data),
    "SLA-003": lambda req, data: evaluate_inspection_status(data),
    "SLA-004": lambda req, data: evaluate_batch_records(data),
    "SLA-005": lambda req, data: evaluate_storage_controls(data),
    "SLA-006": lambda req, data: evaluate_document_control(data),
    "SLA-007": lambda req, data: evaluate_audit_trail(data, require_document_link=True),
}


def build_assessment(requirement: dict[str, Any], company_data: dict[str, Any]) -> dict[str, Any]:
    """Assess one requirement against the available company data."""
    matched_attributes, derived_missing = build_attribute_summary(
        company_data,
        requirement["required_company_attributes"],
    )

    evaluator = RULES.get(requirement["requirement_id"], default_attribute_evaluation)
    rule_result = evaluator(requirement, company_data)
    missing_attributes = sorted(set(derived_missing + rule_result.get("missing_attributes", [])))
    failing_attributes = sorted(set(rule_result.get("failing_attributes", [])))

    coverage_ratio = rule_result.get("coverage_ratio")
    if coverage_ratio is None:
        required_count = len(requirement["required_company_attributes"])
        coverage_ratio = round(len(matched_attributes) / required_count, 2) if required_count else 0.0

    return {
        "requirement_id": requirement["requirement_id"],
        "regulatory_body": requirement["regulatory_body"],
        "domain": requirement["domain"],
        "requirement_text": requirement["requirement_text"],
        "severity": requirement["severity"],
        "status": rule_result["status"],
        "coverage_ratio": coverage_ratio,
        "matched_attributes": matched_attributes,
        "missing_attributes": missing_attributes,
        "failing_attributes": failing_attributes,
        "evaluation_reason": rule_result["reason"],
        "evaluation_evidence": rule_result.get("evidence", []),
        "source_document": requirement["source_document"],
        "source_page": requirement["source_page"],
        "source_excerpt": requirement["source_excerpt"],
    }


def main() -> None:
    requirements = load_json_file(REQUIREMENTS_PATH)
    company_data_path = COMPANY_DATA_PATH if COMPANY_DATA_PATH.exists() else FALLBACK_SCHEMA_PATH
    company_data = load_json_file(company_data_path)

    assessments = [build_assessment(requirement, company_data) for requirement in requirements]

    summary = {
        "company_data_source": str(company_data_path),
        "reference_date": REFERENCE_DATE.isoformat(),
        "total_requirements": len(assessments),
        "status_counts": {
            "compliant": sum(item["status"] == "compliant" for item in assessments),
            "partial": sum(item["status"] == "partial" for item in assessments),
            "non_compliant": sum(item["status"] == "non_compliant" for item in assessments),
            "insufficient_data": sum(item["status"] == "insufficient_data" for item in assessments),
        },
        "assessments": assessments,
    }

    OUTPUT_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Saved compliance assessment to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
