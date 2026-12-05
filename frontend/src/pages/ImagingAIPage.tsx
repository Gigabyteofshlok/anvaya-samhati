import { useState, useEffect } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import {
  ScanLine,
  Upload,
  AlertTriangle,
  Shield,
  Search,
  CheckCircle2,
  Cpu,
  Layers,
  Eye,
  FileText,
} from 'lucide-react'
import clsx from 'clsx'

interface ImagingStudy {
  id: string
  patient_id: string
  study_type: string
  body_region: string
  clinical_indication?: string
  file_name?: string
  file_size_bytes?: number
  mime_type?: string
  ai_analysis_status: string
  ai_findings?: any
  report_draft?: string
  radiologist_review?: string
  status: string
  ordered_by: string
  created_at?: string
}

export default function ImagingAIPage() {
  const [patientId, setPatientId] = useState<string>('')
  const [selectedStudy, setSelectedStudy] = useState<ImagingStudy | null>(null)
  const [studyType, setStudyType] = useState('XRAY')
  const [bodyRegion, setBodyRegion] = useState('Chest PA View')
  const [clinicalIndication, setClinicalIndication] = useState('Acute dyspnea, evaluate for consolidation or effusion')
  const [file, setFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)
  const [uploadNotice, setUploadNotice] = useState<string>('')
  const [dragging, setDragging] = useState(false)
  const analyze = useMutation({
    mutationFn: (studyId: string) => api.post(`/clinical-ai/patient-imaging/${studyId}/analyze`).then((r) => r.data),
    onSuccess: (data) => { setSelectedStudy((current) => current ? { ...current, ...data } : current); studiesQ.refetch() },
    onError: (err: any) => setUploadNotice(err?.response?.data?.detail || 'Chest X-ray inference failed.'),
  })

  // Fetch list of patients for convenient selector
  const patientsQ = useQuery({
    queryKey: ['imaging-patient-list'],
    queryFn: () => api.get('/patients').then((r) => r.data || []),
  })

  // Select first patient automatically when list loads
  useEffect(() => {
    if (patientsQ.data && patientsQ.data.length > 0 && !patientId) {
      setPatientId(patientsQ.data[0].id)
    }
  }, [patientsQ.data, patientId])

  // Fetch imaging studies for selected patient
  const studiesQ = useQuery({
    queryKey: ['patient-imaging-studies', patientId],
    queryFn: () =>
      patientId
        ? api.get(`/clinical-ai/patient-imaging/${patientId}`).then((r) => r.data || [])
        : Promise.resolve([]),
    enabled: !!patientId,
  })

  useEffect(() => {
    if (studiesQ.data && studiesQ.data.length > 0 && !selectedStudy) {
      setSelectedStudy(studiesQ.data[0])
    }
  }, [studiesQ.data, selectedStudy])

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files?.[0]
    if (selected) {
      setFile(selected)
      if (selected.type.startsWith('image/')) {
        setPreviewUrl(URL.createObjectURL(selected))
      } else {
        setPreviewUrl(null)
      }
    }
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const dropped = e.dataTransfer.files?.[0]
    if (dropped) {
      setFile(dropped)
      if (dropped.type.startsWith('image/')) {
        setPreviewUrl(URL.createObjectURL(dropped))
      } else {
        setPreviewUrl(null)
      }
    }
  }

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!file || !patientId) return

    setUploading(true)
    setUploadNotice('')
    try {
      const formData = new FormData()
      formData.append('file', file)
      formData.append('study_type', studyType)
      formData.append('body_region', bodyRegion)
      formData.append('clinical_indication', clinicalIndication)

      const res = await api.post(`/clinical-ai/patient-imaging/${patientId}/upload`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })

      setUploadNotice(`Study uploaded successfully: ${file.name}. Stored securely on hospital premise.`)
      setFile(null)
      setPreviewUrl(null)
      studiesQ.refetch()
      setSelectedStudy(res.data)
    } catch (err: any) {
      setUploadNotice(err?.response?.data?.detail || 'Failed to upload image.')
    } finally {
      setUploading(false)
    }
  }

  const studies: ImagingStudy[] = studiesQ.data || []

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2.5">
          <ScanLine className="text-blue-600" size={26} />
          Medical Imaging AI — Diagnostic Support Interface
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Chest X-ray, CT, and MRI image ingestion pipeline with prototype deep-learning classification boundaries and radiologist audit workflow.
        </p>
      </div>

      {/* Research Disclaimer Banner */}
      <div className="p-4 bg-amber-50 border border-amber-300 rounded-xl flex items-start gap-3 shadow-sm text-amber-900">
        <AlertTriangle size={20} className="text-amber-600 flex-shrink-0 mt-0.5" />
        <div className="text-xs space-y-1">
          <div className="font-bold text-sm text-amber-900">
            Clinical Safety & Diagnostic Disclaimer: Research Prototype Architecture
          </div>
          <p className="text-amber-800 leading-relaxed">
            Medical imaging deep-learning inference models (CheXNet, MONAI, nnU-Net) require calibrated institutional weights.
            This module implements the complete clinical ingestion, local storage, DICOM series indexing, and radiologist review
            workflow. Automated findings are labeled as decision support and never replace certified radiologist verification.
          </p>
        </div>
      </div>

      {uploadNotice && (
        <div className="p-4 bg-emerald-50 border border-emerald-300 rounded-xl text-emerald-800 text-sm flex items-center gap-2">
          <CheckCircle2 size={16} /> {uploadNotice}
        </div>
      )}

      {/* Patient Selector Bar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm flex flex-col md:flex-row items-center justify-between gap-4">
        <div className="flex items-center gap-3 w-full md:w-auto flex-1">
          <Search size={18} className="text-slate-400" />
          <label className="text-xs font-bold text-slate-500 uppercase">Target Patient:</label>
          <select
            value={patientId}
            onChange={(e) => {
              setPatientId(e.target.value)
              setSelectedStudy(null)
            }}
            className="input text-sm py-1.5 flex-1 max-w-md bg-slate-50 border border-slate-300 rounded-lg"
          >
            {(patientsQ.data || []).map((p: any) => (
              <option key={p.id} value={p.id}>
                {p.full_name || `${p.first_name} ${p.last_name}`} ({p.patient_id})
              </option>
            ))}
          </select>
        </div>
        <div className="text-xs text-slate-500 font-mono">
          Studies Cataloged: <strong className="text-blue-600">{studies.length}</strong>
        </div>
      </div>

      {/* Main Grid: Upload & Catalog (Left) + Viewer & Analysis (Right) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Upload Form & Study List */}
        <div className="space-y-6">
          {/* Upload New Study */}
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-4">
            <h3 className="font-bold text-slate-800 text-sm flex items-center gap-2">
              <Upload size={16} className="text-blue-600" />
              Upload Medical Study
            </h3>

            <form onSubmit={handleUpload} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-500 font-semibold mb-1 uppercase">Study Modality</label>
                <select
                  value={studyType}
                  onChange={(e) => setStudyType(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-slate-800 focus:outline-none"
                >
                  <option value="XRAY">Chest / Skeletal X-Ray (CR/DX)</option>
                  <option value="CT">Computed Tomography (CT)</option>
                  <option value="MRI">Magnetic Resonance Imaging (MRI)</option>
                  <option value="ULTRASOUND">Diagnostic Ultrasound (US)</option>
                </select>
              </div>

              <div>
                <label className="block text-slate-500 font-semibold mb-1 uppercase">Anatomical Region</label>
                <input
                  type="text"
                  value={bodyRegion}
                  onChange={(e) => setBodyRegion(e.target.value)}
                  placeholder="e.g. Chest PA, Brain Axial, Abdomen"
                  className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-slate-800 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-slate-500 font-semibold mb-1 uppercase">Clinical Indication</label>
                <textarea
                  rows={2}
                  value={clinicalIndication}
                  onChange={(e) => setClinicalIndication(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-slate-800 focus:outline-none"
                />
              </div>

              {/* Drag Drop Upload Box */}
              <div
                onDragOver={(e) => {
                  e.preventDefault()
                  setDragging(true)
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={handleDrop}
                className={clsx(
                  'border-2 border-dashed rounded-xl p-5 text-center cursor-pointer transition-colors',
                  dragging
                    ? 'border-blue-500 bg-blue-50'
                    : 'border-slate-300 bg-slate-50 hover:border-slate-400'
                )}
              >
                <input
                  type="file"
                  id="imageUploadInput"
                  accept=".jpg,.jpeg,.png,.dcm,image/*"
                  onChange={handleFileChange}
                  className="hidden"
                />
                <label htmlFor="imageUploadInput" className="cursor-pointer block">
                  <Upload size={24} className="mx-auto text-slate-400 mb-1.5" />
                  <p className="font-bold text-slate-700 text-xs">
                    {file ? file.name : 'Click to select or drag image file'}
                  </p>
                  <p className="text-[10px] text-slate-400 mt-0.5">PNG, JPEG, or DICOM (.dcm) up to 25MB</p>
                </label>
              </div>

              {/* Local File Preview if Image */}
              {previewUrl && (
                <div className="p-2 border border-slate-200 rounded-lg bg-slate-100 flex items-center justify-center max-h-40 overflow-hidden">
                  <img src={previewUrl} alt="Preview" className="max-h-36 object-contain rounded" />
                </div>
              )}

              <button
                type="submit"
                disabled={!file || uploading}
                className="w-full bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-medium py-2 rounded-lg text-xs transition-colors flex items-center justify-center gap-1.5 shadow-sm"
              >
                {uploading ? 'Processing Image...' : 'Upload & Queue for AI Pipeline'}
              </button>
            </form>
          </div>

          {/* Catalog of Patient Studies */}
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-3">
            <h3 className="font-bold text-slate-800 text-sm flex items-center gap-2">
              <Layers size={16} className="text-purple-600" />
              Patient Studies Catalog ({studies.length})
            </h3>

            {studies.length === 0 ? (
              <div className="p-6 text-center text-slate-400 text-xs">No imaging studies on file for this patient.</div>
            ) : (
              <div className="space-y-2">
                {studies.map((s) => (
                  <div
                    key={s.id}
                    onClick={() => setSelectedStudy(s)}
                    className={clsx(
                      'p-3 rounded-xl border cursor-pointer transition-all text-xs space-y-1',
                      selectedStudy?.id === s.id
                        ? 'border-blue-500 bg-blue-50/50 ring-1 ring-blue-500/20'
                        : 'border-slate-200 hover:bg-slate-50'
                    )}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">
                        {s.study_type} • {s.body_region}
                      </span>
                      <span
                        className={clsx(
                          'text-[10px] font-bold px-2 py-0.5 rounded',
                          s.ai_analysis_status === 'COMPLETED'
                            ? 'bg-emerald-100 text-emerald-700'
                            : s.ai_analysis_status === 'UNAVAILABLE'
                            ? 'bg-amber-100 text-amber-700'
                            : 'bg-slate-100 text-slate-600'
                        )}
                      >
                        {s.ai_analysis_status}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-500 truncate">{s.clinical_indication || 'No indication noted'}</p>
                    <div className="flex items-center justify-between text-[10px] text-slate-400 pt-1">
                      <span>{s.created_at ? new Date(s.created_at).toLocaleDateString() : ''}</span>
                      <span>By {s.ordered_by}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Column (2/3): Study Inspection & Preliminary Report */}
        <div className="lg:col-span-2 space-y-6">
          {selectedStudy ? (
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6">
              {/* Study Header */}
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-slate-100 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs bg-blue-100 text-blue-700 px-2.5 py-0.5 rounded-full font-bold">
                      {selectedStudy.study_type}
                    </span>
                    <h2 className="text-lg font-bold text-slate-800">{selectedStudy.body_region}</h2>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Indication: {selectedStudy.clinical_indication || 'Standard diagnostic evaluation'}
                  </p>
                </div>
                <div className="text-right text-xs text-slate-400">
                  <div>Study ID: <span className="font-mono text-slate-700">{selectedStudy.id.slice(0, 8)}...</span></div>
                  <div>Status: <strong className="text-slate-800">{selectedStudy.status}</strong></div>
                </div>
              </div>

              {/* Diagnostic Viewer Frame */}
              <div className="bg-slate-950 rounded-2xl p-6 border border-slate-800 min-h-[300px] flex flex-col items-center justify-center text-center space-y-3 relative overflow-hidden">
                <div className="absolute top-3 left-3 text-[10px] font-mono text-slate-400 flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-emerald-400" />
                  <span>LOCAL DICOM VAULT • ON-PREMISE ENCRYPTION</span>
                </div>

                <ScanLine size={48} className="text-blue-400 opacity-60" />
                <div className="space-y-1">
                  <p className="text-sm font-bold text-white">
                    {selectedStudy.file_name || 'Medical Imaging Study Frame'}
                  </p>
                  <p className="text-xs text-slate-400 font-mono">
                    {selectedStudy.file_size_bytes
                      ? `${round(selectedStudy.file_size_bytes / 1024, 1)} KB • Stored in uploads/imaging/${selectedStudy.patient_id}`
                      : 'PACS Storage Archive'}
                  </p>
                </div>

                <div className="flex items-center gap-2 pt-2">
                  <button className="bg-slate-800 hover:bg-slate-700 text-white text-xs px-3 py-1.5 rounded-lg border border-slate-700 flex items-center gap-1.5 transition-colors">
                    <Eye size={13} /> View High-Res DICOM
                  </button>
                  <button className="bg-slate-800 hover:bg-slate-700 text-white text-xs px-3 py-1.5 rounded-lg border border-slate-700 flex items-center gap-1.5 transition-colors">
                    <Layers size={13} /> AI Heatmap Overlay
                  </button>
                </div>
              </div>

              {/* AI Analysis Findings Panel */}
              <div className="p-4 rounded-xl border border-amber-200 bg-amber-50 space-y-2">
                <div className="flex items-center justify-between">
                  <h4 className="font-bold text-xs uppercase text-amber-900 flex items-center gap-1.5">
                    <Cpu size={14} className="text-amber-600" />
                    AI Deep-Learning Inference Findings
                  </h4>
                  <span className="text-[10px] font-mono font-bold bg-amber-200 text-amber-800 px-2 py-0.5 rounded">
                    {selectedStudy.ai_analysis_status}
                  </span>
                </div>
                <p className="text-xs text-amber-800 leading-relaxed">
                  {selectedStudy.ai_findings?.message ||
                    'Model inference requires institutional weights mounting. Diagnostic review assigned to radiologist.'}
                </p>
                {selectedStudy.study_type === 'XRAY' && ['image/jpeg', 'image/png'].includes((selectedStudy as any).mime_type) && selectedStudy.ai_analysis_status !== 'COMPLETED' && (
                  <button onClick={() => analyze.mutate(selectedStudy.id)} disabled={analyze.isPending} className="bg-blue-600 disabled:opacity-50 text-white text-xs font-semibold px-3 py-1.5 rounded-lg">
                    {analyze.isPending ? 'Running research model…' : 'Run ChestMNIST research inference'}
                  </button>
                )}
                {(selectedStudy.ai_findings?.labels?.length > 0 || selectedStudy.ai_findings?.probabilities) && <div className="grid grid-cols-2 gap-1 border-t border-amber-200 pt-2 text-[11px]">
                  {selectedStudy.ai_findings?.labels?.map((item:any) => <div key={item.label}>{item.label}: <strong>{(item.probability * 100).toFixed(1)}%</strong></div>)}
                  {!selectedStudy.ai_findings?.labels && Object.entries(selectedStudy.ai_findings?.probabilities || {}).map(([label, probability]) => <div key={label}>{label}: <strong>{(Number(probability) * 100).toFixed(1)}%</strong></div>)}
                </div>}
                <div className="text-[11px] text-amber-700 italic border-t border-amber-200 pt-1.5">
                  {selectedStudy.ai_findings?.disclaimer ||
                    'Research prototype. Model architecture: DenseNet121-CheXNet baseline.'}
                </div>
              </div>

              {/* Preliminary Radiology Report Draft */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="font-bold text-sm text-slate-800 flex items-center gap-2">
                    <FileText size={16} className="text-slate-600" />
                    Preliminary Radiology Report Draft
                  </h4>
                  <span className="text-xs text-slate-400">Attending Radiologist Queue</span>
                </div>

                <textarea
                  rows={5}
                  defaultValue={selectedStudy.report_draft || ''}
                  className="w-full bg-slate-50 border border-slate-300 rounded-xl p-3 font-mono text-xs text-slate-800 focus:outline-none focus:border-blue-500 leading-relaxed"
                />

                <div className="flex items-center justify-between pt-1">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500">
                    <Shield size={14} className="text-teal-600" />
                    <span>Requires certified electronic clinician signature</span>
                  </div>
                  <button
                    disabled
                    title="Radiologist signature required"
                    className="bg-slate-200 text-slate-500 cursor-not-allowed text-xs font-semibold px-4 py-2 rounded-lg"
                  >
                    Sign & Finalize Report
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-slate-400 space-y-2">
              <ScanLine size={36} className="mx-auto text-slate-300" />
              <p className="text-sm font-medium">Select an imaging study from the catalog to inspect findings.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function round(val: number, decimals: number): number {
  const factor = Math.pow(10, decimals)
  return Math.round(val * factor) / factor
}
