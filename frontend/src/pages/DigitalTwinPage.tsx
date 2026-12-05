import { useState, useEffect } from 'react'
import { Activity, Play, RotateCcw, Sliders } from 'lucide-react'
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts'
import api from '../lib/api'

export default function DigitalTwinPage() {
  const [days] = useState(14)
  const [arrivals, setArrivals] = useState(80)
  const [erBeds, setErBeds] = useState(15)
  const [icuBeds, setIcuBeds] = useState(16)
  const [wardBeds, setWardBeds] = useState(70)
  const [pctCritical, setPctCritical] = useState(5)

  const [simData, setSimData] = useState<any>(null)
  const [forecast, setForecast] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const [activeScenario, setActiveScenario] = useState('baseline')
  const [error, setError] = useState('')

  useEffect(() => {
    runSimulation()
  }, [])

  const runSimulation = async () => {
    setLoading(true)
    try {
      const [simRes, fcastRes] = await Promise.all([
        api.post('/simulation/run', {
          sim_days: days,
          arrivals_per_day: arrivals,
          er_beds: erBeds,
          icu_beds: icuBeds,
          ward_beds: wardBeds,
          doctors: 4,
          pct_critical: pctCritical / 100,
          pct_moderate: 0.25,
          seed: 42
        }),
        api.get('/simulation/forecast', {
          params: {
            arrivals,
            er_beds: erBeds,
            icu_beds: icuBeds,
            ward_beds: wardBeds,
            pct_critical: pctCritical / 100
          }
        })
      ])
      setSimData(simRes.data)
      setForecast(fcastRes.data)
    } catch { setSimData(null); setForecast(null); setError('Simulation failed on the server; no forecast is displayed.') } finally {
      setLoading(false)
    }
  }

  const applyScenario = (type: string) => {
    setActiveScenario(type)
    if (type === 'baseline') {
      setArrivals(80)
      setErBeds(15)
      setIcuBeds(16)
      setWardBeds(70)
      setPctCritical(5)
    } else if (type === 'surge') {
      setArrivals(115)
      setErBeds(15)
      setIcuBeds(16)
      setWardBeds(70)
      setPctCritical(9)
    } else if (type === 'epidemic') {
      setArrivals(145)
      setErBeds(18)
      setIcuBeds(18)
      setWardBeds(80)
      setPctCritical(15)
    }
  }

  // Format Recharts data
  const chartData = simData?.timeline
    ? simData.timeline.days.map((d: number, i: number) => ({
        day: `Day ${d}`,
        ICU: simData.timeline.icu_occupied[i] || 0,
        ER: simData.timeline.er_occupied[i] || 0,
        Ward: simData.timeline.ward_occupied[i] || 0
      }))
    : []

  const icuPeak = forecast?.predicted_peak_icu
  const saturationPct = icuPeak === undefined ? undefined : Math.round((icuPeak / icuBeds) * 100)

  return (
    <div className="p-6 space-y-6">
      {error && <div className="p-3 rounded-lg border border-red-200 bg-red-50 text-sm text-red-800">{error}</div>}
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2.5">
            <Activity className="text-purple-600" size={26} />
            Hospital Digital Twin & Capacity Command Center
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            SimPy discrete-event patient flow simulation, ER boarding cascades, and 24-hr peak ICU load predictive analytics.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={runSimulation}
            disabled={loading}
            className="bg-purple-600 hover:bg-purple-700 text-white font-medium px-4 py-2 rounded-lg flex items-center gap-2 shadow-sm text-sm transition-colors"
          >
            <Play size={15} />
            {loading ? 'Simulating...' : 'Run Simulation'}
          </button>
        </div>
      </div>

      {/* KPI Highlight Strip */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
          <div className="text-xs font-semibold text-slate-400 uppercase">24-hr Peak ICU Forecast</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-purple-600">{icuPeak ?? '—'} beds</span>
            <span className="text-xs text-slate-500">/ {icuBeds} capacity</span>
          </div>
          <div className="mt-2 text-[11px] text-slate-500">
            Uncertainty (p10–p90): {forecast?.uncertainty_intervals?.p10 ?? '—'} –{' '}
            {forecast?.uncertainty_intervals?.p90 ?? '—'} beds
          </div>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
          <div className="text-xs font-semibold text-slate-400 uppercase">ICU Saturation Risk</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span
              className={`text-2xl font-bold ${
                saturationPct !== undefined && saturationPct >= 95 ? 'text-red-600' : saturationPct !== undefined && saturationPct >= 80 ? 'text-amber-500' : 'text-slate-400'
              }`}
            >
              {saturationPct === undefined ? '—' : `${saturationPct}%`}
            </span>
            {saturationPct !== undefined && saturationPct >= 95 && (
              <span className="text-xs bg-red-100 text-red-700 px-2 py-0.5 rounded font-bold">CRITICAL</span>
            )}
          </div>
          <div className="mt-2 text-[11px] text-slate-500">
            {saturationPct === undefined ? 'Awaiting a completed simulation' : saturationPct >= 90 ? 'High probability of ER boarding cascade' : 'Capacity buffer intact'}
          </div>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
          <div className="text-xs font-semibold text-slate-400 uppercase">Median ER Boarding Wait</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-slate-800">
              {simData?.summary?.median_er_wait_minutes ?? '—'} mins
            </span>
          </div>
          <div className="mt-2 text-[11px] text-slate-500">Triage-to-bed handover time</div>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
          <div className="text-xs font-semibold text-slate-400 uppercase">Simulated Throughput</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-blue-600">
              {simData?.summary?.patients_treated ?? '—'}
            </span>
            <span className="text-xs text-slate-400">patients treated</span>
          </div>
          <div className="mt-2 text-[11px] text-slate-500">Across {days}-day horizon</div>
        </div>
      </div>

      {/* Main Simulation Chart & Sliders Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Trajectory Chart */}
        <div className="lg:col-span-2 bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-slate-800 text-base">Occupancy Trajectories (SimPy Multi-Unit Model)</h3>
            <div className="flex items-center gap-3 text-xs">
              <span className="flex items-center gap-1.5 text-purple-600 font-medium">
                <span className="w-2.5 h-2.5 bg-purple-600 rounded-full" /> ICU
              </span>
              <span className="flex items-center gap-1.5 text-blue-500 font-medium">
                <span className="w-2.5 h-2.5 bg-blue-500 rounded-full" /> ER
              </span>
              <span className="flex items-center gap-1.5 text-emerald-600 font-medium">
                <span className="w-2.5 h-2.5 bg-emerald-600 rounded-full" /> General Ward
              </span>
            </div>
          </div>

          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="day" stroke="#94a3b8" fontSize={11} tickLine={false} />
                <YAxis stroke="#94a3b8" fontSize={11} tickLine={false} />
                <Tooltip contentStyle={{ backgroundColor: '#1e293b', color: '#fff', borderRadius: '8px', fontSize: '12px' }} />
                <Area type="monotone" dataKey="ICU" stroke="#8b5cf6" fill="#8b5cf6" fillOpacity={0.2} />
                <Area type="monotone" dataKey="ER" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.15} />
                <Area type="monotone" dataKey="Ward" stroke="#10b981" fill="#10b981" fillOpacity={0.1} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* What-If Scenario Sliders */}
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h3 className="font-bold text-slate-800 text-base flex items-center gap-2">
              <Sliders size={18} className="text-purple-600" />
              What-If Sliders
            </h3>
            <button
              onClick={() => applyScenario('baseline')}
              className="text-xs text-slate-400 hover:text-slate-600 flex items-center gap-1"
            >
              <RotateCcw size={12} /> Reset
            </button>
          </div>

          {/* Scenario Buttons */}
          <div className="flex gap-2">
            <button
              onClick={() => applyScenario('baseline')}
              className={`flex-1 py-1.5 text-xs rounded-lg font-medium transition-colors ${
                activeScenario === 'baseline' ? 'bg-purple-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              Baseline
            </button>
            <button
              onClick={() => applyScenario('surge')}
              className={`flex-1 py-1.5 text-xs rounded-lg font-medium transition-colors ${
                activeScenario === 'surge' ? 'bg-purple-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              Flu Surge
            </button>
            <button
              onClick={() => applyScenario('epidemic')}
              className={`flex-1 py-1.5 text-xs rounded-lg font-medium transition-colors ${
                activeScenario === 'epidemic' ? 'bg-purple-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              Epidemic
            </button>
          </div>

          <div className="space-y-4 text-xs">
            <div>
              <div className="flex justify-between text-slate-700 font-semibold mb-1">
                <span>Arrivals / Day</span>
                <span className="text-purple-600">{arrivals} patients</span>
              </div>
              <input
                type="range"
                min="40"
                max="200"
                value={arrivals}
                onChange={(e) => setArrivals(+e.target.value)}
                className="w-full accent-purple-600 cursor-pointer"
              />
            </div>

            <div>
              <div className="flex justify-between text-slate-700 font-semibold mb-1">
                <span>Critical Patient Acuity</span>
                <span className="text-purple-600">{pctCritical}%</span>
              </div>
              <input
                type="range"
                min="2"
                max="25"
                value={pctCritical}
                onChange={(e) => setPctCritical(+e.target.value)}
                className="w-full accent-purple-600 cursor-pointer"
              />
            </div>

            <div>
              <div className="flex justify-between text-slate-700 font-semibold mb-1">
                <span>ICU Beds</span>
                <span className="text-purple-600">{icuBeds} beds</span>
              </div>
              <input
                type="range"
                min="8"
                max="40"
                value={icuBeds}
                onChange={(e) => setIcuBeds(+e.target.value)}
                className="w-full accent-purple-600 cursor-pointer"
              />
            </div>

            <div>
              <div className="flex justify-between text-slate-700 font-semibold mb-1">
                <span>ER Emergency Beds</span>
                <span className="text-purple-600">{erBeds} beds</span>
              </div>
              <input
                type="range"
                min="8"
                max="35"
                value={erBeds}
                onChange={(e) => setErBeds(+e.target.value)}
                className="w-full accent-purple-600 cursor-pointer"
              />
            </div>

            <div>
              <div className="flex justify-between text-slate-700 font-semibold mb-1">
                <span>Ward Beds</span>
                <span className="text-purple-600">{wardBeds} beds</span>
              </div>
              <input
                type="range"
                min="40"
                max="150"
                value={wardBeds}
                onChange={(e) => setWardBeds(+e.target.value)}
                className="w-full accent-purple-600 cursor-pointer"
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
