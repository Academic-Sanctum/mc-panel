import { useRef, useState, type ReactNode } from 'react'
import { ChevronDown, Search } from 'lucide-react'

import { getApiReference, type ApiOperation, type ApiReference } from '@/api/adminApi'
import { InlineLoader } from '@/components/PageLoader'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { EnumSelect } from '@/components/ui/enum-select'
import { ErrorState } from '@/components/ui/error-state'
import { Input } from '@/components/ui/input'
import { useResource } from '@/lib/use-resource'
import { cn } from '@/lib/utils'

const methodColor: Record<string, string> = {
  GET: 'text-emerald-700 dark:text-emerald-400',
  POST: 'text-blue-700 dark:text-blue-400',
  PUT: 'text-amber-700 dark:text-amber-400',
  PATCH: 'text-amber-700 dark:text-amber-400',
  DELETE: 'text-destructive',
  WS: 'text-violet-700 dark:text-violet-400',
}

function Operation({ op }: { op: ApiOperation }) {
  return (
    <details className="group border-b last:border-0">
      <summary className="grid cursor-pointer list-none grid-cols-[3.5rem_minmax(0,1fr)_1rem] items-center gap-x-2 gap-y-1 py-3 text-sm hover:bg-muted/50 sm:grid-cols-[4rem_minmax(0,1fr)_auto_1rem] [&::-webkit-details-marker]:hidden">
        <span className={cn('font-mono text-xs font-semibold', methodColor[op.method])}>{op.method}</span>
        <code className="break-all text-xs sm:text-sm">{op.path}</code>
        <span className="col-start-2 row-start-2 text-xs text-muted-foreground sm:col-start-3 sm:row-start-1">{op.title}</span>
        <ChevronDown className="col-start-3 row-start-1 size-4 text-muted-foreground transition-transform group-open:rotate-180 sm:col-start-4" />
      </summary>
      <div className="space-y-3 pb-5 text-sm leading-6 [overflow-wrap:anywhere] sm:pl-[4.5rem]">
        <div className="flex flex-wrap gap-x-4 text-xs text-muted-foreground">
          <span>{op.access}</span>
          {op.body && <code>{op.body}</code>}
        </div>
        {op.note && <p>{op.note}</p>}
        {op.params.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-muted text-muted-foreground">
                <tr>{['位置', '参数', '类型', '必填', '说明'].map(label => <th className="whitespace-nowrap p-2 font-medium" key={label}>{label}</th>)}</tr>
              </thead>
              <tbody className="divide-y">
                {op.params.map(p => (
                  <tr key={p.source + p.name}>
                    <td className="whitespace-nowrap p-2">{p.source}</td>
                    <td className="whitespace-nowrap p-2 font-mono">{p.name}</td>
                    <td className="p-2 font-mono [overflow-wrap:normal]">{p.kind}</td>
                    <td className="p-2">{p.required ? '是' : '否'}</td>
                    <td className="min-w-24 p-2 text-muted-foreground [overflow-wrap:anywhere]">{p.detail || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div>
          <p className="text-xs font-medium text-muted-foreground">成功响应</p>
          <code className="text-xs">{op.response}</code>
        </div>
      </div>
    </details>
  )
}

function ReferenceContent({ data }: { data: ApiReference }) {
  const [query, setQuery] = useState('')
  const [group, setGroup] = useState('')
  const scroll = useRef<HTMLDivElement>(null)
  const groups = [...new Set(data.operations.map(op => op.group))]
  const words = query.trim().toLowerCase().split(/\s+/)
  const matches = data.operations.filter(op => {
    if (group && op.group !== group) return false
    const text = `${op.method} ${op.path} ${op.title} ${op.group} ${op.access}`.toLowerCase()
    return words.every(word => text.includes(word))
  })

  return (
    <>
      <div className="flex items-center gap-2 border-b px-4 pb-4 sm:px-6">
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search" aria-label="搜索接口" className="pl-9" placeholder="搜索路径、接口名称或方法"
            value={query} onChange={e => { setQuery(e.target.value); scroll.current?.scrollTo(0, 0) }}
          />
        </div>
        <EnumSelect aria-label="接口分组" className="w-28 sm:w-48" value={group} onValueChange={value => {
          setGroup(value)
          scroll.current?.scrollTo(0, 0)
        }}>
          <option value="">全部分组</option>
          {groups.map(name => <option key={name} value={name}>{name}</option>)}
        </EnumSelect>
        <span aria-live="polite" className="hidden whitespace-nowrap text-xs tabular-nums text-muted-foreground sm:inline">
          {matches.length} / {data.operations.length}
        </span>
      </div>
      <div ref={scroll} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-6 sm:px-6">
        {!group && !query.trim() && (
          <details className="group border-b py-4">
            <summary className="flex cursor-pointer list-none items-center justify-between text-sm font-medium [&::-webkit-details-marker]:hidden">
              接入说明与增删改查示例
              <ChevronDown className="size-4 text-muted-foreground transition-transform group-open:rotate-180" />
            </summary>
            <ul className="my-4 list-disc space-y-2 pl-5 text-sm leading-6 text-muted-foreground [overflow-wrap:anywhere]">
              {data.guide.map(line => <li key={line}>{line}</li>)}
            </ul>
            <pre className="overflow-x-auto rounded-md bg-muted p-4 font-mono text-xs leading-6">{data.example}</pre>
          </details>
        )}
        {!matches.length && <p role="status" className="py-12 text-center text-sm text-muted-foreground">未找到匹配的接口，请更换关键词或分组。</p>}
        {groups.map(name => {
          const items = matches.filter(op => op.group === name)
          if (!items.length) return null
          return (
            <section key={name}>
              <h3 className="sticky top-0 z-10 border-b bg-background py-3 text-sm font-semibold">
                {name}<span className="ml-2 text-xs font-normal text-muted-foreground">{items.length}</span>
              </h3>
              {items.map(op => <Operation key={op.method + op.path} op={op} />)}
            </section>
          )
        })}
      </div>
    </>
  )
}

export function ApiReferenceDialog({ onClose, downloadButton }: { onClose: () => void; downloadButton: ReactNode }) {
  const { data, loading, error, refresh } = useResource(getApiReference)
  return (
    <Dialog open onOpenChange={open => { if (!open) onClose() }}>
      <DialogContent className="flex h-[88dvh] max-h-[56rem] w-[96vw] max-w-5xl flex-col gap-0 overflow-hidden p-0">
        <div className="flex flex-wrap items-center justify-between gap-3 p-4 pr-14 sm:p-6 sm:pr-16">
          <div className="space-y-2">
            <DialogTitle>管理 API 文档</DialogTitle>
            <DialogDescription className="text-xs leading-5">
              <code className="whitespace-nowrap">X-API-Key: &lt;密钥&gt;</code> 或 <code className="whitespace-nowrap">Authorization: Bearer &lt;密钥&gt;</code>
            </DialogDescription>
          </div>
          {downloadButton}
        </div>
        {loading ? <div className="m-auto"><InlineLoader /></div>
          : error || !data ? <ErrorState message={error || '无法获取文档'} onRetry={refresh} />
          : <ReferenceContent data={data} />}
      </DialogContent>
    </Dialog>
  )
}
