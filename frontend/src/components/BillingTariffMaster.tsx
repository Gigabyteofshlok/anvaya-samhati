import { useState, type FormEvent } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import api from '../lib/api'

const demoRates = [
  ['ROOM_ICU', 'DAY', 20000], ['ROOM_DELUXE', 'DAY', 18000], ['ROOM_PRIVATE_PREMIUM', 'DAY', 25000],
  ['ROOM_PRIVATE', 'DAY', 15000], ['ROOM_SEMI_PRIVATE', 'DAY', 13000], ['ROOM_THREE_SHARING', 'DAY', 12500],
  ['ROOM_TWO_SHARING', 'DAY', 13000], ['ROOM_GENERAL', 'DAY', 8000], ['MD_VISIT', 'VISIT', 2000],
  ['MS_VISIT', 'VISIT', 3000], ['ANAESTHETIST', 'PROCEDURE', 1500], ['RMO', 'DAY', 1500], ['NURSING', 'DAY', 1500],
] as const

type Tariff = { id: string; branch_id: string; service_code: string; department: string; unit: string; price: number; tax_percent: number; effective_on: string; approved_at?: string; retired_at?: string }

export default function BillingTariffMaster() {
  const [open, setOpen] = useState(false)
  const [code, setCode] = useState('')
  const [unit, setUnit] = useState('ITEM')
  const [price, setPrice] = useState('')
  const [editing, setEditing] = useState<Tariff | null>(null)
  const tariffs = useQuery<Tariff[]>({ queryKey: ['tariffs'], enabled: open, queryFn: () => api.get('/billing/tariffs').then(r => r.data) })
  const branches = useQuery<{ id: string; name: string }[]>({ queryKey: ['tariff-branches'], enabled: open, queryFn: () => api.get('/organization/branches').then(r => r.data) })
  const change = useMutation({
    mutationFn: ({ path, data, edit }: { path: string; data?: object; edit?: boolean }) => api[edit ? 'patch' : 'post'](path, data),
    onSuccess: () => { setEditing(null); void tariffs.refetch() },
  })
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    change.mutate({ path: editing ? '/billing/tariffs/' + editing.id : '/billing/tariffs', edit: !!editing,
      data: { ...Object.fromEntries(fields), service_code: code, unit, price } })
  }
  return <section className="card p-4 space-y-3">
    <button type="button" className="btn-secondary" aria-expanded={open} onClick={() => setOpen(value => !value)}>Tariff master</button>
    {open && <>
      <p className="text-sm">Create a dated draft to introduce a rate or replace a rate from a new effective date. Demo presets require approval. Retire an incorrect version to prevent future captures.</p>
      <label>Demo rate preset<select className="input" defaultValue="" onChange={event => {
        const preset = demoRates.find(row => row[0] === event.target.value)
        if (preset) { setCode(preset[0]); setUnit(preset[1]); setPrice(String(preset[2])) }
      }}><option value="">Select a preset</option>{demoRates.map(([name, basis, rate]) => <option key={name} value={name}>{name.replaceAll('_', ' ')} · ₹{rate} · {basis}</option>)}</select></label>
      <form key={editing?.id ?? 'new'} className="grid gap-3 md:grid-cols-3" onSubmit={submit}>
        <label>Branch<select name="branch_id" className="input" defaultValue={editing?.branch_id ?? ''} required><option value="">Select branch</option>{branches.data?.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></label>
        <label>Service code<input className="input" value={code} onChange={e => setCode(e.target.value.toUpperCase())} required /></label>
        <label>Department<input className="input" name="department" defaultValue={editing?.department} required /></label>
        <label>Unit<select className="input" value={unit} onChange={e => setUnit(e.target.value)}>{['ITEM', 'DAY', 'VISIT', 'PROCEDURE', 'UNCONFIRMED'].map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Rate (INR)<input className="input" type="number" min="0" step="0.01" value={price} onChange={e => setPrice(e.target.value)} required /></label>
        <label>Tax (%)<input className="input" name="tax_percent" type="number" min="0" max="100" step="0.01" defaultValue={editing?.tax_percent} required /></label>
        <label>Effective date<input className="input" name="effective_on" type="date" defaultValue={editing?.effective_on} required /></label>
        <div className="flex items-end gap-2"><button className="btn-primary" disabled={change.isPending}>{editing ? 'Save draft' : 'Create draft'}</button>
          {editing && <button type="button" className="btn-secondary" onClick={() => setEditing(null)}>Cancel edit</button>}</div>
      </form>
      {(change.isError || tariffs.isError || branches.isError) && <p role="alert">Tariff request failed. Check permissions and entered values.</p>}
      {tariffs.isPending && <p>Loading tariff versions…</p>}
      {tariffs.data?.length === 0 && <p>No tariff drafts or approvals recorded.</p>}
      <div className="max-h-80 overflow-auto divide-y">{tariffs.data?.map(row => <div key={row.id} className="flex flex-wrap justify-between gap-2 py-2 text-sm">
        <p>{row.department.startsWith('[SYNTHETIC DEMO]') && <span className="badge badge-warning mr-2">Synthetic demo</span>}
          {row.service_code} · {branches.data?.find(branch => branch.id === row.branch_id)?.name ?? row.branch_id} · ₹{row.price}/{row.unit} · {row.tax_percent}% tax · {row.effective_on} · {row.retired_at ? 'Retired' : row.approved_at ? 'Approved' : 'Draft'}</p>
        {!row.retired_at && <div className="flex gap-2">
          {!row.approved_at && <button className="btn-secondary text-xs" onClick={() => {
            setEditing(row); setCode(row.service_code); setUnit(row.unit); setPrice(String(row.price))
          }}>Edit draft</button>}
          {!row.approved_at && row.unit !== 'UNCONFIRMED' && <button className="btn-secondary text-xs" disabled={change.isPending} onClick={() => change.mutate({ path: `/billing/tariffs/${row.id}/approve` })}>Approve</button>}
          <button className="btn-secondary text-xs" disabled={change.isPending} onClick={() => change.mutate({ path: `/billing/tariffs/${row.id}/retire` })}>Retire</button>
        </div>}
      </div>)}</div>
    </>}
  </section>
}
