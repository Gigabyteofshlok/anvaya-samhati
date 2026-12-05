import { Outlet } from 'react-router-dom'
import { Suspense } from 'react'
import Sidebar from './Sidebar'
import TopBar from './TopBar'
import DemoBanner from './DemoBanner'

export default function AppShell() {
  return (
    <div className="flex h-screen overflow-hidden bg-gray-100">
      <Sidebar />
      <div className="flex flex-col flex-1 overflow-hidden">
        <DemoBanner />
        <TopBar />
        <main className="flex-1 overflow-y-auto p-6">
          <Suspense fallback={<p role="status" className="p-4 text-gray-600">Loading workspace…</p>}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  )
}
