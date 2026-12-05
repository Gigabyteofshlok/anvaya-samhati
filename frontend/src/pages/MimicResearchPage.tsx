import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Database, Download } from 'lucide-react'
import api from '../lib/api'

export default function MimicResearchPage() {
  const [importing, setImporting] = useState(false)
  const [selectedSubject, setSelectedSubject] = useState<number | null>(null)

  const summaryQ = useQuery({
    queryKey: ['mimic-summary'],
    queryFn: () => api.get('/mimic/summary').then((r) => r.data),
  })

  const patientsQ = useQuery({
    queryKey: ['mimic-patients'],
    queryFn: () => api.get('/mimic/patients?limit=30').then((r) => r.data || []),
  })

  const detailQ = useQuery({
    queryKey: ['mimic-detail', selectedSubject],
    queryFn: () => (selectedSubject ? api.get(`/mimic/patients/${selectedSubject}`).then((r) => r.data) : Promise.resolve(null)),
    enabled: !!selectedSubject,
  })

  const handleImport = async () => {
    setImporting(true)
    try {
      await api.post('/mimic/import')
      summaryQ.refetch()
      patientsQ.refetch()
    } finally {
      setImporting(false)
    }
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
            <Database className="text-teal-600" /> MIMIC-IV Demo 2.2 Research Cohort
          </h1>
          <p className="text-sm text-slate-500">Isolated research tables; never mixed with operational ANVAYA patients.</p>
        </div>
        <button onClick={handleImport} disabled={importing} className="bg-teal-600 hover:bg-teal-700 text-white px-4 py-2 rounded-lg text-xs font-medium flex items-center gap-1.5">
          <Download size={14} /> {importing ? 'Importing...' : 'Import MIMIC-IV Demo'}
        </button>
      </div>

      {summaryQ.data && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-xs">
          {Object.entries(summaryQ.data.counts || {}).map(([k, v]: [string, any]) => (
            <div key={k} className="bg-white p-4 rounded-xl border border-slate-200">
              <div className="text-slate-400 uppercase">{k.replace(/_/g, ' ')}</div>
              <div className="text-xl font-bold text-slate-800 mt-1">{v}</div>
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white p-4 rounded-xl border border-slate-200 space-y-2 max-h-[420px] overflow-y-auto">
          <h3 className="font-bold text-sm">Subjects</h3>
          {(patientsQ.data || []).map((p: any) => (
            <button
              key={p.subject_id}
              onClick={() => setSelectedSubject(p.subject_id)}
              className="w-full text-left p-2 rounded-lg border border-slate-100 hover:bg-slate-50 text-xs flex justify-between"
            >
              <span className="font-mono font-bold">subject_id: {p.subject_id}</span>
              <span>{p.gender} • {p.anchor_age}y</span>
            </button>
          ))}
        </div>

        <div className="lg:col-span-2 bg-white p-4 rounded-xl border border-slate-200 text-xs space-y-3">
          {detailQ.data ? (
            <>
              <h3 className="font-bold text-sm">Subject #{detailQ.data.patient.subject_id}</h3>
              <div><strong>Admissions:</strong> {detailQ.data.admissions.length} | <strong>Diagnoses:</strong> {detailQ.data.diagnoses.length} | <strong>Labs:</strong> {detailQ.data.labs.length}</div>
              <div className="space-y-1">
                {detailQ.data.diagnoses.slice(0, 8).map((d: any, i: number) => (
                  <div key={i} className="p-1.5 bg-slate-50 rounded">{d.icd_code} (v{d.icd_version}): {d.long_title}</div>
                ))}
              </div>
            </>
          ) : (
            <div className="text-slate-400 py-10 text-center">Select a MIMIC-IV subject to inspect isolated research records.</div>
          )}
        </div>
      </div>
    </div>
  )
}
