import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ShieldAlert, RefreshCw, CheckCircle2 } from 'lucide-react'
import api from '../lib/api'

export default function ContradictionsPage() {
  const [patientId, setPatientId] = useState('')
  const [scanning, setScanning] = useState(false)

  const patientsQ = useQuery({
    queryKey: ['contradiction-patients'],
    queryFn: () => api.get('/patients?limit=50').then((r) => r.data || []),
  })

  const contradictionsQ = useQuery({
    queryKey: ['patient-contradictions', patientId],
    queryFn: () => (patientId ? api.get(`/contradictions/patient/${patientId}`).then((r) => r.data || []) : Promise.resolve([])),
    enabled: !!patientId,
  })

  const handleScan = async () => {
    if (!patientId) return
    setScanning(true)
    try {
      await api.post(`/contradictions/patient/${patientId}/scan`)
      contradictionsQ.refetch()
    } finally {
      setScanning(false)
    }
  }

  const handleResolve = async (id: string, status: 'ACKNOWLEDGED' | 'RESOLVED' | 'DISMISSED') => {
    await api.patch(`/contradictions/${id}/review`, { review_status: status, resolution_notes: `Marked ${status} by clinician.` })
    contradictionsQ.refetch()
  }

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
          <ShieldAlert className="text-amber-600" /> Clinical Contradiction & Safety Reconciliation
        </h1>
        <p className="text-sm text-slate-500">Detects allergy-medication conflicts, lab-drug hazards, unacknowledged abnormal labs, and chronology mismatches.</p>
      </div>

      <div className="bg-white p-4 rounded-xl border border-slate-200 flex flex-wrap items-center gap-3">
        <select value={patientId} onChange={(e) => setPatientId(e.target.value)} className="border border-slate-300 rounded-lg px-3 py-2 text-sm flex-1 max-w-md">
          <option value="">Select patient...</option>
          {(patientsQ.data || []).map((p: any) => (
            <option key={p.id} value={p.id}>{p.full_name} ({p.patient_id})</option>
          ))}
        </select>
        <button onClick={handleScan} disabled={!patientId || scanning} className="bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-1.5">
          <RefreshCw size={14} /> {scanning ? 'Scanning...' : 'Run Contradiction Scan'}
        </button>
      </div>

      <div className="space-y-3">
        {(contradictionsQ.data || []).map((c: any) => (
          <div key={c.id} className="bg-white p-4 rounded-xl border border-slate-200 space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold px-2 py-0.5 rounded bg-red-100 text-red-700">{c.severity}</span>
                <span className="font-bold text-slate-800 text-sm">{c.title}</span>
              </div>
              <span className="text-xs font-mono text-slate-500">{c.review_status}</span>
            </div>
            <p className="text-xs text-slate-700">{c.description}</p>
            <p className="text-[11px] text-slate-500">Sources: {(c.source_records || []).join(', ')}</p>
            {c.review_status === 'OPEN' && (
              <div className="flex gap-2 pt-1">
                <button onClick={() => handleResolve(c.id, 'RESOLVED')} className="text-xs bg-emerald-600 text-white px-3 py-1 rounded flex items-center gap-1">
                  <CheckCircle2 size={12} /> Resolve
                </button>
                <button onClick={() => handleResolve(c.id, 'ACKNOWLEDGED')} className="text-xs bg-slate-200 text-slate-700 px-3 py-1 rounded">
                  Acknowledge
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
