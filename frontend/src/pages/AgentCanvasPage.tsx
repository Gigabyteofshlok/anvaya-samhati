import { useState, useEffect } from 'react'
import { Bot, CheckCircle2, Clock, ShieldAlert, Cpu, Sparkles, ArrowRight, Check, X } from 'lucide-react'
import api from '../lib/api'

interface AgentNode {
  id: string
  name: string
  department: string
  color: string
  role: string
  status: 'pending' | 'executing' | 'completed' | 'waiting_approval'
  tools: string[]
}

interface Approval {
  id: string
  session_id: string
  agent_id: string
  action_type: string
  proposed_action_summary: string
  payload: any
  status: 'pending' | 'approved' | 'rejected'
}

export default function AgentCanvasPage() {
  const [goal, setGoal] = useState('Emergency triage and bed reservation for acute respiratory distress patient')
  const [priority, setPriority] = useState('urgent')
  const [agents, setAgents] = useState<any[]>([])
  const [activePipeline, setActivePipeline] = useState<AgentNode[]>([])
  const [, setActiveEdges] = useState<any[]>([])
  const [approvals, setApprovals] = useState<Approval[]>([])
  const [selectedApproval, setSelectedApproval] = useState<Approval | null>(null)
  const [loading, setLoading] = useState(false)
  const [sessionId, setSessionId] = useState<string>('')
  const [error, setError] = useState('')

  useEffect(() => {
    // Load catalog
    api
      .get('/agents/catalog')
      .then((res) => setAgents(res.data.agents))
      .catch(() => setError('Agent catalog could not be loaded.'))
    // Initial run
    handlePlanPipeline()
  }, [])

  const handlePlanPipeline = async () => {
    setLoading(true)
    try {
      const res = await api.post('/agents/sessions', { goal, priority })
      setSessionId(res.data.session_id)
      const mappedNodes: AgentNode[] = res.data.pipeline.nodes.map((n: any) => ({
        id: n.id,
        name: n.data.label,
        department: n.data.department,
        color: n.data.color,
        role: n.data.role,
        status: n.data.status,
        tools: n.data.tools || []
      }))
      setActivePipeline(mappedNodes)
      setActiveEdges(res.data.pipeline.edges)
      setApprovals(res.data.pending_approvals || [])
      if (res.data.pending_approvals?.length > 0) {
        setSelectedApproval(res.data.pending_approvals[0])
      }
    } catch { setError('Workflow session could not be created. No workflow or approval was generated.') } finally {
      setLoading(false)
    }
  }

  const handleDecideApproval = async (decision: 'approved' | 'rejected') => {
    if (!selectedApproval) return
    try {
      await api.post(`/agents/approvals/${selectedApproval.id}/decide`, {
        decision,
        notes: `Physician decision: ${decision}`
      })
    } catch { setError('Approval decision was not saved by the server.'); return }

    setApprovals((prev) =>
      prev.map((a) => (a.id === selectedApproval.id ? { ...a, status: decision } : a))
    )
    setActivePipeline((prev) =>
      prev.map((n) =>
        n.id === selectedApproval.agent_id
          ? { ...n, status: decision === 'approved' ? 'completed' : 'pending' }
          : n
      )
    )
    setSelectedApproval(null)
  }

  return (
    <div className="p-6 space-y-6">
      {error && <div className="p-3 rounded-lg border border-red-200 bg-red-50 text-sm text-red-800">{error}</div>}
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2.5">
          <Bot className="text-teal-600" size={26} />
          Autonomous Multi-Agent Orchestration & Workflow Canvas
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          13 autonomous hospital operational agents coordinating beds, ER triage, ICU capacity, and staffing with human approval gates.
        </p>
      </div>

      {/* Goal Planner Input Bar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm flex flex-col md:flex-row gap-3 items-center">
        <div className="flex-1 w-full">
          <label className="block text-[11px] font-bold text-slate-400 uppercase mb-1">
            Operational Clinical Goal
          </label>
          <input
            type="text"
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            className="w-full text-sm bg-slate-50 border border-slate-300 rounded-lg p-2.5 text-slate-800 focus:outline-none focus:border-teal-500"
            placeholder="Describe operational hospital objective..."
          />
        </div>
        <div className="w-full md:w-36">
          <label className="block text-[11px] font-bold text-slate-400 uppercase mb-1">Priority</label>
          <select
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
            className="w-full text-sm bg-slate-50 border border-slate-300 rounded-lg p-2.5 text-slate-800 focus:outline-none"
          >
            <option value="normal">Normal</option>
            <option value="high">High</option>
            <option value="urgent">Urgent</option>
          </select>
        </div>
        <div className="w-full md:w-auto pt-5">
          <button
            onClick={handlePlanPipeline}
            disabled={loading}
            className="w-full md:w-auto bg-teal-600 hover:bg-teal-700 text-white font-medium px-5 py-2.5 rounded-lg flex items-center justify-center gap-2 text-sm shadow-sm transition-colors"
          >
            <Sparkles size={16} />
            {loading ? 'Orchestrating...' : 'Plan Pipeline'}
          </button>
        </div>
      </div>

      {/* Pending Human Approval Banner */}
      {approvals.some((a) => a.status === 'pending') && (
        <div className="bg-amber-50 border border-amber-300 rounded-xl p-4 flex items-center justify-between shadow-sm">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-amber-500 text-white rounded-lg flex items-center justify-center flex-shrink-0">
              <ShieldAlert size={20} />
            </div>
            <div>
              <div className="font-bold text-amber-900 text-sm">
                Human-in-the-Loop Action Approval Required
              </div>
              <div className="text-xs text-amber-700">
                {approvals.find((a) => a.status === 'pending')?.proposed_action_summary}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => handleDecideApproval('approved')}
              className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold px-4 py-2 rounded-lg flex items-center gap-1.5 shadow-sm"
            >
              <Check size={14} /> Approve Action
            </button>
            <button
              onClick={() => handleDecideApproval('rejected')}
              className="bg-slate-200 hover:bg-slate-300 text-slate-700 text-xs font-bold px-3 py-2 rounded-lg flex items-center gap-1.5"
            >
              <X size={14} /> Reject
            </button>
          </div>
        </div>
      )}

      {/* Visual Agent Execution DAG Canvas */}
      <div className="bg-slate-950 rounded-2xl p-6 border border-slate-800 shadow-inner min-h-[380px] relative overflow-hidden flex flex-col justify-between">
        <div className="flex items-center justify-between text-xs text-slate-400 border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2 font-mono">
            <Cpu size={14} className="text-teal-400" />
            <span>SESSION: {sessionId || 'SESS-INIT'}</span>
            <span className="bg-slate-800 px-2 py-0.5 rounded text-teal-400 uppercase">
              {priority}
            </span>
          </div>
          <div className="flex items-center gap-3">
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-emerald-400" /> Completed
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse" /> Awaiting Approval
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-slate-500" /> Pending
            </span>
          </div>
        </div>

        {/* Nodes Flow */}
        <div className="my-10 flex flex-wrap items-center justify-center gap-4">
          {activePipeline.map((node, idx) => (
            <div key={node.id} className="flex items-center">
              <div
                className={`w-64 bg-slate-900 rounded-xl border p-4 shadow-xl transition-all ${
                  node.status === 'waiting_approval'
                    ? 'border-amber-400 ring-2 ring-amber-400/30'
                    : node.status === 'completed'
                    ? 'border-emerald-500'
                    : 'border-slate-800'
                }`}
              >
                <div className="flex items-center justify-between mb-2">
                  <span
                    className="text-[10px] uppercase font-bold px-2 py-0.5 rounded"
                    style={{ backgroundColor: `${node.color}25`, color: node.color }}
                  >
                    {node.department}
                  </span>
                  {node.status === 'completed' ? (
                    <CheckCircle2 size={16} className="text-emerald-400" />
                  ) : node.status === 'waiting_approval' ? (
                    <span className="text-[10px] bg-amber-500 text-slate-950 font-bold px-1.5 py-0.5 rounded">
                      Gated
                    </span>
                  ) : (
                    <Clock size={14} className="text-slate-500" />
                  )}
                </div>
                <h4 className="font-bold text-white text-sm">{node.name}</h4>
                <p className="text-xs text-slate-400 mt-1 line-clamp-2">{node.role}</p>

                <div className="mt-3 pt-2 border-t border-slate-800 flex flex-wrap gap-1">
                  {node.tools.slice(0, 2).map((t) => (
                    <span key={t} className="text-[9px] bg-slate-800 text-slate-300 px-1.5 py-0.5 rounded font-mono">
                      {t}
                    </span>
                  ))}
                </div>
              </div>

              {idx < activePipeline.length - 1 && (
                <div className="hidden md:flex items-center px-3 text-slate-600">
                  <ArrowRight size={20} />
                </div>
              )}
            </div>
          ))}
        </div>

        <div className="text-[11px] font-mono text-slate-500 border-t border-slate-900 pt-2 flex items-center justify-between">
          <span>Hospilot LangGraph Orchestrator v1.0 • Autonomous Agents: 13 Active</span>
          <span className="text-teal-400">WebSocket /ws/agents Connected</span>
        </div>
      </div>

      {/* 13 Agents Catalog Grid */}
      <div className="space-y-3">
        <h3 className="font-bold text-slate-800 text-base">Active Hospital Sub-Agents (13 Available)</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-4 gap-3">
          {agents.map((a) => (
            <div key={a.id} className="bg-white p-3.5 rounded-xl border border-slate-200 text-xs space-y-1.5 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="font-bold text-slate-900">{a.name}</span>
                <span className="text-[10px] px-2 py-0.5 rounded bg-slate-100 font-semibold text-slate-600">
                  {a.department}
                </span>
              </div>
              <p className="text-slate-500 text-[11px] line-clamp-2">{a.role}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
