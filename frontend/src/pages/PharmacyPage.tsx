import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import api from '../lib/api'
import { useAuthStore } from '../store/authStore'

type Medicine = { id: string; code: string; generic_name: string; strength: string; dosage_form: string; category: string;
  stock_quantity: number; unit?: string; manufacturer?: string; storage?: string; restriction?: string; reorder_threshold: number }
type Batch = { id: string; medicine_id: string; medicine_name: string; branch_id: string; batch_number: string; expiry_date: string;
  quantity_on_hand: number; unit_price: number; purchase_price?: number; is_expired: boolean; near_expiry: boolean }
type Item = { id: string; medicine_id: string; medicine_name: string; quantity: number; dispensed_quantity: number; dosage: string; frequency: string }
type Prescription = { id: string; branch_id: string; patient_name: string; patient_code: string; prescription_number: string; status: string; items: Item[] }
type Movement = { id: string; type: string; quantity: number; medicine: string; patient: string; batch: string; reversal_of_id?: string }
const get = <T,>(path: string) => api.get<T>(path).then(response => response.data)
const message = (error: unknown) => {
  const detail = (error as {response?: {data?: {detail?: unknown}}})?.response?.data?.detail
  return typeof detail === 'string' ? detail : 'The pharmacy request failed.'
}

export default function PharmacyPage() {
  const cache = useQueryClient()
  const user = useAuthStore(state => state.user)
  const manage = user?.permissions?.includes('pharmacy.manage')
  const canPrescribe = manage && ['DOCTOR', 'SUPER_ADMIN', 'HOSPITAL_ADMIN'].includes(user?.role ?? '')
  const [params, change] = useSearchParams()
  const term = params.get('q') ?? ''
  const branch = params.get('branch') ?? ''
  const tab = params.get('tab') ?? 'queue'
  const [target, setTarget] = useState<{item: Item; branch: string; request: string} | null>(null)
  const [receiving, setReceiving] = useState(false)
  const [prescribing, setPrescribing] = useState(false)
  const [adjusting, setAdjusting] = useState<Batch | null>(null)
  const [returning, setReturning] = useState<(Movement & {request: string}) | null>(null)
  const [feedback, setFeedback] = useState('')
  const catalog = useQuery({ queryKey: ['pharmacy-catalog', branch], queryFn: () =>
    api.get<Medicine[]>('/pharmacy/medicines', { params: { branch_id: branch || undefined } }).then(r => r.data) })
  const inventory = useQuery({ queryKey: ['pharmacy-inventory'], queryFn: () => get<Batch[]>('/pharmacy/inventory') })
  const prescriptions = useQuery({ queryKey: ['pharmacy-prescriptions'], queryFn: () => get<Prescription[]>('/pharmacy/prescriptions') })
  const history = useQuery({ queryKey: ['pharmacy-history'], queryFn: () => get<Movement[]>('/pharmacy/dispensing-history'),
    enabled: !!manage && tab === 'history' })
  const branches = useQuery({ queryKey: ['branches'], queryFn: () => get<{id: string; name: string}[]>('/organization/branches') })
  const dashboard = useQuery({ queryKey: ['pharmacy-dashboard'], queryFn: () => get<Record<string, number>>('/pharmacy/dashboard') })
  const patients = useQuery({ queryKey: ['prescribing-patients'], queryFn: () => get<{id: string; full_name: string; patient_id: string}[]>('/patients?limit=200'),
    enabled: prescribing })
  const post = useMutation({
    mutationFn: ({ path, body }: { path: string; body: object }) => api.post(path, body),
    onSuccess: () => {
      setTarget(null); setReceiving(false); setPrescribing(false); setAdjusting(null); setReturning(null)
      setFeedback('Saved to the pharmacy record.')
      for (const key of ['pharmacy-catalog', 'pharmacy-inventory', 'pharmacy-prescriptions', 'pharmacy-history', 'pharmacy-dashboard',
        'billing-invoices', 'billing-patients', 'billing-dashboard', 'dashboard-summary', 'patient-timeline']) {
        void cache.invalidateQueries({ queryKey: [key] })
      }
    },
  })
  const setFilter = (key: string, value: string) => change(previous => {
    const next = new URLSearchParams(previous)
    if (value) next.set(key, value)
    else next.delete(key)
    return next
  }, { replace: key !== 'tab' })
  const matches = (...parts: (string | undefined)[]) => parts.some(part => part?.toLowerCase().includes(term.trim().toLowerCase()))
  const form = (event: React.FormEvent<HTMLFormElement>, action: (fields: FormData) => void) => {
    event.preventDefault(); setFeedback(''); action(new FormData(event.currentTarget))
  }
  const filteredBatches = inventory.data?.filter(batch => (!branch || batch.branch_id === branch) && matches(batch.medicine_name, batch.batch_number)) ?? []
  const options = inventory.data?.filter(batch => target && batch.branch_id === target.branch && batch.medicine_id === target.item.medicine_id
    && !batch.is_expired && batch.quantity_on_hand > 0) ?? []
  const medicineOptions = catalog.data?.map(med => <option key={med.id} value={med.id}>{med.generic_name} · {med.strength}</option>)
  const branchOptions = branches.data?.map(row => <option key={row.id} value={row.id}>{row.name}</option>)
  const sourceError = [catalog, inventory, prescriptions, history, branches, dashboard].find(query => query.isError)?.error
  return <div className="space-y-4">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-xl font-bold">Pharmacy</h1>
      <div className="flex gap-2">{canPrescribe && <button className="btn-primary" onClick={() => setPrescribing(true)}>Sign prescription</button>}
        {manage && <button className="btn-secondary" onClick={() => setReceiving(true)}>Receive stock</button>}</div>
    </header>
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      {[['Pending prescriptions', 'pending_prescriptions'], ['Low stock batches', 'low_stock'], ['Near expiry', 'near_expiry'], ['Expired', 'expired']].map(([label, key]) =>
        <div className="stat-card" key={key}><p className="text-sm text-gray-600">{label}</p><strong>{dashboard.data?.[key] ?? '—'}</strong></div>)}
    </div>
    {(sourceError || post.isError) && <p role="alert" className="rounded bg-red-50 p-3 text-red-800">{message(post.error || sourceError)}</p>}
    {feedback && <p role="status" className="rounded bg-green-50 p-3 text-green-800">{feedback}</p>}
    <div className="card flex flex-wrap gap-3 p-4">
      <input className="input max-w-xs" placeholder="Medicine, batch or patient" aria-label="Search pharmacy" value={term} onChange={e => setFilter('q', e.target.value)} />
      <select aria-label="Pharmacy branch" className="input max-w-sm" value={branch} onChange={e => setFilter('branch', e.target.value)}>
        <option value="">All branches</option>{branchOptions}
      </select>
      <div className="flex flex-wrap gap-2">{[['queue','Prescription queue'], ['catalog','Catalogue'], ['inventory','Inventory'], ...(manage ? [['history','Dispensing history']] : [])].map(([value, label]) =>
        <button key={value} className={tab === value ? 'btn-primary' : 'btn-secondary'} aria-pressed={tab === value} onClick={() => setFilter('tab', value)}>{label}</button>)}</div>
    </div>
    {tab === 'queue' && <section className="card divide-y px-4" aria-label="Prescription queue">
      {prescriptions.isLoading && <p className="py-4">Loading prescriptions…</p>}
      {prescriptions.data?.filter(rx => !branch || rx.branch_id === branch).flatMap(rx => rx.items.filter(item =>
        matches(rx.patient_name, rx.patient_code, item.medicine_name, rx.prescription_number)).map(item => <div key={item.id} className="flex items-center justify-between gap-3 py-3">
          <div><p className="font-semibold">{item.medicine_name}</p><p className="text-sm">{rx.patient_name} · {rx.patient_code} · {rx.prescription_number}</p>
            <p className="text-xs">{item.dosage} {item.frequency} · {item.dispensed_quantity}/{item.quantity} dispensed</p></div>
          {manage && item.dispensed_quantity < item.quantity && ['PRESCRIBED', 'PARTIALLY_DISPENSED'].includes(rx.status) &&
            <button className="btn-primary" onClick={() => setTarget({ item, branch: rx.branch_id, request: crypto.randomUUID() })}>Dispense</button>}
        </div>))}
      {prescriptions.isSuccess && !prescriptions.data.some(rx => (!branch || rx.branch_id === branch) && rx.items.some(item => matches(rx.patient_name, rx.patient_code, item.medicine_name, rx.prescription_number))) && <p className="py-4">No matching prescriptions.</p>}
    </section>}
    {tab === 'catalog' && <section className="card overflow-x-auto">
      <table className="w-full text-sm"><thead><tr>{['Medicine', 'Strength and form', 'Category', 'Usable stock'].map(label => <th key={label} className="table-th">{label}</th>)}</tr></thead>
      <tbody>{catalog.data?.filter(row => matches(row.generic_name, row.code, row.category)).map(row => <tr key={row.id}>
        <td className="table-td">{row.generic_name}<p className="text-xs text-gray-500">{row.code}{row.manufacturer ? ' · ' + row.manufacturer : ''}</p></td>
        <td className="table-td">{[row.strength, row.dosage_form].filter(Boolean).join(' · ')}</td><td className="table-td">{row.category || 'Unrecorded'}</td>
        <td className="table-td">{row.stock_quantity} {row.unit ?? 'units'}{row.stock_quantity <= row.reorder_threshold && <span className="badge badge-warning ml-2">Low stock</span>}
          {[row.restriction, row.storage].filter(Boolean).length > 0 && <p className="text-xs text-gray-500">{[row.restriction, row.storage].filter(Boolean).join(' · ')}</p>}</td></tr>)}</tbody></table>
      {catalog.isLoading && <p className="p-4">Loading catalogue…</p>}
    </section>}
    {tab === 'inventory' && <section className="card overflow-x-auto">
      <table className="w-full text-sm"><thead><tr>{['Medicine', 'Batch and branch', 'Expiry', 'Stock', 'Unit price', ''].map(label => <th key={label} className="table-th">{label}</th>)}</tr></thead>
      <tbody>{filteredBatches.map(row => <tr key={row.id}><td className="table-td">{row.medicine_name}</td><td className="table-td">{row.batch_number}<p className="text-xs">{branches.data?.find(entry => entry.id === row.branch_id)?.name}</p></td>
        <td className="table-td">{row.expiry_date}{row.is_expired ? ' · Expired' : row.near_expiry ? ' · Near expiry' : ''}</td><td className="table-td">{row.quantity_on_hand}</td>
        <td className="table-td">₹{row.unit_price}</td><td className="table-td">{manage && <button className="btn-secondary" onClick={() => setAdjusting(row)}>Adjust stock</button>}</td>
      </tr>)}</tbody></table>{inventory.isLoading && <p className="p-4">Loading stock…</p>}
    </section>}
    {tab === 'history' && manage && <section className="card divide-y px-4">
      {history.isLoading && <p className="py-4">Loading history…</p>}
      {history.isSuccess && !history.data.length && <p className="py-4">No dispensing movements recorded.</p>}
      {history.data?.filter(row => matches(row.patient, row.medicine, row.batch)).map(row => <div key={row.id} className="flex items-center justify-between py-3">
        <p>{row.type} · {row.patient} · {row.medicine} · {row.quantity} units</p>
        {row.type === 'DISPENSE' && <button className="btn-secondary" onClick={() => setReturning({ ...row, request: crypto.randomUUID() })}>Record return</button>}
      </div>)}
    </section>}
    {target && <Dialog title={'Dispense ' + target.item.medicine_name} pending={post.isPending} close={() => setTarget(null)}
      submit={event => form(event, fields => post.mutate({ path: '/pharmacy/prescriptions/items/' + target.item.id + '/dispense',
        body: { batch_id: fields.get('batch'), quantity: Number(fields.get('quantity')), request_key: target.request } }))}>
      <label>Batch<select name="batch" required className="input"><option value="">Select eligible batch</option>
        {options.map(batch => <option key={batch.id} value={batch.id}>{batch.batch_number} · {batch.quantity_on_hand} units</option>)}</select></label>
      {!options.length && <p>No usable stock in the prescription branch.</p>}
      <label>Quantity<input className="input" name="quantity" type="number" min="1" max={target.item.quantity - target.item.dispensed_quantity} required /></label>
      {post.isError && <p role="alert">{message(post.error)}</p>}
    </Dialog>}
    {receiving && <Dialog title="Receive stock" pending={post.isPending} close={() => setReceiving(false)} submit={event => form(event, fields =>
      post.mutate({ path: '/pharmacy/inventory', body: { ...Object.fromEntries(fields), quantity_on_hand: Number(fields.get('quantity_on_hand')),
        unit_price: Number(fields.get('unit_price')), purchase_price: Number(fields.get('purchase_price')) } }))}>
      <label>Medicine<select className="input" required name="medicine_id"><option value="">Select medicine</option>{medicineOptions}</select></label>
      <label>Branch<select className="input" required name="branch_id"><option value="">Select branch</option>{branchOptions}</select></label>
      {[['batch_number','Batch number','text'], ['supplier','Supplier','text'], ['expiry_date','Expiry date','date'], ['quantity_on_hand','Quantity','number'],
        ['purchase_price','Purchase price','number'], ['unit_price','Selling price','number']].map(([key, label, type]) =>
        <label key={key}>{label}<input className="input" required name={key} type={type} min={type === 'number' ? '0' : undefined}
          step={key.endsWith('price') ? '.01' : undefined}/></label>)}
      {post.isError && <p role="alert">{message(post.error)}</p>}
    </Dialog>}
    {prescribing && <Dialog title="Sign prescription" pending={post.isPending} close={() => setPrescribing(false)} submit={event => form(event, fields =>
      post.mutate({ path: '/pharmacy/prescriptions', body: { patient_id: fields.get('patient_id'), branch_id: fields.get('branch_id'),
        items: [{ medicine_id: fields.get('medicine_id'), quantity: Number(fields.get('quantity')), dosage: fields.get('dosage'), frequency: fields.get('frequency') }] } }))}>
      <label>Patient<select className="input" required name="patient_id"><option value="">Select patient</option>
        {patients.data?.map(row => <option key={row.id} value={row.id}>{row.patient_id} · {row.full_name}</option>)}</select></label>
      <label>Branch<select className="input" required name="branch_id"><option value="">Select branch</option>{branchOptions}</select></label>
      <label>Medicine<select className="input" required name="medicine_id"><option value="">Select medicine</option>{medicineOptions}</select></label>
      <label>Quantity<input className="input" name="quantity" type="number" min="1" required /></label>
      <label>Dose<input className="input" name="dosage" required/></label><label>Frequency<input className="input" name="frequency" required/></label>
      {post.isError && <p role="alert">{message(post.error)}</p>}
    </Dialog>}
    {adjusting && <Dialog title={'Adjust ' + adjusting.batch_number} pending={post.isPending} close={() => setAdjusting(null)}
      submit={event => form(event, fields => post.mutate({ path: '/pharmacy/inventory/' + adjusting.id + '/adjust',
        body: { quantity: Number(fields.get('quantity')), reason: fields.get('reason') } }))}>
      <label>Quantity change<input className="input" name="quantity" type="number" required/></label>
      <label>Reason<input className="input" name="reason" minLength={5} required/></label>
      {post.isError && <p role="alert">{message(post.error)}</p>}
    </Dialog>}
    {returning && <Dialog title={'Return ' + returning.medicine} pending={post.isPending} close={() => setReturning(null)}
      submit={event => form(event, fields => post.mutate({ path: '/pharmacy/dispensing-history/' + returning.id + '/return',
        body: { quantity: Number(fields.get('quantity')), reason: fields.get('reason'), restock_verified: fields.get('restock') === 'on',
          request_key: returning.request } }))}>
      <label>Quantity<input className="input" name="quantity" type="number" min="1" max={returning.quantity} required/></label>
      <label>Reason<input className="input" name="reason" minLength={5} required/></label>
      <label><input name="restock" type="checkbox"/> Verified that this product can be restocked</label>
      {post.isError && <p role="alert">{message(post.error)}</p>}
    </Dialog>}
  </div>
}

function Dialog({title, pending, close, submit, children}: {
  title: string; pending: boolean; close: () => void; submit: (event: React.FormEvent<HTMLFormElement>) => void; children: React.ReactNode
}) {
  return <div role="dialog" aria-modal="true" aria-label={title} className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-4">
    <form className="grid max-h-full w-full max-w-lg gap-3 overflow-auto rounded-lg bg-white p-5 text-sm" onSubmit={submit}>
      <h2 className="text-lg font-semibold">{title}</h2>{children}
      <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={close}>Close</button>
        <button disabled={pending} className="btn-primary">{pending ? 'Saving…' : 'Confirm'}</button></div>
    </form>
  </div>
}
