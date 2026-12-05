import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import api from '../lib/api'
import PdfDownloadButton from '../components/PdfDownloadButton'

export default function InsurancePage() {
  const client = useQueryClient(); const [patientId, setPatientId] = useState(''); const [providerId, setProviderId] = useState(''); const [policyNumber, setPolicyNumber] = useState('')
  const { data: patients = [] } = useQuery({ queryKey: ['insurance-patients'], queryFn: () => api.get('/patients?limit=200').then(r => r.data) })
  const { data: providers = [] } = useQuery({ queryKey: ['insurance-providers'], queryFn: () => api.get('/insurance/providers').then(r => r.data) })
  const { data: policies = [] } = useQuery({ queryKey: ['insurance-policies'], queryFn: () => api.get('/insurance/policies').then(r => r.data) })
  const { data: claims = [] } = useQuery({ queryKey: ['insurance-claims'], queryFn: () => api.get('/insurance/claims').then(r => r.data) })
  const createPolicy = useMutation({ mutationFn: (fields: FormData) => api.post('/insurance/policies', {
    patient_id: patientId, provider_id: providerId, policy_number: policyNumber,
    member_id: fields.get('member_id') || null, coverage_amount: Number(fields.get('coverage_amount')),
    valid_from: fields.get('valid_from'), valid_to: fields.get('valid_to'),
    coverage_rules: {
      covered_types: fields.getAll('covered_types'), excluded_types: fields.getAll('excluded_types'),
      deductible: Number(fields.get('deductible')), copay_percent: Number(fields.get('copay_percent')),
      daily_room_limit: fields.get('room_limit') ? Number(fields.get('room_limit')) : null,
      allowed_room_codes: fields.getAll('room_codes'), preauthorization_required: fields.get('preauthorization') === 'on',
    },
  }), onSuccess: () => client.invalidateQueries({ queryKey: ['insurance-policies'] }) })
  return <div className="space-y-5"><div><h1 className="text-xl font-bold">Insurance / TPA</h1><p className="text-sm text-gray-500">Persisted policy, claim and preauthorization workflow</p></div><section className="card p-5"><h2 className="text-sm font-semibold mb-3">Register insurance policy</h2><form className="grid grid-cols-1 md:grid-cols-3 gap-3" onSubmit={event => { event.preventDefault(); createPolicy.mutate(new FormData(event.currentTarget)) }}><select className="border rounded px-2 py-2 text-sm" value={patientId} onChange={e => setPatientId(e.target.value)}><option value="">Patient</option>{patients.map((p: any) => <option key={p.id} value={p.id}>{p.patient_id} — {p.full_name}</option>)}</select><select className="border rounded px-2 py-2 text-sm" value={providerId} onChange={e => setProviderId(e.target.value)}><option value="">Provider</option>{providers.map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}</select><input className="border rounded px-2 py-2 text-sm" placeholder="Policy number" value={policyNumber} onChange={e => setPolicyNumber(e.target.value)}/><label>Member ID<input name="member_id" className="input"/></label>
      <label>Sum insured<input name="coverage_amount" required min="0" step="0.01" type="number" className="input"/></label>
      <label>Valid from<input name="valid_from" required type="date" className="input"/></label>
      <label>Valid through<input name="valid_to" required type="date" className="input"/></label>
      <label>Per-invoice deductible<input name="deductible" type="number" min="0" step="0.01" defaultValue="0" className="input"/></label>
      <label>Co-payment (%)<input name="copay_percent" type="number" min="0" max="100" step="0.01" defaultValue="0" className="input"/></label>
      <label>Daily room sub-limit<input name="room_limit" type="number" min="0" step="0.01" className="input"/></label>
      <label>Eligible charge types<select multiple name="covered_types" className="input">
        {['ROOM','LAB','PHARMACY','RADIOLOGY','CONSULTATION','PROCEDURE'].map(value => <option key={value}>{value}</option>)}
      </select></label>
      <label>Excluded charge types<select multiple name="excluded_types" className="input">
        {['ROOM','LAB','PHARMACY','RADIOLOGY','CONSULTATION','PROCEDURE'].map(value => <option key={value}>{value}</option>)}
      </select></label>
      <label>Eligible room categories<select multiple name="room_codes" className="input">
        {['PRIVATE','DELUXE','PRIVATE_PREMIUM','SEMI_PRIVATE','TWO_SHARING','THREE_SHARING','GENERAL','ICU'].map(value =>
          <option key={value} value={'ROOM_' + value}>{value.replaceAll('_', ' ')}</option>)}
      </select></label>
      <label><input type="checkbox" name="preauthorization"/> Requires preauthorization</label>
      <button disabled={!patientId || !providerId || !policyNumber || createPolicy.isPending} className="btn-primary text-sm">Save policy</button></form>{createPolicy.isError && <p className="text-xs text-red-600 mt-2">Policy could not be saved; verify unique policy number and valid dates.</p>}</section><PreauthorizationDesk patientId={patientId} policies={policies.filter((row: any) => row.patient_id === patientId)} /><section className="card overflow-hidden"><div className="px-5 py-4 border-b"><h2 className="text-sm font-semibold">Policies</h2></div><table className="w-full text-sm"><thead className="bg-gray-50"><tr><th className="table-th">Patient</th><th className="table-th">Provider</th><th className="table-th">Policy</th><th className="table-th">Coverage</th><th className="table-th">Status</th></tr></thead><tbody>{policies.map((p: any) => <tr key={p.id}><td className="table-td">{p.patient_name}</td><td className="table-td">{p.provider}</td><td className="table-td font-mono">{p.policy_number}</td><td className="table-td">₹{p.available_balance ?? p.coverage_amount} / ₹{p.coverage_amount}</td><td className="table-td"><span className="badge badge-success">{p.status}</span></td></tr>)}</tbody></table></section><section className="card overflow-hidden"><div className="px-5 py-4 border-b"><h2 className="text-sm font-semibold">Claims</h2></div><table className="w-full text-sm"><thead className="bg-gray-50"><tr><th className="table-th">Claim</th><th className="table-th">Patient</th><th className="table-th">Submitted</th><th className="table-th">Approved</th><th className="table-th">Status</th></tr></thead><tbody>{claims.map((c: any) => <tr key={c.id}><td className="table-td font-mono">{c.claim_number} <PdfDownloadButton path={`/insurance/claims/${c.id}/document`} filename="insurance-statement.pdf" label="Statement PDF" /></td><td className="table-td">{c.patient_name}</td><td className="table-td">₹{c.submitted_amount}</td><td className="table-td">₹{c.approved_amount}</td><td className="table-td">{c.status}</td></tr>)}{claims.length === 0 && <tr><td colSpan={5} className="table-td text-center text-gray-500">No claims yet.</td></tr>}</tbody></table></section></div>
}

function PreauthorizationDesk({ patientId, policies }: {
  patientId: string; policies: {id: string; policy_number: string}[]
}) {
  const cache = useQueryClient()
  const [selected, setSelected] = useState('')
  const requests = useQuery({
    queryKey: ['insurance-preauthorizations', patientId],
    enabled: !!patientId,
    queryFn: () => api.get<{id: string; number: string; status: string; requested: number; approved: number}[]>(
      '/insurance/preauthorizations', { params: { patient_id: patientId } },
    ).then(r => r.data),
  })
  const admissions = useQuery({
    queryKey: ['insurance-admissions', patientId],
    enabled: !!patientId,
    queryFn: () => api.get<{id: string; active_admission: {id: string; admission_number: string} | null}>(
      '/patients/' + patientId,
    ).then(r => r.data.active_admission),
  })
  const change = useMutation({
    mutationFn: ({ path, body }: {path: string; body: object}) => api.post(path, body),
    onSuccess: () => {
      setSelected('')
      void cache.invalidateQueries({ queryKey: ['insurance-preauthorizations', patientId] })
      void cache.invalidateQueries({ queryKey: ['invoice-coverage'] })
    },
  })
  if (!patientId) return null
  const request = requests.data?.find(row => row.id === selected)
  return <section className="card space-y-3 p-5">
    <h2 className="font-semibold">Patient preauthorization</h2>
    {requests.isError && <p role="alert">Preauthorization history could not be loaded.</p>}
    {admissions.isError && <p role="alert">Active admission could not be loaded.</p>}
    {!!policies.length && <form className="grid gap-3 sm:grid-cols-3" onSubmit={event => {
      event.preventDefault()
      const fields = new FormData(event.currentTarget)
      change.mutate({ path: '/insurance/preauthorizations', body: {
        patient_id: patientId, policy_id: fields.get('policy'), admission_id: fields.get('admission') || null,
        requested_amount: Number(fields.get('amount')),
      } })
    }}>
      <label>Policy<select required name="policy" className="input"><option value="">Select policy</option>
        {policies.map(row => <option key={row.id} value={row.id}>{row.policy_number}</option>)}</select></label>
      <label>Admission<select name="admission" className="input"><option value="">No linked admission</option>
        {admissions.data && <option value={admissions.data.id}>{admissions.data.admission_number}</option>}</select></label>
      <label>Requested amount<input name="amount" className="input" type="number" min="0.01" step="0.01" required /></label>
      <button className="btn-secondary" disabled={change.isPending}>Create request</button>
    </form>}
    {requests.data?.map(row => <div className="flex flex-wrap items-center justify-between gap-2 border-t py-2" key={row.id}>
      <p>{row.number} · {row.status} · Requested ₹{row.requested} · Approved ₹{row.approved}</p>
      {['DRAFT', 'SUBMITTED'].includes(row.status) && <button className="btn-secondary" onClick={() => setSelected(row.id)}>Record external status</button>}
    </div>)}
    {request && <form className="grid gap-3 sm:grid-cols-3" onSubmit={event => {
      event.preventDefault()
      const fields = new FormData(event.currentTarget)
      change.mutate({ path: '/insurance/preauthorizations/' + request.id + '/decision', body: {
        status: fields.get('status'), reference: fields.get('reference'), approved_amount: Number(fields.get('approved')),
      } })
    }}>
      <label>External status<select name="status" className="input">
        {(request.status === 'DRAFT' ? ['SUBMITTED'] : ['APPROVED', 'REJECTED']).map(status => <option key={status}>{status}</option>)}</select></label>
      <label>External reference<input name="reference" className="input" required minLength={3}/></label>
      <label>Approved amount<input name="approved" className="input" type="number" min="0" step="0.01" defaultValue="0"/></label>
      <button className="btn-primary" disabled={change.isPending}>Save recorded status</button>
    </form>}
    {change.isError && <p role="alert">{(change.error as any)?.response?.data?.detail || 'The request could not be saved.'}</p>}
  </section>
}
