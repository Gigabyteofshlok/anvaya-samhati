import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { BarChart, Bar, LineChart, Line, ResponsiveContainer, XAxis, YAxis, Tooltip, Legend } from 'recharts'
import api from '../lib/api'
import VoiceCopilot from '../components/VoiceCopilot'
import PdfDownloadButton from '../components/PdfDownloadButton'
import { useAuthStore } from '../store/authStore'

const timestamp = (value: string) => Date.parse(value && !/(Z|[+-]\d{2}:\d{2})$/i.test(value) ? `${value}Z` : value)
const formatTime = (value: string) => value ? new Date(timestamp(value)).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) : 'Not documented'
const panel = (title: string, body: ReactNode) => <section className="card p-4 space-y-3"><h2 className="font-semibold">{title}</h2>{body}</section>
const vitalSeries = [
  ['Heart rate (bpm)', 'heart_rate'], ['Blood pressure (mmHg)', 'bp_systolic', 'bp_diastolic'],
  ['SpO₂ (%)', 'spo2'], ['Respiratory rate (breaths/min)', 'respiratory_rate'],
  ['Temperature (stored value, legacy unit unverified)', 'temperature'], ['Weight (kg)', 'weight_kg'],
]

export default function PatientIntelligencePage() {
  const { patientId = '' } = useParams()
  return <PatientIntelligenceWorkspace key={patientId} patientId={patientId} />
}

export function PatientIntelligenceWorkspace({ patientId, embedded = false }: { patientId: string; embedded?: boolean }) {
  const [range, setRange] = useState('24')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [labParameter, setLabParameter] = useState('')
  const [refreshedAt, setRefreshedAt] = useState<number | null>(null)
  const user = useAuthStore(state => state.user)
  const query = (name: string, path: string, enabled = true) => ({
    queryKey: ['patient-intelligence', patientId, name], enabled,
    queryFn: () => api.get(path).then(response => response.data),
  })
  const patient = useQuery(query('patient', `/patients/${patientId}`))
  const id = patient.data?.id
  const care = useQuery(query('care', `/patients/${id}/care-summary`, !!id))
  const vitals = useQuery(query('vitals', `/patients/${id}/vitals`, !!id))
  const notes = useQuery(query('notes', `/patients/${id}/notes`, !!id))
  const timeline = useQuery(query('timeline', `/patients/${id}/timeline`, !!id))
  const mar = useQuery(query('mar', `/clinical-ai/patient-mar/${id}?days=30`, !!id))
  const imaging = useQuery(query('imaging', `/clinical-ai/patient-imaging/${id}`, !!id))
  const fluids = useQuery(query('fluids', `/clinical-ai/patient-fluids/${id}`, !!id))
  const admission = patient.data?.active_admission
  const summary = useMutation({ mutationFn: () => api.post(`/clinical-ai/longitudinal-summary/${id}`, {}, { timeout: 105_000 }).then(response => response.data) })
  const refresh = async () => {
    summary.reset()
    const results = await Promise.all([patient, care, vitals, notes, timeline, mar, imaging, fluids].map(source => source.refetch()))
    if (results.every(source => source.isSuccess)) setRefreshedAt(Date.now())
  }
  const record = useMutation({
    mutationFn: (fields: FormData) => api.post(`/clinical-ai/patient-fluids/${id}`, {
      admission_id: admission.id, category: fields.get('category'), volume_ml: Number(fields.get('volume')),
      observed_at: new Date(String(fields.get('observed'))).toISOString(),
    }),
    onSuccess: () => { void fluids.refetch(); void timeline.refetch() },
  })
  if (!patient.data) return <p role="status">{patient.isError ? 'Patient record unavailable.' : 'Loading patient…'}</p>
  const start = range === 'custom' ? (from ? Date.parse(from) : -Infinity)
    : range === 'admission' ? timestamp(admission?.admitted_at ?? care.data?.admissions?.[0]?.admitted_at ?? '')
    : Date.now() - Number(range) * 3600000
  const end = range === 'custom' && to ? Date.parse(to) : Date.now()
  const inRange = (value: string) => timestamp(value) >= start && timestamp(value) <= end
  const measurements = (vitals.data ?? []).filter((row: any) => inRange(row.timestamp)).map((row: any) => ({
    ...row, time: timestamp(row.timestamp),
  })).sort((a: any, b: any) => a.time - b.time)
  const chartMeasurements = measurements.flatMap((row: any, index: number) => {
    const previous = measurements[index - 1]
    return previous && row.time - previous.time > 8 * 3600000
      ? [{ time: (previous.time + row.time) / 2 }, row] : [row]
  })
  const fluidRows = (fluids.data ?? []).filter((row: any) => inRange(row.observed_at))
  const total = (direction: string): number | null => {
    const values = fluidRows.filter((row: any) => row.direction === direction)
    return values.length ? values.reduce((sum: number, row: any) => sum + row.volume_ml, 0) : null
  }
  const intake = total('INTAKE'), output = total('OUTPUT')
  const daily = new Map<string, { intake?: number; output?: number }>()
  for (const row of fluidRows) {
    const day = new Date(timestamp(row.observed_at)).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' })
    const totals = daily.get(day) ?? {}
    const side = row.direction === 'INTAKE' ? 'intake' : 'output'
    totals[side] = (totals[side] ?? 0) + row.volume_ml
    daily.set(day, totals)
  }
  const labSeries = new Map<string, { time: number; value: number }[]>()
  for (const lab of care.data?.labs ?? []) {
    const when = lab.result?.verified_at ?? lab.result?.entered_at
    if (!when || !inRange(when)) continue
    for (const component of lab.result.components ?? []) {
      const raw = String(component.value ?? '').trim()
      if (!raw || !Number.isFinite(Number(raw))) continue
      const key = `${lab.test_name} · ${component.name} (${component.unit || 'unit not recorded'})`
      const values = labSeries.get(key) ?? []
      values.push({ time: timestamp(when), value: Number(raw) })
      labSeries.set(key, values)
    }
  }
  const rows = (source: { isError: boolean; isPending: boolean }, items: ReactNode[]) =>
    source.isError ? <p role="alert">Records could not be loaded.</p> : source.isPending ? <p>Loading…</p>
      : items.length ? <div className="max-h-96 overflow-auto space-y-2">{items}</div> : <p>No records available.</p>

  return <div className="space-y-4">
    <header className="card p-4"><Link className="underline" to={`/patients/${id}`}>Patient 360</Link>
      <h1 className="text-xl font-bold">{patient.data.full_name} · Clinical Intelligence</h1>
      <button type="button" className="btn-secondary" onClick={() => void refresh()}>Refresh records</button>
      <p className="text-xs text-gray-500">Patient record loaded {formatTime(new Date(refreshedAt ?? patient.dataUpdatedAt).toISOString())}</p>
      <p>{patient.data.patient_id} · {patient.data.age} years · {patient.data.gender}</p>
      <p>{admission ? `${admission.ward_name ?? 'Ward not documented'} · Bed ${admission.bed_number ?? 'not documented'} · Admitted ${formatTime(admission.admitted_at)}` : 'No active admission'}</p>
      <label>Observation window <select className="input" value={range} onChange={e => setRange(e.target.value)}>
        <option value="6">Last 6 hours</option><option value="12">Last 12 hours</option><option value="24">Last 24 hours</option><option value="48">Last 48 hours</option><option value="168">Last seven days</option>
        <option value="admission">Since most recent admission</option><option value="custom">Custom</option>
      </select></label>
      {range === 'custom' && <div className="flex flex-wrap gap-2"><label>From <input type="datetime-local" value={from} onChange={e => setFrom(e.target.value)} /></label><label>To <input type="datetime-local" value={to} onChange={e => setTo(e.target.value)} /></label></div>}
    </header>
    {panel('AI Clinical Summary', <>
      <p>Ollama selects relevant excerpts from the patient’s records for clinician review. Source excerpts retain their documented wording.</p>
      <button type="button" className="btn-primary" disabled={summary.isPending} onClick={() => summary.mutate()}>{summary.isPending ? 'Selecting highlights…' : 'Generate summary'}</button>
      {summary.isError && <p role="alert">{(summary.error as any)?.response?.data?.detail || 'Clinical summary generation failed.'}</p>}
      {summary.data && <div className="space-y-2">
        {summary.data.model && <p>{summary.data.model} · {formatTime(summary.data.generated_at)} · {summary.data.duration_ms} ms</p>}
        {summary.data.highlights.length ? summary.data.highlights.map((item: any, index: number) => <article key={index} className="border-b py-2">
          <p className="font-semibold">{item.category}</p><p>{item.text}</p>
          <p className="text-xs text-gray-500">{formatTime(item.timestamp)} · Record {item.reference}</p>
        </article>) : <p>No source records available.</p>}
      </div>}
    </>)}
    {panel('Vital signs', <>{measurements.some((row: any) => row.notes?.startsWith('[SYNTHETIC DEMO]')) &&
      <p className="text-amber-800">This view includes synthetic demo observations.</p>}
    {rows(vitals, measurements.length ? [<div key="charts" className="grid md:grid-cols-2 gap-4">
      {vitalSeries.map(([label, ...keys]) => <div key={label}><h3>{label}</h3>
        {keys.some(key => measurements.some((row: any) => row[key] != null)) ? <>
          {keys.map(key => {
            const values = measurements.flatMap((row: any) => typeof row[key] === 'number' ? [row[key] as number] : [])
            return <p key={key} className="text-xs">{key.replaceAll('_', ' ')} · latest {values.at(-1) ?? '—'} · previous {values.at(-2) ?? '—'}
              {values.length > 0 && ` · min ${Math.min(...values)} · max ${Math.max(...values)} · mean ${(values.reduce((sum: number, value: number) => sum + value, 0) / values.length).toFixed(1)}`}
            </p>
          })}
          <ResponsiveContainer width="100%" height={175}><LineChart data={chartMeasurements}>
            <XAxis dataKey="time" type="number" domain={['dataMin', 'dataMax']} tickFormatter={value => new Date(value).toLocaleTimeString('en-IN', {timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit'})} />
            <YAxis domain={['auto', 'auto']} /><Tooltip labelFormatter={value => formatTime(new Date(Number(value)).toISOString())} /><Legend />
            {keys.map((key, index) => <Line key={key} dataKey={key} stroke={index ? '#a16207' : '#1d4ed8'} connectNulls={false} isAnimationActive={false} />)}
          </LineChart></ResponsiveContainer>
        </> : <p>No measurements documented.</p>}
      </div>)}
    </div>] : [])}</>)}
    {panel('Clinical summary from patient records', <>
      <p>Admission reason · {admission?.reason ?? care.data?.admissions?.[0]?.reason ?? 'Not documented'}</p>
      <p>Conditions · {(patient.data.conditions ?? []).map((item: any) => item.condition_name).join(', ') || 'Not documented'}</p>
      <p>Allergies · {(patient.data.allergies ?? []).map((item: any) => [item.allergen, item.reaction].filter(Boolean).join(' — ')).join(', ') || 'Not documented'}</p>
    </>)}
    {panel('Prescriptions', rows(care, (care.data?.prescriptions ?? []).map((rx: any) => <article key={rx.id} className="border-b py-2">
      <p>{rx.prescription_number} · {rx.status} · {formatTime(rx.created_at)}</p>
      {rx.items.map((item: any) => <p key={item.id}>{item.medicine_name} · {item.dosage || 'Dose not documented'} · {item.frequency || 'Frequency not documented'}</p>)}
    </article>)))}
    {panel('Medication administration', rows(mar, (mar.data?.records ?? []).filter((r: any) => inRange(r.administered_at ?? r.scheduled_time ?? r.created_at)).map((r: any) => <p key={r.id}>
      {formatTime(r.administered_at ?? r.scheduled_time ?? r.created_at)} · {r.medicine_name} · {r.dosage} · {r.route} · {r.status} · {r.administered_by ?? r.recorded_by} {r.notes}
    </p>)))}
    {panel('Intake and output', <>
      <p>Documented intake {intake == null ? '—' : `${intake} mL`} · output {output == null ? '—' : `${output} mL`}</p>
      <p>{intake == null || output == null ? 'Incomplete balance. Intake or output documentation is missing.' : `Net documented volume ${intake - output} mL`}</p>
      {[...daily].map(([day, totals]) => <p key={day}>{day} · intake {totals.intake ?? '—'} · output {totals.output ?? '—'} · {totals.intake == null || totals.output == null ? 'incomplete' : `net ${totals.intake - totals.output} mL`}</p>)}
      {daily.size > 0 && <ResponsiveContainer width="100%" height={190}><BarChart data={[...daily].reverse().map(([day, totals]) => ({ day, ...totals }))}>
        <XAxis dataKey="day" /><YAxis unit=" mL" /><Tooltip /><Legend />
        <Bar dataKey="intake" fill="#1d4ed8" /><Bar dataKey="output" fill="#a16207" />
      </BarChart></ResponsiveContainer>}
      {rows(fluids, fluidRows.map((row: any) => <p key={row.id}>{formatTime(row.observed_at)} · {row.direction} · {row.category} · {row.volume_ml} mL</p>))}
      {admission?.id && user?.permissions?.includes('vitals.write') && <form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); record.mutate(new FormData(e.currentTarget)) }}>
        <label>Category <select name="category" className="input">{['oral','iv','enteral','blood','other_intake','urine','drain','vomiting','other_output'].map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Volume (mL) <input className="input" name="volume" required type="number" min="1" max="10000" /></label>
        <label>Observed at <input className="input" name="observed" required type="datetime-local" /></label>
        <button className="btn-primary" disabled={record.isPending}>Record observation</button>
      </form>}
      {record.isError && <p role="alert">Observation could not be saved. Check the admission and observation time.</p>}
    </>)}
    {panel('Laboratory and pending investigations', rows(care, (care.data?.labs ?? []).map((lab: any) => <article key={lab.id} className="border-b py-2">
      <p>{lab.test_name} · {lab.status} · {formatTime(lab.created_at)}</p>
      {lab.result?.components?.map((item: any, index: number) => <p key={index}>{item.name} · {item.value} {item.unit} · {item.reference_range} · {item.flag}</p>)}
      <p>{lab.result?.comments || lab.result?.flag}</p>
      {lab.status === 'VERIFIED' && <PdfDownloadButton path={`/laboratory/orders/${lab.id}/document`} filename="laboratory-report.pdf" label="Download verified report" />}
    </article>)))}
    {panel('Repeat laboratory measurements', <>
    <label>Parameter <select className="input" value={labParameter} onChange={event => setLabParameter(event.target.value)}>
      <option value="">All repeat parameters</option>
      {[...labSeries].filter(([, values]) => values.length > 1).map(([label]) => <option key={label}>{label}</option>)}
    </select></label>
    {rows(care, [...labSeries].filter(([label, values]) => values.length > 1 && (!labParameter || label === labParameter)).map(([label, values]) => (
      <div key={label}><h3>{label}</h3>
        <ResponsiveContainer width="100%" height={175}><LineChart data={[...values].sort((a, b) => a.time - b.time)}>
          <XAxis dataKey="time" type="number" domain={['dataMin', 'dataMax']} tickFormatter={value => new Date(value).toLocaleDateString('en-IN', {timeZone: 'Asia/Kolkata'})} />
          <YAxis domain={['auto', 'auto']} /><Tooltip labelFormatter={value => formatTime(new Date(Number(value)).toISOString())} />
          <Line dataKey="value" stroke="#1d4ed8" isAnimationActive={false} />
        </LineChart></ResponsiveContainer>
      </div>
    )))}</>)}
    {panel('Imaging and radiology', rows(imaging, (imaging.data ?? []).map((study: any) => <article key={study.id} className="border-b py-2 space-y-1">
      <p>{study.study_type} · {study.body_region} · {formatTime(study.created_at)} · {study.status}</p>
      {study.study_metadata?.synthetic && !study.file_name && <p className="font-semibold text-amber-800">SYNTHETIC REPORT — NO IMAGE ATTACHED</p>}
      {study.file_name && <Link className="underline" to="/imaging">Open secure imaging workspace</Link>}
      <p>{study.clinical_indication}</p><p className="whitespace-pre-wrap">{study.report_draft}</p>
      <p>Clinician review · {study.radiologist_review || 'Not documented'} {study.radiologist_name}</p>
      {study.status === 'REPORTED' && study.radiologist_review && <PdfDownloadButton path={`/clinical-ai/patient-imaging/study/${study.id}/document`} filename="radiology-report.pdf" label="Download radiology report" />}
      {study.ai_findings?.model_version && <p>Research scores · {study.ai_findings.model_version} · {study.ai_findings.disclaimer || study.ai_findings.limitations}</p>}
      {Object.entries(study.ai_findings?.probabilities ?? {}).map(([name, score]) => <span key={name} className="mr-3">{name} {String(score)}</span>)}
    </article>)))}
    {panel('Progress and nursing notes', rows(notes, (notes.data ?? []).map((note: any) => <article key={note.id} className="border-b py-2">
      <p className="font-medium">{note.title} · {note.note_type}</p><p>{formatTime(note.created_at)} · {note.author_name}</p><p className="whitespace-pre-wrap">{note.content}</p>
    </article>)))}
    {panel('Patient timeline', rows(timeline, (timeline.data ?? []).filter((event: any) => inRange(event.timestamp)).map((event: any) => <article key={event.id}>
      <p>{formatTime(event.timestamp)} · {event.title}</p><p>{event.description}</p>
    </article>)))}
    {!embedded && user?.permissions?.includes('voice.write') && <VoiceCopilot embedded patientId={id} patientName={patient.data.full_name} encounterId={admission?.encounter_id} />}
  </div>
}
