import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import api from '../lib/api'
import { clinics } from './DoctorsPage'
import { RegistrationModal } from './PatientsPage'

interface Appointment {
  id: string
  patient_name: string
  patient_code: string
  doctor_id: string
  doctor_name: string
  scheduled_time: string
  duration_minutes: number
  reason: string
  status: string
  appointment_type: string | null
}

const dateTime = (value: string) => new Intl.DateTimeFormat('en-IN', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata',
}).format(new Date(value))

export default function AppointmentsPage() {
  const cache = useQueryClient()
  const [params, setParams] = useSearchParams()
  const doctorId = params.get('doctor') ?? ''
  const q = params.get('q') ?? ''
  const status = params.get('status') ?? ''
  const update = (key: string, value: string) => setParams(previous => {
    const next = new URLSearchParams(previous)
    if (value) next.set(key, value)
    else next.delete(key)
    return next
  }, { replace: key !== 'doctor' })
  const [patientSearch, setPatientSearch] = useState('')
  const [patientId, setPatientId] = useState('')
  const [registeredPatient, setRegisteredPatient] = useState<{id: string; full_name: string} | null>(null)
  const [day, setDay] = useState('')
  const [slot, setSlot] = useState('')
  const [reason, setReason] = useState('')
  const [kind, setKind] = useState('CONSULTATION')
  const [reschedule, setReschedule] = useState<Appointment | null>(null)
  const [register, setRegister] = useState(false)
  const [confirmation, setConfirmation] = useState('')
  const [failure, setFailure] = useState('')
  const { data: doctors = [], isError: doctorsError } = useQuery({ queryKey: ['clinic-doctors'], queryFn: clinics })
  const doctor = doctors.find(row => row.id === doctorId)
  const appointments = useQuery({
    queryKey: ['appointments', status], queryFn: () => api.get<Appointment[]>('/appointments', {
      params: { status_filter: status || undefined },
    }).then(r => r.data),
  })
  const patients = useQuery({
    queryKey: ['appointment-patients', patientSearch],
    queryFn: () => api.get<{id: string; full_name: string; patient_id: string}[]>('/patients', {
      params: { q: patientSearch, limit: 20 },
    }).then(r => r.data),
    enabled: patientSearch.trim().length >= 2 && !reschedule,
  })
  const slots = useQuery({
    queryKey: ['clinic-slots', doctorId, day],
    queryFn: () => api.get<{slots: string[]; duration_minutes: number; branch_id: string}>(
      '/appointments/doctors/' + doctorId + '/slots', { params: { day } },
    ).then(r => r.data),
    enabled: !!doctorId && !!day,
  })
  const changed = () => Promise.all([
    cache.invalidateQueries({ queryKey: ['appointments'] }),
    cache.invalidateQueries({ queryKey: ['clinic-slots'] }),
  ])
  const save = useMutation({
    mutationFn: () => reschedule
      ? api.patch<Appointment>('/appointments/' + reschedule.id + '/schedule', { scheduled_time: slot }).then(r => r.data)
      : api.post<Appointment>('/appointments', {
        patient_id: patientId, doctor_id: doctorId, scheduled_time: slot, duration_minutes: slots.data?.duration_minutes,
        reason, appointment_type: kind, branch_id: doctor?.branch_id,
      }).then(r => r.data),
    onSuccess: response => {
      setConfirmation((reschedule ? 'Rescheduled' : 'Confirmed') + ' · ' + dateTime(response.scheduled_time))
      setReschedule(null); setSlot(''); setReason(''); setFailure(''); changed()
    },
    onError: (error: any) => { setFailure(typeof error.response?.data?.detail === 'string' ? error.response.data.detail : 'Appointment could not be saved.'); changed() },
  })
  const transition = useMutation({
    mutationFn: ({ id, status }: {id: string; status: string}) => api.patch('/appointments/' + id + '/status', { status }),
    onSuccess: () => { setFailure(''); changed() },
    onError: (error: any) => setFailure(error.response?.data?.detail || 'Appointment status could not be saved.'),
  })
  const filtered = appointments.data?.filter(row =>
    [row.patient_name, row.patient_code, row.doctor_name, row.reason].some(value => value?.toLowerCase().includes(q.toLowerCase())),
  ) ?? []

  return <div className="space-y-5">
    <header className="flex flex-wrap justify-between gap-2">
      <h1 className="text-xl font-bold">Outpatient &amp; Clinic Appointments</h1>
      <Link className="btn-secondary" to="/doctors">Doctor Directory</Link>
    </header>
    {confirmation && <p role="status" className="rounded bg-green-50 p-3 text-green-800">{confirmation}</p>}
    {failure && <p role="alert" className="rounded bg-red-50 p-3 text-red-800">{failure}</p>}
    <form className="card grid gap-3 p-4 md:grid-cols-2" onSubmit={event => { event.preventDefault(); save.mutate() }}>
      <h2 className="font-semibold md:col-span-2">{reschedule ? 'Reschedule appointment' : 'Book Appointment'}</h2>
      {doctorsError && <p role="alert">Doctors could not be loaded.</p>}
      <label>Doctor<select className="input" value={doctorId} disabled={!!reschedule}
        onChange={event => { update('doctor', event.target.value); setSlot('') }}>
        <option value="">Select doctor</option>
        {doctors.filter(row => row.bookable).map(row => <option value={row.id} key={row.id}>{row.full_name}</option>)}
      </select></label>
      <div><span className="block">Branch</span><p className="py-2 text-sm">{doctor?.branch_name ?? 'Select a doctor'}</p></div>
      {!reschedule ? <>
        <label>Patient search<input className="input" value={patientSearch} placeholder="Name, hospital ID or mobile"
          onChange={event => { setPatientSearch(event.target.value); setPatientId(''); setRegisteredPatient(null) }}/></label>
        <div><label>Patient<select className="input" required value={patientId} onChange={event => setPatientId(event.target.value)}>
          <option value="">Select patient</option>
          {registeredPatient && <option value={registeredPatient.id}>{registeredPatient.full_name}</option>}
          {patients.data?.map(row => <option value={row.id} key={row.id}>{row.patient_id} · {row.full_name}</option>)}
        </select></label>
        <button type="button" className="mt-2 text-sm text-blue-700 underline" onClick={() => setRegister(true)}>Register patient</button>
        {patients.isError && <p role="alert">Patient search failed.</p>}</div>
        <label>Appointment type<select className="input" value={kind} onChange={event => setKind(event.target.value)}>
          <option value="CONSULTATION">Consultation</option><option value="FOLLOW_UP">Follow-up</option><option value="PROCEDURE">Procedure consultation</option>
        </select></label>
        <label>Consultation reason<input required minLength={3} maxLength={500} className="input" value={reason}
          onChange={event => setReason(event.target.value)}/></label>
      </> : <p className="md:col-span-2">{reschedule.patient_name} · {dateTime(reschedule.scheduled_time)}</p>}
      <label>Appointment date<input required className="input" type="date" value={day}
        onChange={event => { setDay(event.target.value); setSlot('') }}/></label>
      <label>Available slot<select required className="input" value={slot} onChange={event => setSlot(event.target.value)}>
        <option value="">{slots.isFetching ? 'Checking availability…' : !day || !doctor ? 'Select doctor and date' : 'Select time'}</option>
        {slots.data?.slots.map(value => <option key={value} value={value}>{dateTime(value)}</option>)}
      </select>{slots.isSuccess && !slots.data.slots.length && <span className="text-sm text-gray-500">No available slots on this date.</span>}
      {slots.isError && <span className="text-sm text-red-700">Availability could not be loaded.</span>}</label>
      <div className="flex gap-3 md:col-span-2">
        <button className="btn-primary" disabled={!slot || save.isPending || (!reschedule && !patientId)}>Confirm {reschedule ? 'reschedule' : 'booking'}</button>
        {reschedule && <button type="button" className="btn-secondary" onClick={() => { setReschedule(null); setSlot('') }}>Discard change</button>}
      </div>
    </form>
    <section className="card p-4">
      <div className="mb-3 flex flex-wrap gap-3">
        <input aria-label="Search appointments" className="input max-w-md" value={q} placeholder="Search appointment history"
          onChange={event => update('q', event.target.value)}/>
        <select aria-label="Appointment status filter" className="input max-w-52" value={status} onChange={event => update('status', event.target.value)}>
          <option value="">All statuses</option>
          {['SCHEDULED', 'CONFIRMED', 'CHECKED_IN', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED'].map(value => <option key={value}>{value}</option>)}
        </select>
      </div>
      {appointments.isLoading && <p role="status">Loading appointments…</p>}
      {appointments.isError && <p role="alert">Appointment history could not be loaded.</p>}
      {appointments.isSuccess && !filtered.length && <p>No appointments match these filters.</p>}
      <div className="divide-y">
        {filtered.map(row => <article key={row.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
          <div><p className="font-semibold">{row.patient_name} · {row.patient_code}</p>
            <p className="text-sm">{row.doctor_name} · {dateTime(row.scheduled_time)} · {row.duration_minutes} minutes</p>
            <p className="text-sm text-gray-600">{row.reason}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="badge badge-info">{row.status.replaceAll('_', ' ')}</span>
            {['SCHEDULED', 'CONFIRMED'].includes(row.status) && <>
              <button className="btn-secondary" onClick={() => { update('doctor', row.doctor_id); setReschedule(row); setSlot(''); window.scrollTo(0, 0) }}>Reschedule</button>
              <button className="btn-secondary" disabled={transition.isPending} onClick={() => transition.mutate({ id: row.id, status: 'CANCELLED' })}>Cancel</button>
              <button className="btn-primary" disabled={transition.isPending} onClick={() => transition.mutate({ id: row.id, status: 'CHECKED_IN' })}>Check In</button>
            </>}
            {['CHECKED_IN', 'IN_PROGRESS'].includes(row.status) &&
              <button className="btn-primary" disabled={transition.isPending} onClick={() => transition.mutate({ id: row.id, status: 'COMPLETED' })}>Complete</button>}
          </div>
        </article>)}
      </div>
    </section>
    {register && <RegistrationModal onClose={() => setRegister(false)} onCreated={async id => {
      setRegister(false)
      try {
        const response = await api.get('/patients/' + id)
        setRegisteredPatient(response.data); setPatientId(id)
      } catch { setFailure('Patient was registered. Search the directory to select them.') }
    }}/>}
  </div>
}
