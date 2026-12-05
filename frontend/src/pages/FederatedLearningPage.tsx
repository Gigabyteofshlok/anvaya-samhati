import { useState, useEffect } from 'react'
import { Network, ShieldCheck, Activity, Database, Play, RefreshCw, Lock, Cpu } from 'lucide-react'
import api from '../lib/api'

interface Study {
  study_id: string
  name: string
  disease_area: string
  rounds_completed: number
  target_rounds: number
  current_global_auc: number
  participating_hospitals: number
  status: string
}

interface RoundHistory {
  round: number
  auc: number
  loss: number
  gradient_hash: string
  timestamp: string
}

interface NodeStatus {
  node_id: string
  consortium: string
  protocol: string
  patient_data_leaves_premise: boolean
  differential_privacy: {
    enabled: boolean
    epsilon: number
    delta: number
    mechanism: string
  }
  secure_aggregation: string
  active_studies: Study[]
  round_history: RoundHistory[]
}

export default function FederatedLearningPage() {
  const [nodeStatus, setNodeStatus] = useState<NodeStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [trainingStudyId, setTrainingStudyId] = useState<string | null>(null)
  const [trainingResult, setTrainingResult] = useState<any>(null)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    fetchNodeStatus()
  }, [])

  const fetchNodeStatus = async () => {
    setLoading(true)
    try {
      const res = await api.get('/federated/node/status')
      setNodeStatus(res.data)
    } catch {
      setNodeStatus(null)
      setError('Federated node status could not be loaded. No study or training data is shown.')
    } finally {
      setLoading(false)
    }
  }

  const handleTrainingRound = async (studyId: string) => {
    setTrainingStudyId(studyId)
    setTrainingResult(null)
    try {
      const res = await api.post(`/federated/studies/${studyId}/train-round`)
      setTrainingResult(res.data)
      setNotice(`Training round completed: AUC ${res.data.global_auc?.toFixed(3)} | Loss ${res.data.loss?.toFixed(3)}`)
      fetchNodeStatus()
    } catch {
      setError('Training round was not completed by the server; no result was recorded.')
    }
    setTimeout(() => setNotice(''), 6000)
    setTrainingStudyId(null)
  }

  if (loading) {
    return (
      <div className="p-6 flex items-center justify-center min-h-[400px]">
        <div className="text-center space-y-3">
          <Network size={36} className="mx-auto text-blue-500 animate-pulse" />
          <p className="text-sm text-slate-500">Connecting to Federated Node...</p>
        </div>
      </div>
    )
  }

  if (!nodeStatus) return <div className="p-6 text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl">{error || 'Federated node status is unavailable.'}</div>
  const node = nodeStatus

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2.5">
          <Network className="text-indigo-600" size={26} />
          Federated Learning Node — Privacy-Preserving AI
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Hospital-local gradient computation with Differential Privacy and SecAgg+ — patient data never leaves the premise.
        </p>
      </div>

      {notice && (
        <div className="p-4 bg-emerald-50 border border-emerald-300 rounded-xl text-emerald-800 text-sm flex items-center gap-2">
          <ShieldCheck size={16} />
          {notice}
        </div>
      )}
      {error && <div className="p-4 bg-red-50 border border-red-300 rounded-xl text-red-800 text-sm">{error}</div>}

      {/* Node Identity + Privacy Boundary */}
      <div className="bg-slate-900 text-white p-5 rounded-2xl border border-slate-800 shadow-md grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="space-y-1">
          <div className="text-xs text-slate-400 uppercase font-semibold">Node Identity</div>
          <div className="font-bold text-white font-mono">{node.node_id}</div>
          <div className="text-xs text-slate-400">{node.consortium}</div>
          <div className="text-xs text-slate-400">Protocol: {node.protocol}</div>
        </div>
        <div className="space-y-2">
          <div className="text-xs text-slate-400 uppercase font-semibold">Differential Privacy</div>
          <div className="flex items-center gap-2">
            <span className={`text-xs font-bold px-2 py-0.5 rounded ${node.differential_privacy.enabled ? 'bg-emerald-500/20 text-emerald-400' : 'bg-red-500/20 text-red-400'}`}>
              {node.differential_privacy.enabled ? '✓ ENABLED' : '✗ DISABLED'}
            </span>
          </div>
          <div className="text-xs text-slate-300 font-mono space-y-0.5">
            <div>ε (epsilon): <span className="text-teal-400">{node.differential_privacy.epsilon}</span></div>
            <div>δ (delta): <span className="text-teal-400">{node.differential_privacy.delta}</span></div>
            <div>Mechanism: <span className="text-teal-400">{node.differential_privacy.mechanism}</span></div>
          </div>
        </div>
        <div className="space-y-2">
          <div className="text-xs text-slate-400 uppercase font-semibold">Privacy Guarantees</div>
          <div className="space-y-1.5 text-xs font-mono">
            <div className="flex items-center gap-2 text-emerald-400">
              <Lock size={12} />
              Patient data leaves premise: <strong className="text-red-400 ml-1">{node.patient_data_leaves_premise ? 'YES' : 'NEVER'}</strong>
            </div>
            <div className="flex items-center gap-2 text-emerald-400">
              <ShieldCheck size={12} />
              Secure Aggregation: {node.secure_aggregation}
            </div>
            <div className="flex items-center gap-2 text-slate-400">
              <Cpu size={12} />
              Only noise-masked gradients shared
            </div>
          </div>
        </div>
      </div>

      {/* Active Studies */}
      <div className="space-y-3">
        <h3 className="font-bold text-slate-800 text-base flex items-center gap-2">
          <Database size={18} className="text-indigo-600" />
          Active Federated Studies
        </h3>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {node.active_studies.map((study) => {
            const progress = Math.round((study.rounds_completed / study.target_rounds) * 100)
            const isTraining = trainingStudyId === study.study_id
            return (
              <div key={study.study_id} className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h4 className="font-bold text-slate-900">{study.name}</h4>
                    <p className="text-xs text-slate-500 mt-0.5">{study.disease_area}</p>
                    <p className="text-xs text-slate-400 font-mono mt-1">{study.study_id}</p>
                  </div>
                  <span className={`text-xs px-2 py-0.5 rounded-full font-bold border ${study.status === 'active' ? 'bg-emerald-50 text-emerald-700 border-emerald-200' : 'bg-slate-100 text-slate-600 border-slate-200'}`}>
                    {study.status.toUpperCase()}
                  </span>
                </div>

                {/* Progress Bar */}
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-500">Training Progress</span>
                    <span className="font-bold text-slate-800">{study.rounds_completed} / {study.target_rounds} rounds ({progress}%)</span>
                  </div>
                  <div className="w-full bg-slate-100 rounded-full h-2.5">
                    <div
                      className="bg-indigo-600 h-2.5 rounded-full transition-all duration-500"
                      style={{ width: `${progress}%` }}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="bg-indigo-50 rounded-lg p-2.5">
                    <div className="text-slate-500 font-semibold">Global AUC</div>
                    <div className="text-indigo-700 font-bold text-lg mt-0.5">{study.current_global_auc.toFixed(3)}</div>
                  </div>
                  <div className="bg-slate-50 rounded-lg p-2.5">
                    <div className="text-slate-500 font-semibold">Hospitals</div>
                    <div className="text-slate-800 font-bold text-lg mt-0.5">{study.participating_hospitals}</div>
                  </div>
                </div>

                <button
                  onClick={() => handleTrainingRound(study.study_id)}
                  disabled={isTraining}
                  className="w-full bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white font-medium py-2.5 rounded-lg flex items-center justify-center gap-2 text-sm transition-colors shadow-sm"
                >
                  {isTraining ? (
                    <><RefreshCw size={15} className="animate-spin" /> Computing Gradients...</>
                  ) : (
                    <><Play size={15} /> Execute Training Round</>
                  )}
                </button>
              </div>
            )
          })}
        </div>
      </div>

      {/* Training Result */}
      {trainingResult && (
        <div className="bg-slate-950 rounded-2xl border border-slate-800 p-5 font-mono text-xs space-y-2">
          <div className="text-teal-400 font-bold text-[11px] uppercase">Training Round Result (200 OK)</div>
          <div className="text-slate-200">Study: <span className="text-indigo-400">{trainingResult.study_id}</span></div>
          <div className="text-slate-200">Round: <span className="text-teal-400">#{trainingResult.round}</span></div>
          <div className="text-slate-200">Global AUC: <span className="text-emerald-400 font-bold">{trainingResult.global_auc?.toFixed(3)}</span></div>
          <div className="text-slate-200">Loss: <span className="text-amber-400">{trainingResult.loss?.toFixed(3)}</span></div>
          <div className="text-slate-200">Gradient Hash: <span className="text-blue-400">{trainingResult.gradient_hash}</span></div>
          <div className="text-slate-200">DP Applied: <span className="text-emerald-400">{trainingResult.differential_privacy_applied ? 'YES (ε=1.0, δ=1e-5)' : 'NO'}</span></div>
          <div className="text-slate-200">Noise Multiplier: <span className="text-slate-400">{trainingResult.noise_multiplier}</span></div>
          <div className="text-slate-500 text-[10px] mt-1">{trainingResult.timestamp}</div>
        </div>
      )}

      {/* Round History */}
      {node.round_history && node.round_history.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-100 flex items-center justify-between">
            <h3 className="font-bold text-slate-800 text-sm flex items-center gap-2">
              <Activity size={16} className="text-indigo-600" />
              Round History (Recent)
            </h3>
            <button onClick={fetchNodeStatus} className="text-xs text-slate-500 hover:text-slate-700 flex items-center gap-1">
              <RefreshCw size={12} /> Refresh
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500 uppercase tracking-wider">
                <tr>
                  <th className="py-3 px-4">Round</th>
                  <th className="py-3 px-4">Global AUC</th>
                  <th className="py-3 px-4">Loss</th>
                  <th className="py-3 px-4">Gradient Hash</th>
                  <th className="py-3 px-4">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-mono text-xs">
                {node.round_history.map((r) => (
                  <tr key={r.round} className="hover:bg-slate-50">
                    <td className="py-3 px-4 font-bold text-slate-900">#{r.round}</td>
                    <td className="py-3 px-4 text-indigo-700 font-bold">{r.auc.toFixed(3)}</td>
                    <td className="py-3 px-4 text-amber-700">{r.loss.toFixed(3)}</td>
                    <td className="py-3 px-4 text-blue-600">{r.gradient_hash.slice(0, 18)}...</td>
                    <td className="py-3 px-4 text-slate-500">{new Date(r.timestamp).toLocaleString('en-IN')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Footer note */}
      <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 text-xs text-blue-700 flex items-start gap-2">
        <ShieldCheck size={16} className="flex-shrink-0 mt-0.5" />
        <div>
          <strong>FLIP Architecture — Federated Learning with Privacy:</strong> This node participates in multi-hospital AI training where only differentially-private noise-masked gradients are shared via SecAgg+ protocol. Raw patient data never leaves the hospital premise. Compliant with DPDP Act 2023 and IT (Amendment) Rules.
        </div>
      </div>
    </div>
  )
}
