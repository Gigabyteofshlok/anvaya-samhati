from reportlab.lib import colors
from reportlab.platypus import Spacer, Table, TableStyle

from app.services.morya_documents import paragraph, render_morya


def render_billing_document(invoice, branch, payment=None, provisional=False, admission=None) -> bytes:
    currency = lambda value: f"INR {value:,.2f}"

    title = "Payment receipt" if payment else "PROVISIONAL estimate" if provisional else "Final invoice" if invoice.finalized_at else "Invoice statement"
    if invoice.status == "CREDIT_NOTE":
        title = "Credit note"
    story = [
        paragraph(f"Recorded billing branch: {branch.name}"),
        Spacer(1, 14),
        paragraph(f"Invoice {invoice.invoice_number} | {invoice.created_at:%Y-%m-%d} | {invoice.status}"),
        paragraph(f"Patient {invoice.patient.first_name} {invoice.patient.last_name} ({invoice.patient.patient_id})"),
    ]
    issued = invoice.created_at.date()
    birth = invoice.patient.date_of_birth
    age = issued.year - birth.year - ((issued.month, issued.day) < (birth.month, birth.day))
    story.append(paragraph(f"Age at issue {age} years  |  {invoice.patient.gender}"))
    if branch.address:
        story.append(paragraph(branch.address))
    if admission:
        story.append(paragraph(f"Admission {admission.admission_number}  |  Admitted {admission.admitted_at:%Y-%m-%d}"))
        if admission.discharged_at:
            story.append(paragraph(f"Discharged {admission.discharged_at:%Y-%m-%d}"))
        if admission.attending_doctor:
            story.append(paragraph(f"Attending physician: {admission.attending_doctor.full_name}"))
        if admission.bed:
            story.append(paragraph(f"Recorded bed: {admission.bed.ward.name} / {admission.bed.bed_number}"))
    elif invoice.admission_id:
        story.append(paragraph(f"Admission reference: {invoice.admission_id}"))
    if invoice.encounter_id:
        story.append(paragraph(f"Encounter reference: {invoice.encounter_id}"))
    if provisional:
        story.append(paragraph("Estimate based on currently recorded charges. Amounts may change before settlement."))
    story.append(Spacer(1, 14))
    if payment:
        story.extend(paragraph(line) for line in (
            f"Receipt reference: {payment.id}",
            f"Recorded on: {payment.received_at:%Y-%m-%d %H:%M}",
            f"Payment method: {payment.payment_method}",
            f"Settlement reference: {payment.reference_number or 'Not recorded'}",
            f"Amount received: {currency(payment.amount)}",
        ))
    else:
        rows = [[paragraph(value) for value in ("Service", "Quantity", "Unit price", "Amount")]]
        rows.extend([
            paragraph(item.description), paragraph(item.quantity),
            paragraph(currency(item.unit_price)), paragraph(currency(item.amount)),
        ] for item in invoice.items)
        table = Table(rows, colWidths=[245, 50, 85, 85], repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f4e7ee")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LINEBELOW", (0, 0), (-1, -1), .35, colors.HexColor("#cbd5e1")),
        ]))
        story.extend([table, Spacer(1, 14)])
        story.extend(paragraph(f"{label}: {currency(value)}") for label, value in (
            ("Gross charges", invoice.subtotal), ("Discount", invoice.discount_amount),
            ("Taxes", invoice.tax_amount), ("Net total", invoice.total_amount),
            ("Payments recorded", invoice.paid_amount),
            ("Amount due", 0 if invoice.status in {"CREDIT_NOTE", "CANCELLED", "REVERSED"} else round(invoice.total_amount - invoice.paid_amount, 2)),
        ))
        if not provisional and invoice.status in {"OPEN", "PROVISIONAL"}:
            story.extend([Spacer(1, 10), paragraph("Contact the hospital billing desk for authorized payment instructions. Quote the invoice number when reconciling payment.")])
        for entry in sorted(invoice.payments, key=lambda row: (row.received_at, row.id)):
            story.append(paragraph(f"{entry.received_at:%Y-%m-%d} | {entry.payment_method} | {entry.status} | "
                                   f"{currency(entry.amount)} | Reference {entry.reference_number or 'unrecorded'}"))
        story.extend([Spacer(1, 20), paragraph("Authorized signatory __________________       Hospital stamp __________________")])
    synthetic = invoice.patient.last_name.endswith("[SYNTHETIC DEMO]") or invoice.patient.patient_id.startswith("DEMO-")
    return render_morya(title, story, synthetic=synthetic)
