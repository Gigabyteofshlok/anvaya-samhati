from enum import Enum
from typing import Dict, List, Set

class SystemRole(str, Enum):
    SUPER_ADMIN = "SUPER_ADMIN"
    HOSPITAL_ADMIN = "HOSPITAL_ADMIN"
    DOCTOR = "DOCTOR"
    NURSE = "NURSE"
    RECEPTION = "RECEPTION"
    PATIENT = "PATIENT"
    LAB_TECHNICIAN = "LAB_TECHNICIAN"
    RADIOLOGIST = "RADIOLOGIST"
    PHARMACIST = "PHARMACIST"
    BILLING = "BILLING"
    INSURANCE_TPA = "INSURANCE_TPA"
    OPERATIONS = "OPERATIONS"
    HOUSEKEEPING = "HOUSEKEEPING"
    SECURITY = "SECURITY"
    TECHNICIAN = "TECHNICIAN"

ALL_PERMISSIONS = {
    "patient.view",
    "patient.create",
    "patient.update",
    "encounter.view",
    "encounter.create",
    "encounter.update",
    "admission.view",
    "admission.create",
    "admission.update",
    "admission.discharge",
    "bed.view",
    "bed.assign",
    "bed.release",
    "bed.clean",
    "bed.manage",
    "clinical.view",
    "clinical.staff",
    "clinical.write",
    "vitals.view",
    "vitals.write",
    "user.view",
    "user.manage",
    "organization.view",
    "organization.manage",
    "audit.view",
    "dashboard.view",
    "lab.view", "lab.manage",
    "pharmacy.view", "pharmacy.manage",
    "billing.view", "billing.manage",
    "insurance.view", "insurance.manage",
    "discharge.view", "discharge.manage",
    "ai.view",
    "copilot.view", "copilot.review",
    "contradiction.view", "contradiction.review",
    "voice.write",
    "imaging.write",
    "ops.view",
    "mlops.view",
    "blockchain.view",
    "federated.view",
    "consent.view", "consent.manage",
    "appointment.view", "appointment.manage",
    "mimic.view",
}

ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    SystemRole.SUPER_ADMIN.value: ALL_PERMISSIONS,
    SystemRole.HOSPITAL_ADMIN.value: ALL_PERMISSIONS - {"clinical.write", "vitals.write", "copilot.review"},
    SystemRole.DOCTOR.value: {
        "patient.view", "user.view",
        "encounter.view", "encounter.create", "encounter.update",
        "admission.view", "admission.discharge",
        "bed.view",
        "clinical.view", "clinical.staff", "clinical.write",
        "vitals.view", "vitals.write",
        "dashboard.view", "lab.view", "lab.manage",
        "pharmacy.view", "pharmacy.manage",
        "billing.view", "insurance.view",
        "discharge.view", "discharge.manage",
        "ai.view", "copilot.view", "copilot.review",
        "contradiction.view", "contradiction.review",
        "voice.write", "imaging.write",
        "ops.view", "mlops.view", "blockchain.view", "federated.view",
        "consent.view", "consent.manage",
        "appointment.view", "appointment.manage",
        "mimic.view",
    },
    SystemRole.NURSE.value: {
        "patient.view", "user.view",
        "encounter.view",
        "admission.view",
        "bed.view", "bed.clean",
        "clinical.view", "clinical.staff", "clinical.write",
        "vitals.view", "vitals.write",
        "dashboard.view", "lab.view", "pharmacy.view", "discharge.view",
        "ai.view", "copilot.view", "contradiction.view",
        "voice.write", "consent.view", "appointment.view",
    },
    SystemRole.RECEPTION.value: {
        "patient.view", "patient.create", "patient.update", "user.view",
        "encounter.view", "encounter.create", "encounter.update",
        "admission.view", "admission.create",
        "bed.view", "bed.assign",
        "dashboard.view",
        "appointment.view", "appointment.manage",
        "consent.view", "consent.manage",
    },
    SystemRole.PATIENT.value: {
        "patient.view",
        "encounter.view",
        "clinical.view",
        "vitals.view", "lab.view", "pharmacy.view",
        "billing.view", "insurance.view", "discharge.view",
        "consent.view", "consent.manage",
    },
    SystemRole.LAB_TECHNICIAN.value: {
        "patient.view", "user.view", "clinical.view", "clinical.staff", "lab.view", "lab.manage",
    },
    SystemRole.RADIOLOGIST.value: {
        "patient.view", "user.view", "clinical.view", "clinical.staff", "imaging.write", "copilot.view",
    },
    SystemRole.PHARMACIST.value: {
        "patient.view", "user.view", "clinical.view", "clinical.staff",
        "pharmacy.view", "pharmacy.manage", "contradiction.view", "ai.view",
    },
    SystemRole.BILLING.value: {
        "patient.view", "user.view", "admission.view", "dashboard.view", "billing.view", "billing.manage",
    },
    SystemRole.INSURANCE_TPA.value: {
        "patient.view", "user.view", "admission.view", "insurance.view", "insurance.manage",
    },
    SystemRole.OPERATIONS.value: {
        "bed.view", "admission.view", "dashboard.view", "user.view",
        "ops.view", "ai.view", "mlops.view", "blockchain.view", "federated.view", "mimic.view",
    },
    SystemRole.HOUSEKEEPING.value: {
        "bed.view", "bed.clean",
    },
    SystemRole.SECURITY.value: {
        "audit.view", "blockchain.view",
    },
    SystemRole.TECHNICIAN.value: {
        "bed.view", "bed.manage", "imaging.write",
    },
}
