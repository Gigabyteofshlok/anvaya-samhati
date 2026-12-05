import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, FileText, Search } from 'lucide-react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import api from '../lib/api'
import { useAuthStore } from '../store/authStore'
import PdfDownloadButton from '../components/PdfDownloadButton'
import BillingTariffMaster from '../components/BillingTariffMaster'

const money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' })
const amount = (value: number | undefined) => value === undefined ? '—' : money.format(value)
const date = (value?: string) => value ? new Date(value).toLocaleString('en-IN') : '—'
const message = (error: unknown) => {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : 'The billing request could not be completed.'
}

type Invoice = {
  id: string; invoice_number: string; status: string; subtotal: number; discount_amount: number; tax_amount: number;
  total_amount: number; paid_amount: number; outstanding_balance: number; created_at: string;
  admission_id?: string; encounter_id?: string; patient_name: string;
  display_status?: string;
  finalized_at?: string;
  items: { id: string; charge_type: string; description: string; quantity: number; unit_price: number; amount: number; source_entity_type?: string; source_entity_id?: string }[];
  payments: { id: string; amount: number; method: string; received_at: string; reference_number?: string }[];
}
type PatientRow = { id: string; patient_id: string; full_name: string; current_status: string; registered_branch_name: string;
  current_ward_name?: string; current_bed_number?: string; last_invoice_at?: string; outstanding_balance: number; insurance_status: string }
type Finding = { severity: string; finding: string; source: string; reason: string; action: string }

export default function BillingPage() {
  const { patientId } = useParams()
  return patientId ? <PatientBilling key={patientId} patientId={patientId} /> : <BillingDirectory />
}

function BillingDirectory() {
  const role = useAuthStore(state => state.user?.role)
  const [params, setParams] = useSearchParams()
  const search = params.get('q') ?? ''
  const branch = params.get('branch') ?? ''
  const status = params.get('status') ?? ''
  const offset = Math.max(0, Number(params.get('offset')) || 0)
  const changeFilter = (key: string, value: string) => setParams(previous => {
    const next = new URLSearchParams(previous)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'offset') next.delete('offset')
    return next
  }, { replace: key !== 'offset' })
  const start = params.get('start') ?? ''
  const end = params.get('end') ?? ''
  const dashboard = useQuery({ queryKey: ['billing-dashboard', start, end], queryFn: () =>
    api.get('/billing/dashboard', { params: { start_date: start || undefined, end_date: end || undefined } }).then(r => r.data),
  })
  const patients = useQuery<PatientRow[]>({
    queryKey: ['billing-patients', search, branch, status, offset],
    queryFn: () => api.get('/billing/patient-directory', { params: {
      q: search.trim() || undefined, branch_id: branch || undefined, status_filter: status || undefined, limit: 26, offset,
    } }).then(r => r.data),
  })
  const branches = useQuery<{id: string; name: string}[]>({ queryKey: ['branches'],
    queryFn: () => api.get('/organization/branches').then(r => r.data) })
  const stats = [
    ['Invoices', dashboard.data?.invoices], ['Open invoices', dashboard.data?.open_invoices],
    ['Billed', amount(dashboard.data?.billed)], ['Payments on these invoices', amount(dashboard.data?.revenue)],
    ['Amount due', amount(dashboard.data?.outstanding)], ['Partially paid', dashboard.data?.partially_paid],
    ['Today’s collections', amount(dashboard.data?.todays_collections)],
  ]
  return <div className="space-y-5">
    <header><h1 className="text-2xl font-semibold">Billing & Invoicing</h1><p className="text-sm text-gray-600">Open a patient account to review charges, reconcile payments and inspect invoice history.</p></header>
    <div className="flex flex-wrap gap-3"><label>From <input type="date" className="input" value={start} onChange={event => changeFilter('start', event.target.value)} /></label>
      <label>To <input type="date" className="input" value={end} onChange={event => changeFilter('end', event.target.value)} /></label></div>
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{stats.map(([label, value]) =>
      <section className="card p-4" key={label}><p className="text-sm text-gray-600">{label}</p><p className="text-xl font-semibold tabular-nums">{value ?? '—'}</p></section>)}</div>
    {dashboard.isError && <p role="alert">{message(dashboard.error)}</p>}
    {['SUPER_ADMIN', 'HOSPITAL_ADMIN'].includes(role ?? '') && <BillingTariffMaster />}
    {dashboard.data && <div className="grid gap-3 md:grid-cols-2">
      {[['Daily collections', 'daily_collections', 'date'], ['Collections by method', 'collections_by_method', 'method']].map(([heading, key, axis]) =>
        <section key={key} className="card p-4"><h2 className="font-semibold">{heading}</h2>
          {dashboard.data[key]?.length ? <ResponsiveContainer width="100%" height={180}><BarChart data={dashboard.data[key]}>
            <XAxis dataKey={axis} /><YAxis /><Tooltip formatter={value => amount(Number(value))} /><Bar dataKey="amount" fill="#2563eb" />
          </BarChart></ResponsiveContainer> : <p className="py-3 text-sm text-gray-500">No completed payments in this date range.</p>}
        </section>)}
    </div>}
    <section className="card overflow-hidden">
      <div className="flex flex-wrap items-end justify-between gap-3 p-4">
        <h2 className="font-semibold">Patient billing directory</h2>
        <label className="text-sm"><span className="flex items-center gap-1"><Search size={14} /> Search patients</span>
          <input className="input" value={search} onChange={e => changeFilter('q', e.target.value)} placeholder="Name, ID or mobile" />
        </label>
        <label className="text-sm">Branch<select className="input" value={branch} onChange={event => changeFilter('branch', event.target.value)}>
          <option value="">All branches</option>{branches.data?.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
        </select></label>
        <label className="text-sm">Admission status<select className="input" value={status} onChange={event => changeFilter('status', event.target.value)}>
          <option value="">All statuses</option>{['ADMITTED', 'DISCHARGED', 'OUTPATIENT'].map(value => <option key={value}>{value}</option>)}
        </select></label>
      </div>
      {branches.isError && <p className="px-4 text-red-700" role="alert">Branch filter could not be loaded.</p>}
      {patients.isPending ? <p className="p-4">Loading patients…</p> : patients.isError ? <p className="p-4" role="alert">{message(patients.error)}</p> :
        patients.data.length === 0 ? <p className="p-4">No matching patients.</p> :
        <div className="overflow-x-auto"><table className="w-full text-sm">
          <thead><tr>{['Patient', 'Admission', 'Ward and bed', 'Outstanding', 'Insurance', 'Last invoice', ''].map(label => <th key={label} className="table-th">{label}</th>)}</tr></thead>
          <tbody>{patients.data.slice(0, 25).map(patient => <tr key={patient.id}>
            <td className="table-td"><p className="font-medium">{patient.full_name}</p><p className="text-xs text-gray-500">{patient.patient_id}</p></td>
            <td className="table-td">{patient.current_status}<p className="text-xs text-gray-500">{patient.registered_branch_name}</p></td>
            <td className="table-td">{[patient.current_ward_name, patient.current_bed_number].filter(Boolean).join(' · ') || '—'}</td>
            <td className="table-td">{amount(patient.outstanding_balance)}</td>
            <td className="table-td">{patient.insurance_status === 'ACTIVE_POLICY' ? 'Active policy' : 'No active policy'}</td>
            <td className="table-td">{date(patient.last_invoice_at)}</td>
            <td className="table-td"><Link className="font-medium text-blue-700" to={`/billing/${patient.id}`}>Open billing</Link></td>
          </tr>)}</tbody>
        </table></div>}
      <div className="flex justify-end gap-2 p-4">
        <button className="btn-secondary" disabled={offset === 0} onClick={() => changeFilter('offset', String(Math.max(0, offset - 25)))}>Previous</button>
        <button className="btn-secondary" disabled={(patients.data?.length ?? 0) <= 25} onClick={() => changeFilter('offset', String(offset + 25))}>Next</button>
      </div>
    </section>
  </div>
}

function PatientBilling({ patientId }: { patientId: string }) {
  const manager = useAuthStore(state => state.user?.permissions?.includes('billing.manage'))
  const cache = useQueryClient()
  const [params, setParams] = useSearchParams()
  const selectedId = params.get('invoice') ?? ''
  const [method, setMethod] = useState('CASH')
  const [feedback, setFeedback] = useState('')
  const [lifecycle, setLifecycle] = useState('')
  const [showServices, setShowServices] = useState(false)
  const [serviceNote, setServiceNote] = useState('')
  const patient = useQuery({ queryKey: ['billing-patient', patientId], queryFn: () => api.get(`/patients/${patientId}`).then(r => r.data) })
  const invoices = useQuery<Invoice[]>({ queryKey: ['billing-invoices', patientId], queryFn: () => api.get('/billing/invoices', { params: { patient_id: patientId } }).then(r => r.data) })
  const reconciliation = useMutation({ mutationFn: () => api.get<{ findings: Finding[] }>(`/billing/patients/${patientId}/reconciliation`).then(r => r.data) })
  const notes = useQuery({
    queryKey: ['billable-notes', patientId], enabled: !!manager && showServices,
    queryFn: () => api.get<{id: string; type: string; date: string; codes: string[]}[]>(`/billing/patients/${patientId}/billable-notes`).then(r => r.data),
  })
  const service = useMutation({
    mutationFn: (fields: FormData) => api.post(`/billing/patients/${patientId}/confirmed-service`, {
      note_id: serviceNote, service_code: fields.get('service'), verified: fields.get('verified') === 'on',
    }),
    onSuccess: () => {
      setFeedback('Documented service linked to the billing record.')
      void cache.invalidateQueries({ queryKey: ['billing-invoices'] })
      void cache.invalidateQueries({ queryKey: ['billing-patients'] })
    },
  })
  const invoice = invoices.data?.find(row => row.id === selectedId) ?? invoices.data?.[0]
  const editable = invoice?.status === 'OPEN' || invoice?.status === 'PROVISIONAL'
  const invoiceId = invoice?.id
  const coverage = useQuery({
    queryKey: ['invoice-coverage', invoiceId], enabled: !!invoiceId,
    queryFn: () => api.get('/insurance/invoices/' + invoiceId + '/coverage').then(r => r.data),
  })
  const admission = patient.data?.active_admission
  const dailyRate = useQuery({
    queryKey: ['current-bed-tariff', admission?.id], enabled: !!admission?.id,
    queryFn: () => api.get('/billing/admissions/' + admission.id + '/current-tariff').then(r => r.data),
  })
  const dailyCharges = useMutation({
    mutationFn: () => api.post('/billing/admissions/' + admission.id + '/daily-charges').then(r => r.data),
    onSuccess: () => Promise.all(['billing-invoices', 'billing-patients', 'billing-dashboard', 'dashboard-summary'].map(
      key => cache.invalidateQueries({ queryKey: [key] }),
    )),
  })
  const download = useMutation({
    mutationFn: async (paymentId?: string) => {
      if (!invoice) throw new Error('No invoice selected')
      const response = await api.get(`/billing/invoices/${invoice.id}/document`, {
        params: { payment_id: paymentId }, responseType: 'blob',
      })
      const url = URL.createObjectURL(response.data)
      const link = document.createElement('a')
      link.href = url
      link.download = paymentId ? `receipt-${paymentId}.pdf` : `${invoice.invoice_number}.pdf`
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    },
  })
  const change = useMutation({
    mutationFn: async ({ action, data }: { action: 'payments' | 'discount' | 'finalize' | `state/${string}`; data: object }) => {
      if (!invoice) throw new Error('No invoice selected')
      return api[action === 'discount' ? 'patch' : 'post'](`/billing/invoices/${invoice.id}/${action}`, data)
    },
    onSuccess: async () => {
      setFeedback('Saved to the patient billing record.')
      setLifecycle('')
      reconciliation.reset()
      await Promise.all(['billing-invoices', 'billing-patients', 'invoice-coverage', 'billing-dashboard', 'dashboard-summary'].map(key => cache.invalidateQueries({ queryKey: [key] })))
    },
    onError: () => setFeedback(''),
  })
  const submit = (event: FormEvent<HTMLFormElement>, action: 'payments' | 'discount') => {
    event.preventDefault()
    setFeedback('')
    const form = new FormData(event.currentTarget)
    const data = action === 'discount' ? { mode: form.get('mode'), value: Number(form.get('value')), reason: form.get('reason') }
      : { amount: Number(form.get('amount')), payment_method: method, reference_number: form.get('reference_number'), verified_externally: form.get('verified') === 'on' }
    change.mutate({ action, data })
  }
  return <div className="space-y-4">
    <Link className="inline-flex items-center gap-1 text-sm text-blue-700" to="/billing"><ArrowLeft size={16} /> Billing directory</Link>
    <header className="card p-4">
      <h1 className="text-xl font-semibold">{patient.data?.full_name ?? 'Patient billing'}</h1>
      {patient.isError && <p role="alert">{message(patient.error)}</p>}
      {patient.data && <p className="text-sm">{patient.data.patient_id} · {patient.data.age} years · {patient.data.gender} · {patient.data.blood_group || 'Blood group undocumented'}</p>}
      <p className="text-sm text-gray-600">{admission ? [admission.admission_number, admission.ward_name, admission.bed_number, admission.doctor_name, date(admission.admitted_at)].filter(Boolean).join(' · ') : 'No active admission shown'}</p>
      {admission && <p className="text-sm text-gray-600">{dailyRate.isError ? 'Current bed tariff could not be loaded.'
        : !dailyRate.data ? 'Checking the daily bed tariff…' : !dailyRate.data.verified_allocation ? 'Verified bed allocation history unavailable.'
        : dailyRate.data.price == null ? 'No approved daily tariff for this bed category.'
        : amount(dailyRate.data.price) + ' per billing day · ' + dailyRate.data.tariff_code}</p>}
      {manager && admission && <button className="btn-secondary mt-3" disabled={dailyCharges.isPending}
        onClick={() => dailyCharges.mutate()}>Post eligible daily bed charges</button>}
      {dailyCharges.isError && <p role="alert">{message(dailyCharges.error)}</p>}
      {dailyCharges.data && <div role="status" className="mt-2 text-sm">
        <p>{dailyCharges.data.posted} daily charges posted.</p>
        {dailyCharges.data.missing.map((reason: string) => <p key={reason}>{reason}</p>)}
      </div>}
    </header>
    {manager && <section className="card space-y-3 p-4">
      <div className="flex flex-wrap justify-between gap-2"><h2 className="font-semibold">Charge reconciliation</h2><button className="btn-secondary" disabled={reconciliation.isPending} onClick={() => reconciliation.mutate()}>{reconciliation.isPending ? 'Checking…' : 'Check source records'}</button></div>
      {reconciliation.isError && <p role="alert">{message(reconciliation.error)}</p>}
      {reconciliation.data && (reconciliation.data.findings.length ? reconciliation.data.findings.map((finding, index) =>
        <article className="border-t py-2 text-sm" key={index}><p className="font-medium">{finding.severity} · {finding.finding}</p><p>{finding.reason} Source {finding.source}</p><p>{finding.action}</p></article>
      ) : <p className="text-sm">No findings in the supported lab, pharmacy and imaging checks.</p>)}
    </section>}
    {manager && <section className="card space-y-3 p-4">
      <button type="button" className="btn-secondary" aria-expanded={showServices} onClick={() => setShowServices(!showServices)}>
        Documented staff services
      </button>
      {showServices && <>
        {notes.isLoading && <p role="status">Loading linked service notes…</p>}
        {notes.isError && <p role="alert">{message(notes.error)}</p>}
        {notes.isSuccess && !notes.data.length && <p className="text-sm">No eligible service notes for this patient.</p>}
        {!!notes.data?.length && <form className="grid gap-2 sm:grid-cols-2" onSubmit={event => {
          event.preventDefault()
          service.mutate(new FormData(event.currentTarget))
        }}>
          <label>Documented note<select required className="input" value={serviceNote}
            onChange={event => { setServiceNote(event.target.value); service.reset() }}>
            <option value="">Select note</option>{notes.data.map(note => <option value={note.id} key={note.id}>{note.type.replaceAll('_', ' ')} · {date(note.date)}</option>)}
          </select></label>
          <label>Approved service<select required className="input" name="service" key={serviceNote}>
            <option value="">Select service</option>{notes.data.find(note => note.id === serviceNote)?.codes.map(code => <option key={code}>{code}</option>)}
          </select></label>
          <label className="text-sm"><input type="checkbox" required name="verified"/> I verified this service was rendered and the tariff applies.</label>
          <button className="btn-primary" disabled={!serviceNote || service.isPending}>Post documented service</button>
        </form>}
        {service.isError && <p role="alert">{message(service.error)}</p>}
      </>}
    </section>}
    {feedback && <p role="status">{feedback}</p>}
    {change.isError && <p role="alert">{message(change.error)}</p>}
    {download.isError && <p role="alert">The document could not be downloaded.</p>}
    {invoices.isPending ? <p>Loading invoice history…</p> : invoices.isError ? <p role="alert">{message(invoices.error)}</p> : !invoice ? <p>No invoices recorded for this patient.</p> :
      <>
        <section className="card space-y-4 p-4">
          <label className="block text-sm font-medium">Invoice history<select className="input" value={invoice.id} onChange={e => {
            setParams({ invoice: e.target.value }); change.reset(); setFeedback(''); setLifecycle('')
          }}>
            {invoices.data.map(row => <option value={row.id} key={row.id}>{row.invoice_number} · {row.display_status || row.status} · {amount(row.outstanding_balance)} due</option>)}
          </select></label>
          <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="flex items-center gap-2 font-semibold"><FileText size={18} /> Itemized invoice</h2><p className="text-sm">{date(invoice.created_at)} · {invoice.display_status || invoice.status}</p><button className="btn-secondary" disabled={download.isPending} onClick={() => download.mutate(undefined)}>Download invoice PDF</button></div>
          <p className="text-sm text-gray-600">Admission {invoice.admission_id || '—'} · Encounter {invoice.encounter_id || '—'} · {invoice.finalized_at ? `Finalized ${date(invoice.finalized_at)}` : 'No finalization recorded'}</p>
          {manager && editable && !invoice.finalized_at && invoice.items.length > 0 && <button type="button" className="btn-secondary" disabled={change.isPending}
            onClick={() => { if (window.confirm('Finalize this invoice and lock its existing charges and discount?')) change.mutate({ action: 'finalize', data: {} }) }}>Finalize invoice</button>}
          {editable && <PdfDownloadButton path={`/billing/invoices/${invoice.id}/document?provisional=true`} filename={`estimate-${invoice.invoice_number}.pdf`} label="Download provisional estimate" />}
          {manager && editable && invoice.paid_amount === 0 && <form className="grid gap-2 sm:grid-cols-3" onSubmit={event => {
            event.preventDefault()
            change.mutate({ action: `state/${lifecycle}`, data: { reason: new FormData(event.currentTarget).get('reason') } })
          }}>
            <label>Invoice action<select className="input" value={lifecycle} required onChange={event => setLifecycle(event.target.value)}>
              <option value="">Choose action</option>
              {!invoice.finalized_at && <><option value="provisional">Mark provisional</option><option value="cancel">Cancel draft</option></>}
              {invoice.finalized_at && <option value="reverse">Reverse with credit note</option>}
            </select></label>
            <label>Reason<input className="input" name="reason" required minLength={5} maxLength={140}/></label>
            <button className="btn-secondary self-end" disabled={!lifecycle || change.isPending}>Record invoice action</button>
          </form>}
          <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr>{['Service and source', 'Quantity', 'Unit price', 'Total'].map(label => <th className="table-th" key={label}>{label}</th>)}</tr></thead>
            <tbody>{invoice.items.map(item => <tr key={item.id}><td className="table-td"><p>{item.description}</p><p className="text-xs text-gray-500">{item.source_entity_type} {item.source_entity_id}</p></td><td className="table-td">{item.quantity}</td><td className="table-td">{amount(item.unit_price)}</td><td className="table-td">{amount(item.amount)}</td></tr>)}</tbody>
          </table></div>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">{[
            ['Gross', invoice.subtotal], ['Discount', invoice.discount_amount], ['Tax', invoice.tax_amount],
            ['Net invoice', invoice.total_amount], ['Paid', invoice.paid_amount], ['Amount due', invoice.outstanding_balance],
          ].map(([label, value]) => <div key={label} className="rounded bg-slate-50 p-3"><dt className="text-xs text-gray-600">{label}</dt><dd className="font-semibold">{amount(Number(value))}</dd></div>)}</dl>
        </section>
        <section className="card space-y-3 p-4">
          <h2 className="font-semibold">Insurance / TPA</h2>
          {coverage.isError && <p role="alert">{message(coverage.error)}</p>}
          {coverage.isPending && <p role="status">Checking coverage…</p>}
          {coverage.data && <>
            <p className="text-sm">Recorded insurer approval {amount(Number(coverage.data.approved_insurer_amount))} · Outstanding invoice {amount(Number(coverage.data.outstanding))}</p>
            <p className="text-sm">Patient responsibility {amount(Number(coverage.data.patient_responsibility))} · Patient balance {amount(Number(coverage.data.patient_remaining))}</p>
            {coverage.data.claims.map((claim: {number: string; status: string}) =>
              <p className="text-sm" key={claim.number}>{claim.number} · {claim.status.replaceAll('_', ' ')}</p>)}
            {!coverage.data.estimates.length && <p className="text-sm text-gray-600">No policy recorded for this patient.</p>}
            {coverage.data.estimates.map((row: any) => <article key={row.policy_number} className="border-t pt-2 text-sm">
              <p className="font-medium">{row.provider} · {row.policy_number}</p>
              <p>{row.status.replaceAll('_', ' ')}</p>
              {row.eligible != null && <p>Eligible {amount(Number(row.eligible))} · Non-covered {amount(Number(row.non_covered))} · Deductible {amount(Number(row.deductible))} · Co-payment {amount(Number(row.copayment))} · Potential insurer {amount(Number(row.potential_insurer))} · Estimated patient share {amount(Number(row.estimated_patient_share))}</p>}
            </article>)}
          </>}
        </section>
        <section className="card space-y-3 p-4"><h2 className="font-semibold">Payments and settlement</h2>
          <p className="text-sm text-gray-600">Record cash or an externally verified settlement.</p>
          {!invoice.payments.length && <p className="text-sm">No payments recorded.</p>}
          {invoice.payments.map(row => <p className="text-sm" key={row.id}>{date(row.received_at)} · {row.method} · {amount(row.amount)} · {row.reference_number || 'No reference recorded'} <button className="ml-2 text-blue-700 underline" disabled={download.isPending} onClick={() => download.mutate(row.id)}>Receipt PDF</button></p>)}
          {manager && editable && invoice.outstanding_balance > 0 && <form key={invoice.id} className="grid items-end gap-3 sm:grid-cols-3" onSubmit={e => submit(e, 'payments')}>
            <label>Amount<input className="input" name="amount" type="number" min="0.01" max={invoice.outstanding_balance} step="0.01" required /></label>
            <label>Method<select className="input" value={method} onChange={e => setMethod(e.target.value)}>{['CASH', 'UPI', 'CARD', 'BANK_TRANSFER', 'INSURANCE'].map(option => <option key={option}>{option}</option>)}</select></label>
            <label>Settlement reference<input className="input" name="reference_number" required={method !== 'CASH'} /></label>
            {method !== 'CASH' && <label className="sm:col-span-3"><input type="checkbox" name="verified" required /> I verified this settlement against the external provider’s records.</label>}
            <button className="btn-primary" disabled={change.isPending}>Record reconciled payment</button>
          </form>}
        </section>
        {manager && editable && !invoice.finalized_at && invoice.paid_amount === 0 && <section className="card space-y-3 p-4"><h2 className="font-semibold">Invoice discount</h2>
          <form className="grid items-end gap-3 sm:grid-cols-3" onSubmit={e => submit(e, 'discount')}>
            <label>Discount type<select className="input" name="mode"><option value="FIXED">Fixed amount</option><option value="PERCENT">Percentage</option></select></label>
            <label>Value<input className="input" name="value" type="number" min="0" step="0.01" required /></label>
            <label>Reason<input className="input" name="reason" minLength={5} maxLength={500} required /></label>
            <button className="btn-primary" disabled={change.isPending}>Save discount</button>
          </form>
        </section>}
      </>}
  </div>
}
