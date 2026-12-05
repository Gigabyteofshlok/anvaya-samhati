"""ANVAYA SAṂHATI — Organization & Branch Management Service
Provides idempotent initialization, branch listing, and hierarchy management.
"""

from typing import List
from sqlalchemy.orm import Session
from app.models.organization import HospitalGroup, Branch, Department

DEFAULT_BRANCHES = [
    ("CENTRAL", "ANVAYA Central Hospital", "Navi Mumbai", "+91 22 4100 1000"),
    ("CITY", "ANVAYA City Hospital", "Pune", "+91 20 4100 2000"),
    ("RIVERSIDE", "ANVAYA Riverside Hospital", "Mumbai", "+91 22 4100 3000")
]

DEFAULT_DEPARTMENTS = [
    ("EMERGENCY", "Emergency"),
    ("MEDICINE", "General Medicine"),
    ("CARDIOLOGY", "Cardiology"),
    ("SURGERY", "General Surgery"),
    ("ORTHOPEDICS", "Orthopedics"),
    ("PEDIATRICS", "Pediatrics"),
    ("RADIOLOGY", "Radiology"),
    ("PATHOLOGY", "Pathology"),
    ("PHARMACY", "Pharmacy"),
    ("BILLING", "Billing & Revenue"),
    ("INSURANCE", "Insurance & TPA"),
    ("ADMIN", "Administration")
]


def ensure_default_organization_and_branches(db: Session) -> List[Branch]:
    """Ensures at least one hospital group and default branches exist in the database.
    Idempotent: If branches exist, returns existing active branches without modifying.
    """
    existing_branches = db.query(Branch).filter(Branch.is_active == True).order_by(Branch.name).all()
    if existing_branches:
        return existing_branches

    # Check or create group
    group = db.query(HospitalGroup).first()
    if not group:
        group = HospitalGroup(
            name="ANVAYA Healthcare Network",
            code="ANVAYA-NET",
            description="Synthetic academic demonstration network. Not for clinical use."
        )
        db.add(group)
        db.flush()

    for code, name, city, phone in DEFAULT_BRANCHES:
        branch = db.query(Branch).filter(Branch.code == code).first()
        if not branch:
            branch = Branch(
                group_id=group.id,
                code=code,
                name=name,
                address=f"Synthetic Campus, {city}, Maharashtra",
                phone=phone,
                is_active=True
            )
            db.add(branch)
            db.flush()

            # Add default departments for new branch
            for dept_code, dept_name in DEFAULT_DEPARTMENTS:
                full_code = f"{code}-{dept_code}"
                if not db.query(Department).filter(Department.code == full_code).first():
                    dept = Department(
                        branch_id=branch.id,
                        code=full_code,
                        name=dept_name,
                        description=f"{dept_name} at {name}",
                        is_active=True
                    )
                    db.add(dept)

    db.commit()
    return db.query(Branch).filter(Branch.is_active == True).order_by(Branch.name).all()
