from datetime import datetime
from decimal import Decimal

from sqlalchemy import func

from app.models.phase6 import InsuranceClaim, PreAuthorization
from app.services.billing_service import local_day, money

COMMITTED_CLAIMS = {"APPROVED", "PARTIALLY_APPROVED", "SETTLED"}


def remaining_coverage(db, policy, exclude_claim=None):
    query = db.query(func.coalesce(func.sum(InsuranceClaim.approved_amount), 0)).filter(
        InsuranceClaim.policy_id == policy.id, InsuranceClaim.status.in_(COMMITTED_CLAIMS),
    )
    if exclude_claim:
        query = query.filter(InsuranceClaim.id != exclude_claim)
    return max(Decimal(0), money(policy.coverage_amount) - money(query.scalar()))


def estimate_coverage(db, invoice, policy, exclude_claim=None):
    rules = policy.coverage_rules
    gross = money(invoice.total_amount)
    if not rules:
        return {"status": "RULES_UNCONFIRMED", "gross": gross, "patient_payable": gross, "items": []}
    balance = remaining_coverage(db, policy, exclude_claim)
    covered_types, excluded_types = set(rules["covered_types"]), set(rules["excluded_types"])
    eligible, remaining_gross = Decimal(0), max(Decimal(0), gross)
    lines, category_used = [], {}
    # Apply invoice discounts and rounding proportionally before coverage.
    denominator = money(invoice.subtotal + invoice.tax_amount)
    for item in sorted(invoice.items, key=lambda row: ((row.tariff_snapshot or {}).get("occurred_at") or "", row.id)):
        snapshot = item.tariff_snapshot or {}
        occurred = snapshot.get("occurred_at")
        date_of_service = local_day(datetime.fromisoformat(occurred)) if occurred else local_day(invoice.created_at)
        charge = money(item.amount) + money(snapshot.get("tax_amount", 0))
        net = min(remaining_gross, max(Decimal(0), money(charge * gross / denominator))) if denominator > 0 else Decimal(0)
        remaining_gross -= net
        kind = item.charge_type
        valid = policy.status == "ACTIVE" and policy.valid_from <= date_of_service <= policy.valid_to
        allowed = (valid and kind in covered_types and kind not in excluded_types
                   and item.source_entity_id not in rules["excluded_source_ids"]
                   and snapshot.get("product_id") not in rules.get("excluded_product_ids", ()))
        if kind == "ROOM" and rules["allowed_room_codes"] and snapshot.get("service_code") not in rules["allowed_room_codes"]:
            allowed = False
        value = net if allowed else Decimal(0)
        if kind == "ROOM" and rules["daily_room_limit"] is not None:
            value = min(value, money(rules["daily_room_limit"]))
        if kind in rules["service_limits"]:
            value = min(value, max(Decimal(0), money(rules["service_limits"][kind]) - category_used.get(kind, Decimal(0))))
        category_used[kind] = category_used.get(kind, Decimal(0)) + value
        eligible += value
        lines.append({"invoice_item_id": item.id, "date": date_of_service.isoformat(),
                      "date_basis": "SERVICE_DATE" if occurred else "INVOICE_DATE",
                      "gross": net, "eligible": value, "covered": allowed})
    deductible = min(money(rules["deductible"]), eligible)
    copay = money((eligible - deductible) * money(rules["copay_percent"]) / 100)
    potential = min(balance, eligible - deductible - copay)
    preauth = None
    if invoice.admission_id:
        preauth = db.query(PreAuthorization).filter_by(policy_id=policy.id, admission_id=invoice.admission_id).order_by(
            PreAuthorization.created_at.desc(), PreAuthorization.id,
        ).first()
    pending = rules["preauthorization_required"] and (not preauth or preauth.status != "APPROVED")
    if rules["preauthorization_required"] and not pending:
        potential = min(potential, money(preauth.approved_amount))
    return {"status": "PREAUTHORIZATION_PENDING" if pending else "ESTIMATE",
            "preauthorization": preauth.status if preauth else None, "gross": gross, "eligible": eligible,
            "non_covered": gross - eligible, "deductible": deductible, "copayment": copay,
            "available_coverage": balance, "potential_insurer": potential,
            "estimated_patient_share": gross - potential, "patient_payable": gross,
            "items": lines}
