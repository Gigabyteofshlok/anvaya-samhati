import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Heart,
  Pill,
  ShieldCheck,
  Stethoscope,
  TrendingUp,
  FileText,
  ScanLine,
  RefreshCw,
} from 'lucide-react'
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from 'recharts'
import clsx from 'clsx'

interface TreatmentProgressProps {
  patientId: string
}

export default function TreatmentProgressPanel({ patientId }: TreatmentProgressProps) {
  const [acknowledgingId, setAcknowledgingId] = useState<string | null>(null)

  // 1. Patient AI summary
  const summaryQ = useQuery({
    queryKey: ['treatment-progress-summary', patientId],
    queryFn: () => api.get(`/clinical-ai/patient-summary/${patientId}`).then((r) => r.data),
    refetchInterval: 30_000,
  })

  // 2. Vitals history
  const vitalsQ = useQuery({
    queryKey: ['treatment-progress-vitals', patientId],
    queryFn: async () => {
      try {
        const res = await api.get(`/clinical-ai/patient-vitals-history/${patientId}`, {
          params: { hours: 72 },
        })
        return res.data?.vitals || []
      } catch {
        const res = await api.get(`/patients/${patientId}/vitals`)
        return (res.data || []).map((v: any) => ({
          timestamp: v.timestamp,
          time_label: new Date(v.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          heart_rate: v.heart_rate,
          spo2: v.spo2,
          bp_systolic: v.bp_systolic,
          bp_diastolic: v.bp_diastolic,
          temperature: v.temperature,
        }))
      }
    },
  })

  // 3. Patient timeline
  const timelineQ = useQuery({
    queryKey: ['treatment-progress-timeline', patientId],
    queryFn: () => api.get(`/patients/${patientId}/timeline`).then((r) => r.data || []),
  })

  // 4. Clinical alerts
  const alertsQ = useQuery({
    queryKey: ['treatment-progress-alerts', patientId],
    queryFn: () => api.get(`/clinical-ai/patient-alerts/${patientId}`).then((r) => r.data || []),
  })

  const handleAcknowledge = async (alertId: string) => {
    setAcknowledgingId(alertId)
    try {
      await api.patch(`/clinical-ai/patient-alerts/${alertId}/acknowledge`)
      alertsQ.refetch()
    } catch {}
    setAcknowledgingId(null)
  }

  const summary = summaryQ.data
  const vitals = vitalsQ.data || []
  const timeline = timelineQ.data || []
  const alerts = alertsQ.data || []

  const hasCriticalAlert = alerts.some((a: any) => a.severity === 'CRITICAL')
  const hasHighAlert = alerts.some((a: any) => a.severity === 'HIGH')

  return (
    <div className="space-y-6">
      {/* Header Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 p-4 rounded-xl bg-slate-900 text-white shadow-sm border border-slate-800">
        <div>
          <div className="flex items-center gap-3">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <TrendingUp className="text-teal-400" size={20} />
              Treatment Progress Intelligence
            </h2>
            <span
              className={clsx(
                'text-xs px-2.5 py-0.5 rounded-full font-bold uppercase',
                hasCriticalAlert
                  ? 'bg-red-500/20 text-red-400 border border-red-500/30 animate-pulse'
                  : hasHighAlert
                  ? 'bg-amber-500/20 text-amber-400 border border-amber-500/30'
                  : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
              )}
            >
              {hasCriticalAlert ? 'Critical Attention' : hasHighAlert ? 'High Review' : 'Stable Monitoring'}
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Aggregated multi-source trajectory across vitals, lab trends, MAR, clinical events, and safety alerts.
          </p>
        </div>
        <button
          onClick={() => {
            summaryQ.refetch()
            vitalsQ.refetch()
            timelineQ.refetch()
            alertsQ.refetch()
          }}
          className="bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs px-3 py-1.5 rounded-lg border border-slate-700 flex items-center gap-1.5 self-start md:self-auto"
        >
          <RefreshCw size={13} className={clsx(summaryQ.isFetching && 'animate-spin')} />
          Refresh Trajectory
        </button>
      </div>

      {/* Trajectory Stat Grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="card p-4">
          <p className="text-xs font-semibold text-slate-400 uppercase">Admission Status</p>
          <p className="text-base font-bold text-slate-800 mt-1">
            {summary?.active_admission ? `${summary.active_admission.ward_name} · ${summary.active_admission.bed_number}` : 'Outpatient / Pending'}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {summary?.active_admission ? `Day ${summary.active_admission.days_admitted + 1} of stay` : 'No active inpatient bed'}
          </p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold text-slate-400 uppercase">Vitals (Last 24h)</p>
          <p className="text-base font-bold text-blue-600 mt-1">{summary?.vitals_last_24h_count ?? 0} Recorded</p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {summary?.latest_vitals?.spo2 ? `Latest SpO₂: ${summary.latest_vitals.spo2}%` : 'Awaiting latest vital'}
          </p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold text-slate-400 uppercase">Missed Doses Today</p>
          <p
            className={clsx(
              'text-base font-bold mt-1',
              (summary?.missed_doses_today ?? 0) > 0 ? 'text-red-600' : 'text-emerald-600'
            )}
          >
            {summary?.missed_doses_today ?? 0} Missed
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {summary?.current_medications?.length ?? 0} Active Prescriptions
          </p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold text-slate-400 uppercase">Active Safety Alerts</p>
          <p
            className={clsx(
              'text-base font-bold mt-1',
              alerts.length > 0 ? 'text-amber-600' : 'text-slate-600'
            )}
          >
            {alerts.length} Pending
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {summary?.pending_lab_orders_count ?? 0} Lab orders pending
          </p>
        </div>
      </div>

      {/* Active Alerts Banner if any */}
      {alerts.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider flex items-center gap-1.5">
            <AlertTriangle size={14} className="text-amber-600" />
            Active Clinical Safety Alerts
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {alerts.map((alert: any) => (
              <div
                key={alert.id}
                className={clsx(
                  'p-3.5 rounded-xl border flex items-start justify-between gap-3',
                  alert.severity === 'CRITICAL'
                    ? 'bg-red-50 border-red-200 text-red-900'
                    : alert.severity === 'HIGH'
                    ? 'bg-amber-50 border-amber-200 text-amber-900'
                    : 'bg-slate-50 border-slate-200 text-slate-800'
                )}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span
                      className={clsx(
                        'text-[10px] font-bold px-1.5 py-0.5 rounded uppercase',
                        alert.severity === 'CRITICAL'
                          ? 'bg-red-200 text-red-900'
                          : alert.severity === 'HIGH'
                          ? 'bg-amber-200 text-amber-900'
                          : 'bg-slate-200 text-slate-700'
                      )}
                    >
                      {alert.severity}
                    </span>
                    <span className="font-bold text-xs">{alert.title}</span>
                  </div>
                  <p className="text-xs mt-1 leading-snug">{alert.message}</p>
                  <p className="text-[10px] text-slate-500 mt-1">
                    {alert.created_at ? new Date(alert.created_at).toLocaleString('en-IN') : ''}
                  </p>
                </div>
                <button
                  onClick={() => handleAcknowledge(alert.id)}
                  disabled={acknowledgingId === alert.id}
                  className="text-xs bg-white hover:bg-slate-100 text-slate-700 px-2.5 py-1 rounded border border-slate-300 font-medium flex-shrink-0"
                >
                  {acknowledgingId === alert.id ? 'Saving...' : 'Acknowledge'}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Abnormal Indicators Banner */}
      {summary?.abnormal_vitals && summary.abnormal_vitals.length > 0 && (
        <div className="p-3.5 bg-amber-50 border border-amber-200 rounded-xl text-xs text-amber-900 space-y-1">
          <div className="font-bold flex items-center gap-1.5 text-amber-800">
            <AlertTriangle size={14} />
            Abnormal Vital Sign Indicators Detected
          </div>
          <ul className="list-disc list-inside space-y-0.5 text-amber-800">
            {summary.abnormal_vitals.map((flag: string, i: number) => (
              <li key={i}>{flag}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Vital Signs Trajectory Trend Chart */}
      <div className="card p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="font-bold text-sm text-slate-800 flex items-center gap-2">
              <Activity size={16} className="text-blue-600" />
              Vital Sign Trajectory (Last 72 Hours)
            </h3>
            <p className="text-xs text-slate-500">Heart rate and SpO₂ multi-parameter time series</p>
          </div>
        </div>

        {vitals.length === 0 ? (
          <div className="p-8 text-center text-slate-400 text-xs">
            No vitals recorded in this 72-hour observation window.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={vitals} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="time_label" tick={{ fontSize: 11 }} />
              <YAxis yAxisId="left" domain={[40, 160]} tick={{ fontSize: 11 }} />
              <YAxis yAxisId="right" orientation="right" domain={[85, 100]} tick={{ fontSize: 11 }} unit="%" />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Line
                yAxisId="left"
                type="monotone"
                dataKey="heart_rate"
                name="Heart Rate (bpm)"
                stroke="#ef4444"
                strokeWidth={2}
                dot={{ r: 3 }}
              />
              <Line
                yAxisId="right"
                type="monotone"
                dataKey="spo2"
                name="SpO₂ (%)"
                stroke="#0284c7"
                strokeWidth={2}
                dot={{ r: 3 }}
              />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>

      {/* Clinical Event Timeline */}
      <div className="card p-5 space-y-3">
        <h3 className="font-bold text-sm text-slate-800 flex items-center gap-2">
          <Clock size={16} className="text-purple-600" />
          Recent Clinical Events & Interventions
        </h3>

        {timeline.length === 0 ? (
          <div className="p-6 text-center text-slate-400 text-xs">No clinical events recorded for this patient.</div>
        ) : (
          <div className="space-y-3 border-l-2 border-slate-200 pl-4 py-1">
            {timeline.slice(0, 8).map((event: any) => {
              const Icon =
                event.event_type?.includes('VITAL') ? Heart :
                event.event_type?.includes('MEDICATION') ? Pill :
                event.event_type?.includes('LAB') ? Activity :
                event.event_type?.includes('NOTE') ? FileText :
                event.event_type?.includes('IMAGING') ? ScanLine :
                event.event_type?.includes('AI') ? Stethoscope :
                CheckCircle2

              return (
                <div key={event.id} className="relative group">
                  <div className="absolute -left-[23px] top-1 w-3.5 h-3.5 rounded-full bg-white border-2 border-blue-600 flex items-center justify-center" />
                  <div className="flex items-center gap-2 text-xs text-slate-400">
                    <Icon size={12} className="text-blue-600" />
                    <span>{new Date(event.timestamp).toLocaleString('en-IN')}</span>
                    <span className="text-slate-300">•</span>
                    <span className="font-semibold text-slate-600">{event.event_type?.replace(/_/g, ' ')}</span>
                  </div>
                  <p className="text-xs font-bold text-slate-800 mt-0.5">{event.title}</p>
                  {event.description && <p className="text-xs text-slate-600 mt-0.5">{event.description}</p>}
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Safety Notice */}
      <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl text-[11px] text-slate-500 flex items-center gap-2">
        <ShieldCheck size={14} className="text-teal-600 flex-shrink-0" />
        <span>
          <strong>Clinical Decision Support Protocol:</strong> Treatment trajectories are derived automatically from verified
          hospital database entries. Observational trajectories do not imply standalone causal diagnosis.
        </span>
      </div>
    </div>
  )
}
