import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import api from '../lib/api'

export interface ClinicDoctor {
  id: string
  full_name: string
  specialization: string
  department: string | null
  branch_name: string | null
  branch_id: string | null
  available_days: string[]
  available_hours: string
  duration_minutes: number
  consultation_fee: number | null
  bookable: boolean
  next_slots: string[]
}

export const clinics = () => api.get<ClinicDoctor[]>('/appointments/doctors').then(response => response.data)

export default function DoctorsPage() {
  const [params, update] = useSearchParams()
  const search = params.get('q') ?? ''
  const query = useQuery({ queryKey: ['clinic-doctors'], queryFn: clinics })
  const doctors = query.data?.filter(doctor =>
    [doctor.full_name, doctor.specialization, doctor.branch_name].some(value => value?.toLowerCase().includes(search.toLowerCase())),
  ) ?? []

  return <div className="space-y-4">
    <h1 className="text-xl font-bold">Doctor Directory</h1>
    <input className="input max-w-lg" aria-label="Search doctors" placeholder="Name, specialty or branch"
      value={search} onChange={event => update(event.target.value ? { q: event.target.value } : {}, { replace: true })}/>
    {query.isLoading && <p role="status">Loading doctors…</p>}
    {query.isError && <p role="alert">The doctor directory could not be loaded.</p>}
    {query.isSuccess && !doctors.length && <p>No doctors match this search.</p>}
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      {doctors.map(doctor => <article key={doctor.id} className="card space-y-3 p-5">
        <div><h2 className="font-semibold">{doctor.full_name}</h2><p className="text-sm text-gray-600">{doctor.specialization}</p></div>
        <dl className="space-y-1 text-sm">
          <div><dt className="inline font-medium">Branch </dt><dd className="inline">{doctor.branch_name ?? 'Unassigned'}</dd></div>
          <div><dt className="inline font-medium">Department </dt><dd className="inline">{doctor.department ?? 'Unrecorded'}</dd></div>
          <div><dt className="inline font-medium">Consultation </dt><dd className="inline">{doctor.consultation_fee == null ? 'Approved tariff unavailable' : '₹' + doctor.consultation_fee.toLocaleString('en-IN')}</dd></div>
          <div><dt className="inline font-medium">Schedule </dt><dd className="inline">{doctor.available_days.map(day => day.slice(0, 3)).join(', ')} · {doctor.available_hours} · {doctor.duration_minutes} min</dd></div>
          {doctor.bookable && <div><dt className="inline font-medium">Next slots </dt><dd className="inline">{doctor.next_slots?.length
            ? doctor.next_slots.map(slot => new Date(slot).toLocaleString('en-IN', {
              day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata',
            })).join(' · ') : 'None in the next seven days'}</dd></div>}
        </dl>
        {doctor.bookable
          ? <Link className="btn-primary inline-flex" to={'/appointments?doctor=' + doctor.id}>Book Appointment</Link>
          : <p className="text-sm text-gray-600">Clinic booking unavailable</p>}
      </article>)}
    </div>
  </div>
}
