import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Brain, CheckCircle2, AlertTriangle, FileText, Sparkles } from 'lucide-react'
import api from '../lib/api'

export default function DoctorCopilotPage() {
  const [patientId, setPatientId] = useState('')
  const [generating, setGenerating] = useState(false)
  const [generated, setGenerated] = useState<any>(null)
  const [doctorNotes, setDoctorNotes] = useState('')
  const [accepted, setAccepted] = useState<string[]>([])
  const [notice, setNotice] = useState('')

  const patientsQ = useQuery({
    queryKey: ['copilot-patients'],
    queryFn: () => api.get('/patients?limit=50').then((r) => r.data || []),
  })

  const reviewsQ = useQuery({
    queryKey: ['copilot-reviews', patientId],
    queryFn: () => (patientId ? api.get(`/copilot/${patientId}/reviews`).then((r) => r.data || []) : Promise.resolve([])),
    enabled: !!patientId,
  })

  const handleGenerate = async () => {
    if (!patientId) return
    setGenerating(true)
    setNotice('')
    try {
      const res = await api.post(`/copilot/${patientId}/generate`)
      setGenerated(res.data)
      setAccepted((res.data.copilot_review?.abnormal_findings || []).map((f: any) => f.id))
      reviewsQ.refetch()
    } catch (err: any) {
      setNotice(err?.response?.data?.detail || 'Failed to generate copilot review.')
    } finally {
      setGenerating(false)
    }
  }

  const handleApprove = async () => {
    const revId = generated?.copilot_review?.id
    if (!revId) return
    try {
      const res = await api.patch(`/copilot/reviews/${revId}`, {
        accepted_items: accepted,
        rejected_items: [],
        doctor_notes: doctorNotes,
        status: 'APPROVED',
      })
      setNotice(`Copilot review approved & anchored at Blockchain Block #${res.data.blockchain_block?.block_index}`)
      reviewsQ.refetch()
    } catch (err: any) {
      setNotice(err?.response?.data?.detail || 'Failed to approve review.')
    }
  }

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
          <Brain className="text-blue-600" /> AI Doctor Copilot & Clinical Second Opinion
        </h1>
        <p className="text-sm text-slate-500">
          Multimodal patient intelligence, abnormal findings, ML suite, differential considerations, and physician-approved review.
        </p>
      </div>

      {notice && <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl text-sm text-emerald-800">{notice}</div>}

      <div className="bg-white p-4 rounded-xl border border-slate-200 flex flex-wrap items-center gap-3">
        <select
          value={patientId}
          onChange={(e) => setPatientId(e.target.value)}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm flex-1 max-w-md"
        >
          <option value="">Select patient...</option>
          {(patientsQ.data || []).map((p: any) => (
            <option key={p.id} value={p.id}>{p.full_name} ({p.patient_id})</option>
          ))}
        </select>
        <button
          onClick={handleGenerate}
          disabled={!patientId || generating}
          className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-1.5"
        >
          <Sparkles size={15} /> {generating ? 'Analyzing...' : 'Generate Multimodal Copilot & Second Opinion'}
        </button>
      </div>

      {generated && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4">
            <h2 className="font-bold text-slate-800 flex items-center gap-2">
              <FileText size={17} className="text-blue-600" /> Copilot Case Summary & Findings
            </h2>
            <p className="text-sm text-slate-700 bg-slate-50 p-3 rounded-lg">{generated.copilot_review.summary_text}</p>
            <div className="space-y-2">
              <div className="text-xs font-bold uppercase text-slate-500">Abnormal Findings (Check to Accept)</div>
              {(generated.copilot_review.abnormal_findings || []).map((f: any) => (
                <label key={f.id} className="flex items-start gap-2 p-2 border border-slate-200 rounded-lg text-xs cursor-pointer">
                  <input
                    type="checkbox"
                    checked={accepted.includes(f.id)}
                    onChange={(e) =>
                      setAccepted((prev) => (e.target.checked ? [...prev, f.id] : prev.filter((x) => x !== f.id)))
                    }
                  />
                  <span><strong>[{f.severity}]</strong> {f.finding} <span className="text-slate-400">({f.source})</span></span>
                </label>
              ))}
            </div>
            <textarea
              rows={3}
              value={doctorNotes}
              onChange={(e) => setDoctorNotes(e.target.value)}
              placeholder="Attending physician review notes..."
              className="w-full border border-slate-300 rounded-lg p-2.5 text-xs"
            />
            <button onClick={handleApprove} className="bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded-lg text-xs font-medium flex items-center gap-1.5">
              <CheckCircle2 size={14} /> Approve Copilot Review
            </button>
          </div>

          <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4">
            <h2 className="font-bold text-slate-800 flex items-center gap-2">
              <AlertTriangle size={17} className="text-amber-600" /> Advisory Second Opinion & ML Suite
            </h2>
            <div className="text-xs text-amber-800 bg-amber-50 p-2.5 rounded-lg border border-amber-200">
              {generated.second_opinion.uncertainty_notes} {generated.second_opinion.limitations}
            </div>
            <div>
              <div className="text-xs font-bold uppercase text-slate-500 mb-1">Missing Information</div>
              <ul className="list-disc pl-5 text-xs text-slate-700 space-y-0.5">
                {(generated.second_opinion.missing_information || []).map((m: string, i: number) => <li key={i}>{m}</li>)}
              </ul>
            </div>
            <div>
              <div className="text-xs font-bold uppercase text-slate-500 mb-1">Patient ML Predictions</div>
              <div className="space-y-1 text-xs">
                {Object.entries(generated.ml_suite || {}).map(([k, v]: [string, any]) => (
                  <div key={k} className="flex justify-between p-2 bg-slate-50 rounded border border-slate-100">
                    <span className="font-mono font-semibold">{k}</span>
                    <span>
                      {v.status === 'COMPLETED'
                        ? v.risk_category || `${v.prediction?.predicted_value} ${v.prediction?.unit || ''}`
                        : `${v.status} (${(v.missing_required_features || []).join(', ')})`}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {reviewsQ.data && reviewsQ.data.length > 0 && (
        <div className="bg-white p-5 rounded-xl border border-slate-200">
          <h3 className="font-bold text-sm text-slate-800 mb-3">Previous Copilot Reviews</h3>
          <div className="space-y-2 text-xs">
            {reviewsQ.data.map((r: any) => (
              <div key={r.id} className="p-3 bg-slate-50 rounded-lg border border-slate-200 flex justify-between">
                <span>{r.summary_text}</span>
                <span className="font-bold text-blue-700">{r.status}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
