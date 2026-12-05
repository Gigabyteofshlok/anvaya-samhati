# ANVAYA SAṂHATI — Database Schema & Entity Relationships

The ANVAYA SAṂHATI data model is implemented in PostgreSQL using SQLAlchemy 2.0. This document provides the relational schema and an Entity-Relationship (ER) diagram reflecting the unified hospital database.

---

## 1. Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    BRANCH ||--o{ WARD : contains
    WARD ||--o{ BED : contains
    BRANCH ||--o{ PATIENT : registers
    BRANCH ||--o{ ADMISSION : manages

    PATIENT ||--o{ ENCOUNTER : has
    PATIENT ||--o{ ADMISSION : undergoes
    PATIENT ||--o{ PATIENT_EVENT : generates
    PATIENT ||--o{ LAB_ORDER : receives
    PATIENT ||--o{ PRESCRIPTION : prescribed
    PATIENT ||--o{ INVOICE : billed
    PATIENT ||--o{ CONSENT_TRANSACTION : authorizes

    USER ||--o{ ADMISSION : attends_as_doctor
    USER ||--o{ LAB_ORDER : orders
    USER ||--o{ PRESCRIPTION : writes

    ADMISSION ||--o| BED : allocates
    ENCOUNTER ||--o{ PATIENT_EVENT : logs
    LAB_ORDER ||--o{ LAB_RESULT : yields
    PRESCRIPTION ||--o{ PRESCRIPTION_ITEM : contains
    INVOICE ||--o{ INVOICE_ITEM : items
    INVOICE ||--o{ PAYMENT : collects

    PATIENT {
        uuid id PK
        string patient_id UK "ANVAYA-PID"
        string first_name
        string last_name
        date dob
        string gender
        string phone
        string blood_group
        uuid registered_branch_id FK
    }

    ADMISSION {
        uuid id PK
        string admission_number UK
        uuid patient_id FK
        uuid bed_id FK
        uuid attending_doctor_id FK
        string admission_type
        string status "ACTIVE, DISCHARGED"
        datetime admitted_at
        datetime discharged_at
    }

    BED {
        uuid id PK
        string bed_number
        uuid ward_id FK
        uuid branch_id FK
        string status "AVAILABLE, OCCUPIED, CLEANING..."
    }

    CONSENT_TRANSACTION {
        int sequence_id PK
        string patient_id
        string department
        string purpose
        boolean is_granted
        string previous_hash "SHA-256"
        string current_hash "SHA-256"
        datetime timestamp
    }
```

---

## 2. Core Relational Tables Catalog

### 2.1. `patients`
- Primary Key: `id` (UUID)
- Unique Key: `patient_id` (Canonical `ANVAYA-PID`)
- Demographics: `first_name`, `last_name`, `dob`, `gender`, `blood_group`, `phone`, `email`, `address`
- Clinical Meta: `allergies`, `chronic_conditions`, `emergency_contact_name`, `emergency_contact_phone`
- Foreign Keys: `registered_branch_id` → `branches.id`

### 2.2. `admissions`
- Primary Key: `id` (UUID)
- Unique Key: `admission_number` (e.g. `ADM-2026-0001`)
- Foreign Keys: `patient_id` → `patients.id`, `bed_id` → `beds.id`, `attending_doctor_id` → `users.id`, `branch_id` → `branches.id`
- Status: `status` (`ACTIVE`, `PENDING_DISCHARGE`, `DISCHARGED`, `CANCELLED`)
- Timestamps: `admitted_at`, `discharged_at`

### 2.3. `beds` & `wards`
- `wards`: `id` (UUID), `name`, `ward_type` (`GENERAL`, `ICU`, `EMERGENCY`, `SURGICAL`, `PEDIATRIC`), `floor`, `branch_id`
- `beds`: `id` (UUID), `bed_number`, `ward_id` → `wards.id`, `branch_id` → `branches.id`, `status` (`AVAILABLE`, `OCCUPIED`, `RESERVED`, `CLEANING`, `MAINTENANCE`, `ISOLATION`)

### 2.4. `encounters` & `patient_events`
- `encounters`: `id` (UUID), `patient_id` → `patients.id`, `doctor_id` → `users.id`, `encounter_type` (`OPD`, `IPD`, `EMERGENCY`), `status` (`ACTIVE`, `COMPLETED`), `chief_complaint`
- `patient_events`: `id` (UUID), `patient_id` → `patients.id`, `event_type` (`ADMISSION`, `VITALS_LOGGED`, `LAB_RESULT`, `PRESCRIPTION_ISSUED`, `DISCHARGE`), `title`, `description`, `timestamp`

### 2.5. Diagnostic & Pharmacy Tables (`phase5.py`)
- `lab_orders`: `id`, `patient_id`, `doctor_id`, `status` (`LAB_ORDERED`, `SAMPLE_COLLECTED`, `PROCESSING`, `RESULT_READY`, `VERIFIED`), `order_date`
- `lab_results`: `id`, `order_id` → `lab_orders.id`, `test_name`, `value`, `unit`, `reference_range`, `is_abnormal`, `verified_by`
- `medicines`: `id`, `name`, `generic_name`, `dosage_form`, `strength`, `reorder_threshold`
- `inventory_batches`: `id`, `medicine_id` → `medicines.id`, `batch_number`, `expiry_date`, `quantity_on_hand`, `unit_cost`, `selling_price`
- `prescriptions`: `id`, `patient_id`, `doctor_id`, `status` (`PRESCRIBED`, `PARTIALLY_DISPENSED`, `COMPLETED`)

### 2.6. Billing & Insurance Tables (`phase5.py`, `phase6.py`)
- `invoices`: `id`, `patient_id`, `invoice_number`, `total_amount`, `paid_amount`, `status` (`UNPAID`, `PARTIALLY_PAID`, `PAID`)
- `payments`: `id`, `invoice_id` → `invoices.id`, `amount`, `payment_method` (`CASH`, `CARD`, `UPI`), `reference_number`, `payment_date`
- `insurance_claims`: `id`, `patient_id`, `admission_id`, `insurance_company`, `policy_number`, `claim_amount`, `approved_amount`, `status`

### 2.7. Cryptographic Consent Ledger (`consent_hash_ledger`)
- `sequence_id`: Auto-incrementing integer sequence (1, 2, 3...)
- `patient_id`: String (`ANVAYA-PID` or UUID)
- `department`: String (`LABORATORY`, `PHARMACY`, `RADIOLOGY`, `RESEARCH`, `BILLING`)
- `purpose`: String (`TREATMENT`, `CLINICAL_TRIAL`, `THIRD_PARTY_AUDIT`)
- `is_granted`: Boolean (`True` = Access Granted, `False` = Access Revoked)
- `previous_hash`: 64-character SHA-256 hexadecimal digest of preceding block (Genesis block: 64 zeros)
- `current_hash`: 64-character SHA-256 digest: $\text{SHA256}(\text{prev\_hash} \parallel \text{patient\_id} \parallel \text{dept} \parallel \text{purpose} \parallel \text{is\_granted} \parallel \text{timestamp})$
