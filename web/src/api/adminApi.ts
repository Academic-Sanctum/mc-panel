import { ApiError, apiRequest, getAuthToken } from '@/api/client'
import { notifyUnauthorized } from '@/lib/baseline-http'

export interface KeyStatus {
  enabled: boolean
  suffix: string | null
  created_at: string | null
}

export interface ApiOperation {
  method: string
  path: string
  group: string
  title: string
  access: string
  note: string
  body: string
  response: string
  params: Array<{ source: string; name: string; kind: string; required: boolean; detail: string }>
}

export interface ApiReference {
  guide: string[]
  example: string
  operations: ApiOperation[]
}

export function getKeyStatus(signal: AbortSignal) {
  return apiRequest<KeyStatus>('/admin-api/key', { signal })
}

export function issueKey(replace: boolean) {
  return apiRequest<KeyStatus & { key: string }>(`/admin-api/key${replace ? '?replace=true' : ''}`, { method: 'POST' })
}

export function revokeKey() {
  return apiRequest<KeyStatus>('/admin-api/key', { method: 'DELETE' })
}

export function getApiReference(signal: AbortSignal) {
  return apiRequest<ApiReference>('/admin-api/docs', { signal })
}

export async function downloadApiReference() {
  const response = await fetch('/api/admin-api/docs.md', {
    headers: { authorization: `Bearer ${getAuthToken()}` },
  })
  notifyUnauthorized(response)
  if (!response.ok || !response.headers.get('content-type')?.startsWith('text/markdown')) {
    throw new ApiError('文档下载失败，请稍后重试', response.status)
  }
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = 'mc-panel-api.md'
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
