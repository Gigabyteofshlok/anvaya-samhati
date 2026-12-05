import { Routes, Route, Navigate } from 'react-router-dom'
import { lazy } from 'react'
import { useAuthStore } from './store/authStore'
import AppShell from './components/layout/AppShell'
import LoginPage from './pages/LoginPage'
import CommandCenter from './pages/CommandCenter'
import PatientsPage from './pages/PatientsPage'
import Patient360Page from './pages/Patient360Page'
const PatientIntelligencePage = lazy(() => import('./pages/PatientIntelligencePage'))
import BedManagementPage from './pages/BedManagementPage'
import AdmissionsPage from './pages/AdmissionsPage'
import DoctorDashboard from './pages/DoctorDashboard'
const NurseDashboard = lazy(() => import('./pages/NurseDashboard'))
import ReceptionDashboard from './pages/ReceptionDashboard'
import AIRoadmapPage from './pages/AIRoadmapPage'
import AuditPage from './pages/AuditPage'
import LaboratoryPage from './pages/LaboratoryPage'
import PharmacyPage from './pages/PharmacyPage'
import BillingPage from './pages/BillingPage'
import InsurancePage from './pages/InsurancePage'
import DischargePage from './pages/DischargePage'
import PatientPortalPage from './pages/PatientPortalPage'

// Parallel Workstream Pages
import DoctorsPage from './pages/DoctorsPage'
import ConsentManagementPage from './pages/ConsentManagementPage'
import ImagingAIPage from './pages/ImagingAIPage'

const BlockchainPage = lazy(() => import('./pages/BlockchainPage'))
const AppointmentsPage = lazy(() => import('./pages/AppointmentsPage'))
const DigitalTwinPage = lazy(() => import('./pages/DigitalTwinPage'))
const AgentCanvasPage = lazy(() => import('./pages/AgentCanvasPage'))
const MLOpsDashboardPage = lazy(() => import('./pages/MLOpsDashboardPage'))
const FederatedLearningPage = lazy(() => import('./pages/FederatedLearningPage'))

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const token = useAuthStore((s) => s.token)
  return token ? <>{children}</> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <AppShell />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/command-center" replace />} />
        <Route path="command-center" element={<CommandCenter />} />
        <Route path="patients" element={<PatientsPage />} />
        <Route path="patients/:patientId" element={<Patient360Page />} />
        <Route path="patients/:patientId/intelligence" element={<PatientIntelligencePage />} />
        <Route path="beds" element={<BedManagementPage />} />
        <Route path="admissions" element={<AdmissionsPage />} />
        <Route path="appointments" element={<AppointmentsPage />} />
        <Route path="doctors" element={<DoctorsPage />} />
        <Route path="doctor" element={<DoctorDashboard />} />
        <Route path="nurse" element={<NurseDashboard />} />
        <Route path="reception" element={<ReceptionDashboard />} />
        <Route path="laboratory" element={<LaboratoryPage />} />
        <Route path="lab-orders" element={<LaboratoryPage />} />
        <Route path="lab-history" element={<LaboratoryPage />} />
        <Route path="lab-catalog" element={<LaboratoryPage />} />
        <Route path="pharmacy" element={<PharmacyPage />} />
        <Route path="billing" element={<BillingPage />} />
        <Route path="billing/:patientId" element={<BillingPage />} />
        <Route path="insurance" element={<InsurancePage />} />
        <Route path="discharges" element={<DischargePage />} />
        <Route path="portal" element={<PatientPortalPage />} />
        <Route path="digital-twin" element={<DigitalTwinPage />} />
        <Route path="agent-canvas" element={<AgentCanvasPage />} />
        <Route path="mlops" element={<MLOpsDashboardPage />} />
        <Route path="ai-roadmap" element={<AIRoadmapPage />} />
        <Route path="blockchain" element={<BlockchainPage />} />
        <Route path="consent" element={<ConsentManagementPage />} />
        <Route path="federated" element={<FederatedLearningPage />} />
        <Route path="imaging" element={<ImagingAIPage />} />
        <Route path="audit" element={<AuditPage />} />
      </Route>
    </Routes>
  )
}
