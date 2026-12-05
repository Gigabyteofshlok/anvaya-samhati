import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard,
  Users,
  BedDouble,
  ClipboardList,
  UserCheck,
  HeartPulse,
  UserCog,
  Activity,
  Shield,
  Sparkles,
  Building2,
  FlaskConical,
  Pill,
  ReceiptIndianRupee,
  ShieldCheck,
  LogOut,
  Calendar,
  Stethoscope,
  Bot,
  Cpu,
  Lock,
  Network,
  ScanLine,
} from 'lucide-react'
import clsx from 'clsx'

const navItems = [
  { label: 'Command Center', icon: LayoutDashboard, to: '/command-center' },
  { label: 'Patients', icon: Users, to: '/patients' },
  { label: 'Bed Management', icon: BedDouble, to: '/beds' },
  { label: 'Admissions', icon: ClipboardList, to: '/admissions' },
  { label: 'Appointments', icon: Calendar, to: '/appointments' },
  { label: 'Doctors Directory', icon: Stethoscope, to: '/doctors' },
  { divider: true },
  { label: 'Doctor Dashboard', icon: UserCheck, to: '/doctor' },
  { label: 'Nurse Dashboard', icon: HeartPulse, to: '/nurse' },
  { label: 'Reception Desk', icon: UserCog, to: '/reception' },
  { divider: true },
  { label: 'Laboratory', icon: FlaskConical, to: '/laboratory' },
  { label: 'Pharmacy', icon: Pill, to: '/pharmacy' },
  { label: 'Billing & Invoicing', icon: ReceiptIndianRupee, to: '/billing' },
  { label: 'Insurance / TPA', icon: ShieldCheck, to: '/insurance' },
  { label: 'Discharge Desk', icon: LogOut, to: '/discharges' },
  { divider: true },
  { label: 'Digital Twin Sim', icon: Activity, to: '/digital-twin' },
  { label: 'Agentic AI Canvas', icon: Bot, to: '/agent-canvas' },
  { label: 'Central MLOps', icon: Cpu, to: '/mlops' },
  { label: 'Federated Learning', icon: Network, to: '/federated' },
  { label: 'Medical Imaging AI', icon: ScanLine, to: '/imaging' },
  { label: 'AI Roadmap', icon: Sparkles, to: '/ai-roadmap' },
  { divider: true },
  { label: 'Blockchain & Smart Contract', icon: Network, to: '/blockchain' },
  { label: 'Consent & Privacy', icon: Lock, to: '/consent' },
  { label: 'Audit & Governance', icon: Shield, to: '/audit' },
]

export default function Sidebar() {
  return (
    <aside className="w-60 bg-slate-900 text-white flex flex-col flex-shrink-0 h-full">
      {/* Brand */}
      <div className="px-5 py-4 border-b border-slate-700">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 bg-blue-600 rounded flex items-center justify-center flex-shrink-0">
            <Building2 size={16} className="text-white" />
          </div>
          <div>
            <p className="text-sm font-bold text-white leading-tight">ANVAYA SAṂHATI</p>
            <p className="text-xs text-slate-400 leading-tight">Hospital OS</p>
          </div>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 overflow-y-auto py-3 px-2">
        {navItems.map((item, idx) => {
          if ('divider' in item && item.divider) {
            return <div key={idx} className="my-2 border-t border-slate-700 mx-2" />
          }
          const Icon = item.icon!
          return (
            <NavLink
              key={item.to}
              to={item.to!}
              className={({ isActive }) =>
                clsx(
                  'flex items-center gap-3 px-3 py-2 rounded text-sm transition-colors mb-0.5',
                  isActive
                    ? 'bg-blue-700 text-white font-medium'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                )
              }
            >
              <Icon size={16} className="flex-shrink-0" />
              {item.label}
            </NavLink>
          )
        })}
      </nav>

      {/* Footer */}
      <div className="px-4 py-3 border-t border-slate-700">
        <div className="flex items-center gap-2">
          <Activity size={12} className="text-green-400" />
          <span className="text-xs text-slate-400">Integrated Core Active</span>
        </div>
        <p className="text-xs text-slate-600 mt-1">v1.2.0 • Unified OS</p>
      </div>
    </aside>
  )
}
