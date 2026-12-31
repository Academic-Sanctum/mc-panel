import { ApiError, apiRequest, apiUpload, getAuthToken } from '@/api/client'
import { notifyUnauthorized } from '@/lib/baseline-http'

export interface ResourcePack {
  public_url: string | null
  file_name: string
  description: string
  pack_format: string
  size: number
  sha1: string
  uploaded_at: string
}

export function listResourcePacks(signal: AbortSignal) {
  return apiRequest<ResourcePack[]>('/resource-packs', { signal })
}

export function uploadResourcePack(file: File) {
  const form = new FormData()
  form.append('file', file)
  return apiUpload<ResourcePack>('/resource-packs/upload', form)
}

export function deleteResourcePack(name: string) {
  return apiRequest(`/resource-packs/${encodeURIComponent(name)}`, { method: 'DELETE' })
}

export async function downloadResourcePack(name: string) {
  const response = await fetch(`/api/resource-packs/${encodeURIComponent(name)}/download`, {
    headers: { authorization: `Bearer ${getAuthToken()}` },
  })
  notifyUnauthorized(response)
  if (!response.ok || !response.headers.get('content-type')?.startsWith('application/zip')) {
    throw new ApiError('资源包下载失败，请刷新列表后重试', response.status)
  }
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
