import { useState, useEffect } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle, ChevronLeft, ChevronRight, RefreshCw, Search, UserPlus, X } from 'lucide-react'
import api from '../lib/api'
import { useAuthStore } from '../store/authStore'
import clsx from 'clsx'

const message = (error: any) => error?.response?.data?.detail || error?.message || 'The request could not be completed.'

type RegistryPatient = {
  id: string
  patient_id: string
  full_name: string
  age: number
  gender: string
  blood_group?: string
  mobile: string
  patient_type: 'INPATIENT' | 'OUTPATIENT'
  current_status: 'ADMITTED' | 'DISCHARGED' | 'OUTPATIENT'
  is_synthetic: boolean
  registration_date: string
  registered_branch_name?: string
}

const STATUS_STYLES = {
  ADMITTED: 'badge-info',
  DISCHARGED: 'badge-success',
  OUTPATIENT: 'badge-gray',
}

const registrationFormatter = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC',
})

export default function PatientsPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const [registering, setRegistering] = useState(false)
  const filters = {
    q: params.get('q') ?? '', status_filter: params.get('status_filter') ?? '', branch_id: params.get('branch_id') ?? '',
    registered_from: params.get('registered_from') ?? '', registered_to: params.get('registered_to') ?? '',
    sort_by: params.get('sort_by') ?? 'registration_date',
  }
  const setPage = (value: number) => setParams(previous => {
    const next = new URLSearchParams(previous)
    next.set('page', String(value))
    return next
  })
  const updateFilter = (name: keyof typeof filters, value: string) => {
    setParams(previous => {
      const next = new URLSearchParams(previous)
      if (value) next.set(name, value)
      else next.delete(name)
      next.delete('page')
      return next
    }, { replace: true })
  }

  const limit = 15
  const invalidDates = !!filters.registered_from && !!filters.registered_to && filters.registered_from > filters.registered_to
  const { data, isLoading, error } = useQuery<RegistryPatient[]>({
    queryKey: ['patients', page, filters],
    queryFn: () => api.get('/patients', {
      params: { ...Object.fromEntries(Object.entries(filters).filter(([, value]) => value)),
        offset: (page - 1) * limit, limit: limit + 1 },
    }).then(response => response.data),
    enabled: !invalidDates,
  })
  const { data: branches = [], error: branchError } = useQuery<{id: string; name: string}[]>({
    queryKey: ['branches'],
    queryFn: () => api.get('/organization/branches').then(response => response.data),
    staleTime: 5 * 60 * 1000,
  })
  const patients = data?.slice(0, limit) ?? []

  return <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-xl font-bold">Patient Registry</h1>
      <button className="btn-primary flex items-center gap-2" onClick={() => setRegistering(true)}>
        <UserPlus size={15}/>Register Patient
      </button>
    </div>
    <section aria-label="Patient filters" className="card grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-3">
      <label className="text-xs font-medium">Search patients
        <span className="relative mt-1 block">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"/>
          <input className="input pl-8" placeholder="Patient ID, name, or mobile" value={filters.q}
            onChange={event => updateFilter('q', event.target.value)}/>
        </span>
      </label>
      <label className="text-xs font-medium">Hospital branch
        <select className="input mt-1" value={filters.branch_id} onChange={event => updateFilter('branch_id', event.target.value)}>
          <option value="">All branches</option>
          {branches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
        </select>
      </label>
      <label className="text-xs font-medium">Admission status
        <select className="input mt-1" value={filters.status_filter} onChange={event => updateFilter('status_filter', event.target.value)}>
          <option value="">All statuses</option>
          <option value="ADMITTED">Admitted</option>
          <option value="DISCHARGED">Discharged</option>
          <option value="OUTPATIENT">Outpatient</option>
        </select>
      </label>
      <label className="text-xs font-medium">Registered from
        <input className="input mt-1" type="date" value={filters.registered_from}
          onChange={event => updateFilter('registered_from', event.target.value)}/>
      </label>
      <label className="text-xs font-medium">Registered through
        <input className="input mt-1" type="date" value={filters.registered_to}
          onChange={event => updateFilter('registered_to', event.target.value)}/>
      </label>
      <label className="text-xs font-medium">Sort by
        <select className="input mt-1" value={filters.sort_by} onChange={event => updateFilter('sort_by', event.target.value)}>
          <option value="registration_date">Registration date (newest first)</option>
          <option value="admission_date">Admission date (newest first)</option>
        </select>
      </label>
    </section>
    {branchError && <Error text="Hospital branches could not be loaded."/>}
    <section aria-label="Patient records" className="card overflow-hidden">
      {invalidDates ? <Error text="The registration start date must be on or before the end date."/>
        : error ? <Error text={message(error)}/>
        : isLoading ? <p role="status" className="p-8 text-center text-gray-500">Loading patients…</p>
        : <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="bg-gray-50"><tr>
              {['Patient ID', 'Patient Name', 'Age / Gender', 'Blood Group', 'Mobile', 'Patient Type', 'Admission Status', 'Registration Date'].map(heading =>
                <th key={heading} scope="col" className="table-th whitespace-nowrap">{heading}</th>)}
            </tr></thead>
            <tbody className="divide-y divide-gray-100">
              {patients.map(patient => <tr key={patient.id} className="cursor-pointer hover:bg-blue-50"
                  onClick={() => navigate('/patients/' + patient.id)}>
                <td className="table-td whitespace-nowrap">
                  <Link className="font-mono text-xs text-blue-700 hover:underline" to={'/patients/' + patient.id}
                    onClick={event => event.stopPropagation()}>{patient.patient_id}</Link>
                </td>
                <td className="table-td">
                  <p className="font-medium">{patient.is_synthetic ? patient.full_name.replace(/ \[SYNTHETIC DEMO\]$/, '') : patient.full_name}</p>
                  {patient.is_synthetic && <span className="badge badge-warning">Synthetic demo</span>}
                  {patient.registered_branch_name && <p className="mt-1 text-xs text-gray-500">{patient.registered_branch_name}</p>}
                </td>
                <td className="table-td whitespace-nowrap capitalize">{patient.age} / {patient.gender.toLowerCase()}</td>
                <td className="table-td">{patient.blood_group || 'Unrecorded'}</td>
                <td className="table-td whitespace-nowrap" title={patient.is_synthetic ? 'Synthetic contact identifier' : undefined}>{patient.mobile}</td>
                <td className="table-td capitalize">{patient.patient_type.toLowerCase()}</td>
                <td className="table-td"><span className={'badge ' + STATUS_STYLES[patient.current_status]}>{patient.current_status}</span></td>
                <td className="table-td whitespace-nowrap">{registrationFormatter.format(new Date(patient.registration_date + 'T00:00:00Z'))}</td>
              </tr>)}
              {!patients.length && <tr><td colSpan={8} className="table-td py-8 text-center text-gray-500">No patients match these filters.</td></tr>}
            </tbody>
          </table>
        </div>}
      <div className="flex items-center justify-between border-t p-3">
        <span className="text-xs text-gray-500">Page {page} · {patients.length} records</span>
        <div>
          <button type="button" aria-label="Previous page" onClick={() => setPage(page - 1)} disabled={page === 1} className="p-1 disabled:opacity-40"><ChevronLeft size={16}/></button>
          <button type="button" aria-label="Next page" onClick={() => setPage(page + 1)} disabled={(data?.length ?? 0) <= limit} className="p-1 disabled:opacity-40"><ChevronRight size={16}/></button>
        </div>
      </div>
    </section>
    {registering && <RegistrationModal onClose={() => setRegistering(false)} onCreated={id => navigate('/patients/' + id)}/>}
  </div>
}

export function Error({ text }: { text: string }) { return <div className="m-4 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700 flex gap-2"><AlertCircle size={16}/>{text}</div> }

export function RegistrationModal({ onClose, onCreated }: { onClose: () => void, onCreated: (id: string) => void }) {
  const client = useQueryClient()
  const user = useAuthStore(s => s.user)
  const [form, setForm] = useState<any>({
    first_name: '',
    last_name: '',
    date_of_birth: '',
    gender: '',
    mobile: '',
    email: '',
    address: '',
    registered_branch_id: user?.branch_id || '',
    emergency_name: '',
    emergency_phone: '',
    emergency_relationship: 'OTHER'
  })
  const [failure, setFailure] = useState('')

  const {
    data: branches = [],
    isLoading: branchesLoading,
    isError: branchesError,
    error: branchesErr,
    refetch: refetchBranches
  } = useQuery<any[]>({
    queryKey: ['branches'],
    queryFn: () => api.get('/organization/branches').then(r => r.data),
    staleTime: 5 * 60 * 1000,
  })

  useEffect(() => {
    if (branches.length > 0) {
      setForm((prev: any) => {
        if (prev.registered_branch_id && branches.some((b: any) => b.id === prev.registered_branch_id)) {
          return prev
        }
        if (user?.branch_id && branches.some((b: any) => b.id === user.branch_id)) {
          return { ...prev, registered_branch_id: user.branch_id }
        }
        return { ...prev, registered_branch_id: branches[0].id }
      })
    }
  }, [branches, user?.branch_id])

  const create = useMutation({
    mutationFn: (payload: any) => api.post('/patients', payload).then(r => r.data),
    onSuccess: patient => {
      client.invalidateQueries({ queryKey: ['patients'] })
      client.invalidateQueries({ queryKey: ['dashboard-summary'] })
      onCreated(patient.id)
    },
    onError: err => setFailure(message(err))
  })

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    setFailure('')
    if (!form.registered_branch_id) return setFailure('Select the registering branch.')
    const payload: any = {
      first_name: form.first_name,
      last_name: form.last_name,
      date_of_birth: form.date_of_birth,
      gender: form.gender,
      mobile: form.mobile,
      registered_branch_id: form.registered_branch_id,
      email: form.email || undefined,
      address: form.address || undefined
    }
    if (form.emergency_name || form.emergency_phone) {
      payload.emergency_contact = {
        name: form.emergency_name,
        phone: form.emergency_phone,
        relationship_type: form.emergency_relationship,
        is_primary: true
      }
    }
    create.mutate(payload)
  }

  const field = (name: string, label: string, type = 'text', required = false) => (
    <label className="text-sm">
      <span className="block mb-1 text-gray-700">{label}{required && ' *'}</span>
      <input
        type={type}
        required={required}
        className="input"
        value={form[name]}
        onChange={e => setForm({ ...form, [name]: e.target.value })}
      />
    </label>
  )

  return (
    <div className="fixed inset-0 z-50 bg-black/50 grid place-items-center p-4">
      <form onSubmit={submit} className="bg-white rounded-xl shadow-2xl w-full max-w-2xl max-h-[90vh] overflow-auto">
        <div className="p-5 border-b flex justify-between">
          <div>
            <h2 className="font-semibold text-lg">Register Patient</h2>
            <p className="text-xs text-gray-500">Creates the patient, registration event and audit record.</p>
          </div>
          <button type="button" onClick={onClose}><X size={18}/></button>
        </div>
        <div className="p-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
          {failure && <div className="sm:col-span-2"><Error text={failure}/></div>}
          {branchesError && (
            <div className="sm:col-span-2 p-3 bg-red-50 border border-red-200 rounded text-xs text-red-700 flex items-center justify-between">
              <span>Could not load hospital branches: {message(branchesErr)}</span>
              <button
                type="button"
                onClick={() => refetchBranches()}
                className="px-2 py-1 bg-white border border-red-300 rounded hover:bg-red-50 font-medium flex items-center gap-1"
              >
                <RefreshCw size={12}/> Retry
              </button>
            </div>
          )}
          {field('first_name', 'First name', 'text', true)}
          {field('last_name', 'Last name', 'text', true)}
          {field('date_of_birth', 'Date of birth', 'date', true)}
          <label className="text-sm">
            <span className="block mb-1 text-gray-700">Gender *</span>
            <select
              required
              className="input"
              value={form.gender}
              onChange={e => setForm({ ...form, gender: e.target.value })}
            >
              <option value="">Select…</option>
              <option>MALE</option>
              <option>FEMALE</option>
              <option>OTHER</option>
            </select>
          </label>
          {field('mobile', 'Mobile', 'tel', true)}
          {field('email', 'Email', 'email')}
          <label className="text-sm sm:col-span-2">
            <span className="block mb-1 text-gray-700">Address</span>
            <input
              className="input"
              value={form.address}
              onChange={e => setForm({ ...form, address: e.target.value })}
            />
          </label>
          <label className="text-sm sm:col-span-2">
            <div className="flex items-center justify-between mb-1">
              <span className="block text-gray-700 font-medium">Registering branch *</span>
              {branchesLoading && (
                <span className="text-xs text-blue-600 flex items-center gap-1">
                  <RefreshCw size={11} className="animate-spin"/> Loading branches...
                </span>
              )}
            </div>
            <select
              required
              disabled={branchesLoading || (branches.length === 0 && !branchesError)}
              className={clsx('input', branchesError && 'border-red-400 bg-red-50')}
              value={form.registered_branch_id}
              onChange={e => setForm({ ...form, registered_branch_id: e.target.value })}
            >
              {branchesLoading ? (
                <option value="">Loading branches...</option>
              ) : branchesError ? (
                <option value="">Error loading branches (click retry above)</option>
              ) : branches.length === 0 ? (
                <option value="">No hospital branches found</option>
              ) : (
                <>
                  <option value="">Select branch…</option>
                  {branches.map((b: any) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.code})
                    </option>
                  ))}
                </>
              )}
            </select>
          </label>
          <p className="sm:col-span-2 text-sm font-semibold text-gray-700 pt-1">Emergency contact</p>
          {field('emergency_name', 'Name')}
          {field('emergency_phone', 'Mobile', 'tel')}
          <label className="text-sm">
            <span className="block mb-1 text-gray-700">Relationship</span>
            <input
              className="input"
              value={form.emergency_relationship}
              onChange={e => setForm({ ...form, emergency_relationship: e.target.value })}
            />
          </label>
        </div>
        <div className="p-5 border-t flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>Cancel</button>
          <button disabled={create.isPending || branchesLoading} className="btn-primary">
            {create.isPending ? 'Registering…' : 'Register & open Patient 360'}
          </button>
        </div>
      </form>
    </div>
  )
}
