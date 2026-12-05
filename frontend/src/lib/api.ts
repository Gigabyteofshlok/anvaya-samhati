import axios from 'axios'
import { useAuthStore } from '../store/authStore'

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 10_000,
})

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (res) => res,
  (err) => {
    const state = useAuthStore.getState()
    if (err.response?.status === 401 && state.token && err.config?.headers?.Authorization === `Bearer ${state.token}`) {
      state.clearAuth()
    }
    return Promise.reject(err)
  }
)

export default api
