import { useMutation } from '@tanstack/react-query'
import api from '../lib/api'

export default function PdfDownloadButton({ path, filename, label }: {
  path: string
  filename: string
  label: string
}) {
  const download = useMutation({
    mutationFn: async () => {
      const response = await api.get(path, { responseType: 'blob' })
      const url = URL.createObjectURL(response.data)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    },
  })
  return <span className="inline-flex flex-wrap items-center gap-2">
    <button className="btn-secondary text-xs" type="button" disabled={download.isPending} onClick={() => download.mutate()}>
      {download.isPending ? 'Preparing PDF…' : label}
    </button>
    {download.isError && <span role="alert" className="text-xs text-red-700">PDF download unavailable.</span>}
  </span>
}
