import { useRef } from 'react'
import { Copy } from 'lucide-react'

import { listResourcePacks } from '@/api/resourcePacks'
import type { ServerProperties } from '@/api/servers'
import { Button } from '@/components/ui/button'
import { EnumSelect } from '@/components/ui/enum-select'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { useGlobalToast } from '@/components/ui/use-global-toast'
import { useResource } from '@/lib/use-resource'

export function PackLink({ url, label }: { url: string; label: string }) {
  const input = useRef<HTMLInputElement>(null)
  const { showToast } = useGlobalToast()
  const copy = async () => {
    try {
      if (navigator.clipboard) await navigator.clipboard.writeText(url)
      else {
        input.current?.select()
        if (!document.execCommand('copy')) throw new Error()
      }
      showToast('success', '已复制资源包直链')
    } catch {
      input.current?.select()
      showToast('info', '已选中直链，请手动复制')
    }
  }
  return (
    <div className="flex min-w-0 items-center gap-1">
      <Input ref={input} readOnly aria-label={label} title={url} value={url} onFocus={e => e.target.select()}
        className="h-8 min-w-0 flex-1 font-mono text-xs md:text-xs" />
      <Button type="button" variant="ghost" size="icon" className="size-8" onClick={copy} title="复制直链" aria-label="复制直链"><Copy /></Button>
    </div>
  )
}

interface Props {
  properties: ServerProperties
  target: string | null
  disabled: boolean
  onChange: (target: string | null, patch: ServerProperties) => void
}

export function ResourcePackTarget({ properties, target, disabled, onChange }: Props) {
  const { data, error, refresh, loading } = useResource(listResourcePacks)
  const url = properties['resource-pack'] ?? ''
  const sha1 = properties['resource-pack-sha1'] ?? ''
  const packs = data ?? []
  const match = packs.find(pack => pack.public_url && pack.public_url === url)
  const mode = target ?? (match ? 'file:' + match.file_name : url ? 'custom' : 'none')

  const choose = (value: string) => {
    const pack = packs.find(p => 'file:' + p.file_name === value)
    if (pack?.public_url) {
      onChange(value, { 'resource-pack': pack.public_url, 'resource-pack-sha1': pack.sha1 })
    } else {
      onChange(value, { 'resource-pack': '', 'resource-pack-sha1': '', ...(value === 'none' && { 'require-resource-pack': 'false' }) })
    }
  }

  return (
    <div className="min-w-0 space-y-3 border-y py-4">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Label htmlFor="pack-target">资源包目标</Label>
          {mode !== 'none' && <label className="flex items-center gap-2 text-xs">
            强制使用资源包
            <Switch disabled={disabled} checked={properties['require-resource-pack'] === 'true'}
              onCheckedChange={checked => onChange(target, { 'require-resource-pack': String(checked) })} />
          </label>}
        </div>
        <EnumSelect id="pack-target" aria-label="资源包目标" value={mode} onValueChange={choose} disabled={disabled}>
          <option value="none">不使用资源包</option>
          <option value="custom">自定义直链</option>
          {packs.length > 0 && <optgroup label="已上传的资源包">
            {packs.map(pack => <option key={pack.file_name} value={'file:' + pack.file_name} disabled={!pack.public_url}>{pack.file_name}</option>)}
          </optgroup>}
        </EnumSelect>
        {loading && <p className="text-xs text-muted-foreground">正在读取资源包库…</p>}
        {error && <p role="alert" className="text-xs text-destructive">无法加载资源包库，仍可填写直链。<button type="button" className="underline" onClick={refresh}>重试</button></p>}
        {packs.some(pack => !pack.public_url) && <p className="text-xs text-muted-foreground">选择已上传的包前，请在系统设置中填写公网可达的面板对外基址。</p>}
        {data && !packs.length && <p className="text-xs text-muted-foreground">可在「资源包」页上传 ZIP，或选择自定义直链。</p>}
      </div>
      {mode === 'custom' && <>
        <div className="space-y-1.5">
          <Label htmlFor="pack-link">资源包直链</Label>
          <Input id="pack-link" type="url" placeholder="https://example.com/textures.zip" value={url} disabled={disabled}
            onChange={e => onChange('custom', { 'resource-pack': e.target.value, 'resource-pack-sha1': '' })} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="pack-sha1">SHA-1（可选）</Label>
          <Input id="pack-sha1" value={sha1} disabled={disabled} placeholder="40 位十六进制校验值" className="font-mono"
            onChange={e => onChange('custom', { 'resource-pack-sha1': e.target.value.trim() })} />
        </div>
      </>}
      {mode.startsWith('file:') && <div className="space-y-1.5">
        <PackLink label="玩家下载直链" url={url} />
        <p className="break-all font-mono text-xs text-muted-foreground">SHA-1 {sha1}</p>
      </div>}
      {mode !== 'none' && <p className="text-xs leading-5 text-muted-foreground">重启实例后，玩家进服时将从此地址下载资源包。直链需可免登录访问。</p>}
    </div>
  )
}
