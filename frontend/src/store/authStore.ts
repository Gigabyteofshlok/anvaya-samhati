import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface User {
  id: string | number
  username: string
  full_name: string
  email: string
  role?: string
  roles?: string[]
  branch_id?: string | null
  branch_name?: string | null
  specialization?: string | null
  license_number?: string | null
  permissions?: string[]
  is_active: boolean
}

interface AuthState {
  token: string | null
  user: User | null
  setAuth: (token: string, user: User) => void
  clearAuth: () => void
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      user: null,
      setAuth: (token, user) => set({ token, user }),
      clearAuth: () => set({ token: null, user: null }),
    }),
    { name: 'anvaya-auth' }
  )
)
