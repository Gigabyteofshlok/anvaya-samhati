import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link2, ShieldCheck, AlertOctagon } from 'lucide-react'
import api from '../lib/api'
import ContractExplorer from '../components/ContractExplorer'

export default function BlockchainPage() {
  const [tamperResult, setTamperResult] = useState<any>(null)
  const [docEntityId, setDocEntityId] = useState('')
  const [docContent, setDocContent] = useState('')
  const [docVerifyResult, setDocVerifyResult] = useState<any>(null)

  const blocksQ = useQuery({
    queryKey: ['blockchain-blocks'],
    queryFn: () => api.get('/blockchain/blocks?limit=30').then((r) => r.data || []),
  })

  const verifyQ = useQuery({
    queryKey: ['blockchain-verify'],
    queryFn: () => api.get('/blockchain/verify').then((r) => r.data),
  })

  const runTamperDemo = async () => {
    const res = await api.post('/blockchain/tamper-demo')
    setTamperResult(res.data)
  }

  const verifyDoc = async () => {
    const res = await api.post('/blockchain/verify-document', {
      entity_type: 'CLINICAL_NOTE',
      entity_id: docEntityId,
      content_text: docContent,
    })
    setDocVerifyResult(res.data)
  }

  return (
    <div className="p-6 space-y-6"><ContractExplorer />
      <div>
        <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
          <Link2 className="text-indigo-600" /> Blockchain Integrity & Tamper Detection
        </h1>
        <p className="text-sm text-slate-500">PHI-free SHA-256 hash chain anchoring clinical notes, imaging, voice approvals, and consent events.</p>
      </div>

      <div className="bg-white p-4 rounded-xl border border-slate-200 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-2 text-sm">
          <ShieldCheck className="text-emerald-600" />
          <span>Chain Status: <strong>{verifyQ.data?.status || 'CHECKING'}</strong> ({verifyQ.data?.total_blocks ?? 0} blocks)</span>
        </div>
        <button onClick={runTamperDemo} className="bg-amber-600 hover:bg-amber-700 text-white px-4 py-2 rounded-lg text-xs font-medium flex items-center gap-1.5">
          <AlertOctagon size={14} /> Run Non-Destructive Tamper Detection Demo
        </button>
      </div>

      {tamperResult && (
        <div className="p-4 bg-amber-50 border border-amber-300 rounded-xl text-xs space-y-1">
          <div><strong>Result:</strong> {tamperResult.status} (Database Mutated: {String(tamperResult.database_mutated)})</div>
          {tamperResult.tampered_block_index && (
            <div>Caught 1-byte modification at Block #{tamperResult.tampered_block_index}: stored={tamperResult.stored_block_hash?.slice(0, 16)}... vs recomputed={tamperResult.recomputed_block_hash?.slice(0, 16)}...</div>
          )}
        </div>
      )}

      <div className="bg-white p-4 rounded-xl border border-slate-200 space-y-3">
        <h3 className="font-bold text-sm text-slate-800">Verify Off-Chain Document Hash</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
          <input value={docEntityId} onChange={(e) => setDocEntityId(e.target.value)} placeholder="Entity ID" className="border border-slate-300 rounded-lg px-3 py-1.5 text-xs" />
          <input value={docContent} onChange={(e) => setDocContent(e.target.value)} placeholder="Document content to verify" className="border border-slate-300 rounded-lg px-3 py-1.5 text-xs" />
          <button onClick={verifyDoc} className="bg-indigo-600 text-white rounded-lg px-3 py-1.5 text-xs font-medium">Verify Hash</button>
        </div>
        {docVerifyResult && <div className="text-xs font-mono text-slate-700">{JSON.stringify(docVerifyResult)}</div>}
      </div>

      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="bg-slate-50 border-b border-slate-200">
            <tr>
              <th className="p-3">Block #</th>
              <th className="p-3">Event Type</th>
              <th className="p-3">Entity</th>
              <th className="p-3">Payload Hash</th>
              <th className="p-3">Block Hash</th>
            </tr>
          </thead>
          <tbody>
            {(blocksQ.data || []).map((b: any) => (
              <tr key={b.id} className="border-b border-slate-100">
                <td className="p-3 font-mono font-bold">#{b.block_index}</td>
                <td className="p-3">{b.event_type}</td>
                <td className="p-3 font-mono">{b.entity_type}:{b.entity_id.slice(0, 8)}</td>
                <td className="p-3 font-mono text-slate-500">{b.payload_hash.slice(0, 16)}...</td>
                <td className="p-3 font-mono text-indigo-700">{b.block_hash.slice(0, 16)}...</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
