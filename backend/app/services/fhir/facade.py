"""ANVAYA SAṂHATI — FHIR R4 Interoperability Facade
Adapted from Medplum standards core.
Translates internal ANVAYA relational entities to HL7 FHIR R4 compliant JSON schemas.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timezone


def map_patient_to_fhir(patient: Any) -> Dict[str, Any]:
    """Converts an internal ANVAYA Patient model to a standard HL7 FHIR R4 Patient resource."""
    p_id = str(patient.id) if hasattr(patient, "id") else str(patient.get("id"))
    mrn = patient.patient_id if hasattr(patient, "patient_id") else patient.get("patient_id", "MRN-UNKNOWN")
    first_name = patient.first_name if hasattr(patient, "first_name") else patient.get("first_name", "")
    last_name = patient.last_name if hasattr(patient, "last_name") else patient.get("last_name", "")
    gender = patient.gender.lower() if hasattr(patient, "gender") else str(patient.get("gender", "unknown")).lower()
    raw_dob = (getattr(patient, "date_of_birth", None) or getattr(patient, "dob", None)) if hasattr(patient, "id") else (patient.get("date_of_birth") or patient.get("dob"))
    dob = raw_dob.isoformat() if hasattr(raw_dob, "isoformat") else raw_dob

    return {
        "resourceType": "Patient",
        "id": p_id,
        "identifier": [
            {
                "system": "urn:anvaya:mrn",
                "value": mrn,
                "use": "usual"
            }
        ],
        "active": True,
        "name": [
            {
                "use": "official",
                "family": last_name,
                "given": [first_name]
            }
        ],
        "gender": gender if gender in ["male", "female", "other", "unknown"] else "unknown",
        **({"birthDate": str(dob)} if dob else {}),
        "telecom": [
            {
                "system": "phone",
                "value": (getattr(patient, "mobile", None) or getattr(patient, "phone", "")) if hasattr(patient, "id") else (patient.get("mobile") or patient.get("phone", "")),
                "use": "mobile"
            }
        ]
    }


def map_vitals_to_fhir_observations(patient_id: str, vitals: Any) -> List[Dict[str, Any]]:
    """Converts vital signs into an array of FHIR R4 Observation resources."""
    obs_list = []
    ts = datetime.now(timezone.utc).isoformat()

    if hasattr(vitals, "heart_rate") and vitals.heart_rate:
        obs_list.append({
            "resourceType": "Observation",
            "status": "final",
            "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "vital-signs"}]}],
            "code": {"coding": [{"system": "http://loinc.org", "code": "8867-4", "display": "Heart rate"}]},
            "subject": {"reference": f"Patient/{patient_id}"},
            "effectiveDateTime": ts,
            "valueQuantity": {"value": vitals.heart_rate, "unit": "beats/minute", "system": "http://unitsofmeasure.org", "code": "/min"}
        })

    if hasattr(vitals, "spo2") and vitals.spo2:
        obs_list.append({
            "resourceType": "Observation",
            "status": "final",
            "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "vital-signs"}]}],
            "code": {"coding": [{"system": "http://loinc.org", "code": "2708-6", "display": "Oxygen saturation in Arterial blood"}]},
            "subject": {"reference": f"Patient/{patient_id}"},
            "effectiveDateTime": ts,
            "valueQuantity": {"value": vitals.spo2, "unit": "%", "system": "http://unitsofmeasure.org", "code": "%"}
        })

    return obs_list
