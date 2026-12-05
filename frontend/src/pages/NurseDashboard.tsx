import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import api from '../lib/api'
import { useAuthStore } from '../store/authStore'
import {
  Activity,
  AlertTriangle,
  BedDouble,
  Check,
  CheckCircle2,
  Clock,
  HeartPulse,
  Pill,
  RefreshCw,
  Sparkles,
  User,
  Users,
} from 'lucide-react'
import clsx from 'clsx'
import VoiceCopilot from '../components/VoiceCopilot'

export default function NurseDashboard() {
  const { user } = useAuthStore()
  const navigate = useNavigate()

  const [selectedBedId, setSelectedBedId] = useState<string | null>(null)
  const [completedTasks, setCompletedTasks] = useState<Record<number, boolean>>({})
  const [actionNotice, setActionNotice] = useState<string>('')

  // Quick Vitals Entry Form
  const [hr, setHr] = useState('')
  const [spo2, setSpo2] = useState('')
  const [bpSys, setBpSys] = useState('')
  const [bpDia, setBpDia] = useState('')
  const [temp, setTemp] = useState('')
  const [rr, setRr] = useState('')
  const [submittingVitals, setSubmittingVitals] = useState(false)

  // Quick MAR Entry Form
  const [medName, setMedName] = useState('')
  const [medDose, setMedDose] = useState('')
  const [medRoute, setMedRoute] = useState('ORAL')
  const [medStatus, setMedStatus] = useState('ADMINISTERED')
  const [submittingMAR, setSubmittingMAR] = useState(false)

  const { data: station, isLoading, refetch } = useQuery({
    queryKey: ['nurse-station'],
    queryFn: () => api.get('/clinical/nursing').then((r) => r.data),
    refetchInterval: 30_000,
  })

  const beds = station?.beds ?? []
  const tasks = station?.shift_tasks ?? []
  const criticalCount = station?.critical_alert_count ?? 0

  const selectedBed = beds.find((b: any) => b.bed_id === selectedBedId) || (beds.find((b: any) => b.patient_id) || beds[0])

  const handleRecordVitals = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedBed?.patient_id) return
    setSubmittingVitals(true)
    try {
      await api.post(`/patients/${selectedBed.patient_id}/vitals`, {
        heart_rate: hr ? Number(hr) : undefined,
        spo2: spo2 ? Number(spo2) : undefined,
        bp_systolic: bpSys ? Number(bpSys) : undefined,
        bp_diastolic: bpDia ? Number(bpDia) : undefined,
        temperature: temp ? Number(temp) : undefined,
        respiratory_rate: rr ? Number(rr) : undefined,
        admission_id: selectedBed.admission_id,
      })
      setActionNotice(`Vitals recorded for ${selectedBed.patient_name} in Bed ${selectedBed.bed_number}.`)
      setHr('')
      setSpo2('')
      setBpSys('')
      setBpDia('')
      setTemp('')
      setRr('')
      refetch()
    } catch (err: any) {
      setActionNotice(err?.response?.data?.detail || 'Failed to record vitals.')
    } finally {
      setSubmittingVitals(false)
      setTimeout(() => setActionNotice(''), 4000)
    }
  }

  const handleRecordMAR = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedBed?.patient_id || !medName) return
    setSubmittingMAR(true)
    try {
      await api.post(`/clinical-ai/patient-mar/${selectedBed.patient_id}`, {
        medicine_name: medName,
        dosage: medDose || 'Standard',
        route: medRoute,
        status: medStatus,
        admission_id: selectedBed.admission_id,
      })
      setActionNotice(`MAR entry logged: ${medName} (${medStatus}) for Bed ${selectedBed.bed_number}.`)
      setMedName('')
      setMedDose('')
      refetch()
    } catch (err: any) {
      setActionNotice(err?.response?.data?.detail || 'Failed to record MAR.')
    } finally {
      setSubmittingMAR(false)
      setTimeout(() => setActionNotice(''), 4000)
    }
  }

  const handleSaveVoiceNote = async (title: string, content: string, noteType: string) => {
    if (!selectedBed?.patient_id) return
    await api.post(`/patients/${selectedBed.patient_id}/notes`, {
      title,
      content,
      note_type: noteType,
      admission_id: selectedBed.admission_id,
    })
    setActionNotice(`Nursing note committed to ${selectedBed.patient_name}'s record.`)
    setTimeout(() => setActionNotice(''), 4000)
  }

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2.5">
            <HeartPulse className="text-pink-600" size={26} />
            Nursing Station & Clinical Copilot Workspace
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Welcome, Nurse {user?.full_name ?? 'Care Staff'} — Ward Bed Management, MAR Logging & Rapid Telemetry
          </p>
        </div>
        <button
          onClick={() => refetch()}
          className="flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold bg-white hover:bg-slate-50 border border-slate-300 rounded-lg text-slate-700 shadow-sm transition-colors"
        >
          <RefreshCw size={13} className={clsx(isLoading && 'animate-spin')} />
          Refresh Station
        </button>
      </div>

      {/* Critical Alert Warning Banner */}
      {criticalCount > 0 && (
        <div className="p-4 bg-red-600 text-white rounded-xl shadow-md flex items-center justify-between animate-pulse">
          <div className="flex items-center gap-3">
            <AlertTriangle size={24} className="flex-shrink-0" />
            <div>
              <p className="font-bold text-sm">Critical Patient Alerts Detected ({criticalCount} Beds)</p>
              <p className="text-xs text-red-100">
                Patients with acute hypoxemia (SpO₂ &lt; 92%) or severe hypertensive spikes (SBP &gt;= 180) require immediate nurse evaluation.
              </p>
            </div>
          </div>
        </div>
      )}

      {actionNotice && (
        <div className="p-4 bg-emerald-50 border border-emerald-300 rounded-xl text-emerald-800 text-sm flex items-center gap-2">
          <CheckCircle2 size={16} /> {actionNotice}
        </div>
      )}

      {/* Metric Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card p-4 flex items-center gap-4">
          <div className="w-10 h-10 rounded-lg bg-blue-600 flex items-center justify-center flex-shrink-0 text-white">
            <BedDouble size={18} />
          </div>
          <div>
            <p className="text-xs font-semibold text-slate-400 uppercase">Station Beds</p>
            <p className="text-2xl font-bold text-slate-800">{station?.total_station_beds ?? beds.length}</p>
          </div>
        </div>
        <div className="card p-4 flex items-center gap-4">
          <div className="w-10 h-10 rounded-lg bg-pink-600 flex items-center justify-center flex-shrink-0 text-white">
            <Users size={18} />
          </div>
          <div>
            <p className="text-xs font-semibold text-slate-400 uppercase">Occupied Beds</p>
            <p className="text-2xl font-bold text-pink-600">{station?.occupied_count ?? 0}</p>
          </div>
        </div>
        <div className="card p-4 flex items-center gap-4">
          <div className="w-10 h-10 rounded-lg bg-amber-500 flex items-center justify-center flex-shrink-0 text-white">
            <Clock size={18} />
          </div>
          <div>
            <p className="text-xs font-semibold text-slate-400 uppercase">Vitals Due</p>
            <p className="text-2xl font-bold text-amber-600">{station?.pending_vitals_count ?? 0}</p>
          </div>
        </div>
        <div className="card p-4 flex items-center gap-4">
          <div className="w-10 h-10 rounded-lg bg-purple-600 flex items-center justify-center flex-shrink-0 text-white">
            <CheckCircle2 size={18} />
          </div>
          <div>
            <p className="text-xs font-semibold text-slate-400 uppercase">Pending Tasks</p>
            <p className="text-2xl font-bold text-purple-600">{tasks.length}</p>
          </div>
        </div>
      </div>

      {/* 2-Column Main Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column (2/3): Interactive Bed Grid + Selected Bed Actions */}
        <div className="lg:col-span-2 space-y-6">
          {/* Bed Cards Grid */}
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-sm text-slate-800 flex items-center gap-2">
                <BedDouble size={16} className="text-blue-600" />
                Ward Bed Board (Click Bed to Open Context)
              </h3>
              <span className="text-xs text-slate-400 font-mono">Real-time occupancy</span>
            </div>

            {beds.length === 0 ? (
              <div className="p-8 text-center text-slate-400 text-xs">No beds configured in this station.</div>
            ) : (
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                {beds.map((b: any) => {
                  const isSelected = selectedBed?.bed_id === b.bed_id
                  const isCritical =
                    b.latest_vitals?.spo2 && b.latest_vitals.spo2 < 92

                  return (
                    <div
                      key={b.bed_id}
                      onClick={() => setSelectedBedId(b.bed_id)}
                      className={clsx(
                        'p-3.5 rounded-xl border cursor-pointer transition-all space-y-2 relative',
                        isSelected
                          ? 'border-blue-600 bg-blue-50/60 ring-2 ring-blue-500/20'
                          : 'border-slate-200 hover:border-slate-300 bg-white'
                      )}
                    >
                      {isCritical && (
                        <div className="absolute top-2 right-2 w-2.5 h-2.5 rounded-full bg-red-600 animate-pulse" />
                      )}
                      <div className="flex items-center justify-between">
                        <span className="font-extrabold text-sm text-slate-900">{b.bed_number}</span>
                        <span
                          className={clsx(
                            'text-[9px] font-bold px-1.5 py-0.5 rounded uppercase',
                            b.status === 'OCCUPIED'
                              ? 'bg-blue-100 text-blue-800'
                              : b.status === 'AVAILABLE'
                              ? 'bg-emerald-100 text-emerald-800'
                              : 'bg-amber-100 text-amber-800'
                          )}
                        >
                          {b.status}
                        </span>
                      </div>
                      <div className="text-xs">
                        <p className="font-bold text-slate-800 truncate">
                          {b.patient_name || <span className="text-slate-400 italic">Empty Bed</span>}
                        </p>
                        <p className="text-[10px] text-slate-400">{b.ward_name}</p>
                      </div>

                      {b.latest_vitals && (
                        <div className="text-[10px] font-mono text-slate-600 pt-1 border-t border-slate-100 flex items-center justify-between">
                          <span>SpO₂: {b.latest_vitals.spo2 ?? '—'}%</span>
                          <span>HR: {b.latest_vitals.heart_rate ?? '—'}</span>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
          </div>

          {/* Selected Patient Action Center */}
          {selectedBed?.patient_id ? (
            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-5">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <div>
                  <h3 className="font-bold text-sm text-slate-900 flex items-center gap-2">
                    <User size={16} className="text-blue-600" />
                    Bed {selectedBed.bed_number}: {selectedBed.patient_name}
                  </h3>
                  <p className="text-xs text-slate-400 font-mono">
                    ID: {selectedBed.patient_code} • Attending: {selectedBed.doctor_name || 'Assigned Physician'}
                  </p>
                </div>
                <button
                  onClick={() => navigate(`/patients/${selectedBed.patient_id}`)}
                  className="text-xs font-semibold text-blue-600 hover:text-blue-800"
                >
                  Open Full Patient 360 →
                </button>
              </div>

              {/* Quick Vitals Recording Form */}
              <div className="space-y-3">
                <h4 className="font-bold text-xs uppercase text-slate-500 flex items-center gap-1.5">
                  <Activity size={14} className="text-blue-600" />
                  Quick Vital Signs Telemetry Entry
                </h4>
                <form onSubmit={handleRecordVitals} className="grid grid-cols-2 md:grid-cols-6 gap-2.5 text-xs">
                  <div>
                    <label className="block text-[10px] font-bold text-slate-400 uppercase mb-0.5">HR (bpm)</label>
                    <input
                      type="number"
                      value={hr}
                      onChange={(e) => setHr(e.target.value)}
                      placeholder="80"
                      className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 font-mono text-xs focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-400 uppercase mb-0.5">SpO₂ (%)</label>
                    <input
                      type="number"
                      step="0.1"
                      value={spo2}
                      onChange={(e) => setSpo2(e.target.value)}
                      placeholder="98"
                      className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 font-mono text-xs focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-400 uppercase mb-0.5">Systolic BP</label>
                    <input
                      type="number"
                      value={bpSys}
                      onChange={(e) => setBpSys(e.target.value)}
                      placeholder="120"
                      className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 font-mono text-xs focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-400 uppercase mb-0.5">Diastolic BP</label>
                    <input
                      type="number"
                      value={bpDia}
                      onChange={(e) => setBpDia(e.target.value)}
                      placeholder="80"
                      className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 font-mono text-xs focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-400 uppercase mb-0.5">Temp (°F)</label>
                    <input
                      type="number"
                      step="0.1"
                      value={temp}
                      onChange={(e) => setTemp(e.target.value)}
                      placeholder="98.6"
                      className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 font-mono text-xs focus:outline-none"
                    />
                  </div>
                  <div className="flex items-end">
                    <button
                      type="submit"
                      disabled={submittingVitals}
                      className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-2 rounded-lg text-xs transition-colors"
                    >
                      {submittingVitals ? 'Saving...' : 'Record'}
                    </button>
                  </div>
                </form>
              </div>

              {/* Quick MAR Administration Form */}
              <div className="space-y-3 pt-3 border-t border-slate-100">
                <h4 className="font-bold text-xs uppercase text-slate-500 flex items-center gap-1.5">
                  <Pill size={14} className="text-emerald-600" />
                  Quick Medication Administration Record (MAR)
                </h4>
                <form onSubmit={handleRecordMAR} className="grid grid-cols-1 md:grid-cols-5 gap-2.5 text-xs">
                  <div>
                    <input
                      type="text"
                      required
                      value={medName}
                      onChange={(e) => setMedName(e.target.value)}
                      placeholder="Medicine name"
                      className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 focus:outline-none"
                    />
                  </div>
                  <div>
                    <input
                      type="text"
                      value={medDose}
                      onChange={(e) => setMedDose(e.target.value)}
                      placeholder="Dose"
                      className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 focus:outline-none"
                    />
                  </div>
                  <div>
                    <select
                      value={medRoute}
                      onChange={(e) => setMedRoute(e.target.value)}
                      className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 focus:outline-none"
                    >
                      <option value="ORAL">Oral</option>
                      <option value="IV">IV</option>
                      <option value="IM">IM</option>
                      <option value="SC">SC</option>
                      <option value="INHALATION">Inhalation</option>
                    </select>
                  </div>
                  <div>
                    <select
                      value={medStatus}
                      onChange={(e) => setMedStatus(e.target.value)}
                      className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 focus:outline-none"
                    >
                      <option value="ADMINISTERED">Administered (Given)</option>
                      <option value="MISSED">Flag as Missed</option>
                      <option value="HELD">Held by Nurse</option>
                    </select>
                  </div>
                  <div>
                    <button
                      type="submit"
                      disabled={submittingMAR}
                      className="w-full bg-emerald-600 hover:bg-emerald-700 text-white font-semibold py-2 rounded-lg text-xs transition-colors"
                    >
                      {submittingMAR ? 'Logging...' : 'Log to MAR'}
                    </button>
                  </div>
                </form>
              </div>
            </div>
          ) : (
            <div className="bg-white p-8 rounded-xl border border-slate-200 text-center text-slate-400 text-xs">
              Select an occupied bed from the board above to enter vitals or log medication.
            </div>
          )}
        </div>

        {/* Right Column (1/3): Shift Tasks Checklist & Handover */}
        <div className="space-y-6">
          {/* Shift Tasks Panel */}
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-sm text-slate-800 flex items-center gap-2">
                <CheckCircle2 size={16} className="text-purple-600" />
                Shift Operational Checklist
              </h3>
              <span className="text-[10px] bg-purple-50 text-purple-700 px-2 py-0.5 rounded font-bold">
                {tasks.length} Due
              </span>
            </div>

            {tasks.length === 0 ? (
              <p className="text-xs text-slate-400 italic">No operational tasks currently pending for this shift.</p>
            ) : (
              <div className="space-y-2 text-xs">
                {tasks.map((task: any, idx: number) => {
                  const isDone = completedTasks[idx]
                  return (
                    <div
                      key={idx}
                      onClick={() => setCompletedTasks((prev) => ({ ...prev, [idx]: !isDone }))}
                      className={clsx(
                        'p-3 rounded-xl border cursor-pointer transition-all flex items-start gap-3',
                        isDone
                          ? 'bg-slate-50 border-slate-200 opacity-60'
                          : 'bg-white border-amber-200 hover:bg-amber-50/50'
                      )}
                    >
                      <div
                        className={clsx(
                          'w-4 h-4 rounded border mt-0.5 flex items-center justify-center flex-shrink-0',
                          isDone ? 'bg-purple-600 border-purple-600 text-white' : 'border-slate-300'
                        )}
                      >
                        {isDone && <Check size={12} />}
                      </div>
                      <div className="space-y-0.5">
                        <span className="font-bold text-[10px] uppercase text-amber-700">{task.type.replace(/_/g, ' ')}</span>
                        <p className={clsx('text-xs text-slate-700', isDone && 'line-through')}>{task.description}</p>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>

          {/* Shift Handover Instructions Card */}
          <div className="bg-slate-900 text-white p-5 rounded-xl border border-slate-800 shadow-sm space-y-2 text-xs">
            <div className="flex items-center gap-2 font-bold text-teal-400">
              <Sparkles size={14} />
              Shift Handover Protocol
            </div>
            <p className="text-slate-300 leading-relaxed">
              Use Voice Copilot in dictation mode to summarize handover events for the incoming shift.
              Voice transcripts are automatically converted to structured Nursing Shift Notes and permanently linked
              to the patient audit trail.
            </p>
          </div>
        </div>
      </div>

      {/* Persistent Voice Copilot */}
      <VoiceCopilot
        patientId={selectedBed?.patient_id}
        patientName={selectedBed?.patient_name}
        role="nurse"
        onSaveNote={handleSaveVoiceNote}
      />
    </div>
  )
}
