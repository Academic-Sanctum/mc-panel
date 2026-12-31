import { useRef, useState } from 'react'
import { Download, FileArchive, Loader2, PackageOpen, RefreshCw, Trash2, Upload } from 'lucide-react'

import { deleteResourcePack, downloadResourcePack, listResourcePacks, uploadResourcePack } from '@/api/resourcePacks'
import { PageShell, PageSurface } from '@/components/layout/PageScaffold'
import { InlineLoader } from '@/components/PageLoader'
import { Pagination } from '@/components/Pagination'
import { RowActions } from '@/components/RowActions'
import { PackLink } from '@/components/ResourcePackTarget'
import { Button } from '@/components/ui/button'
import { CopyCell } from '@/components/ui/copy-cell'
import { DropdownMenuItem, DropdownMenuSeparator } from '@/components/ui/dropdown-menu'
import { ErrorState } from '@/components/ui/error-state'
import { useConfirm } from '@/components/ui/dialog-context'
import { useGlobalToast } from '@/components/ui/use-global-toast'
import { usePaged } from '@/lib/use-paged'
import { useResource } from '@/lib/use-resource'
import { cn } from '@/lib/utils'

function fileSize(size: number) {
  return size < 1024 ** 2 ? `${Math.ceil(size / 1024)} KB` : `${(size / 1024 ** 2).toFixed(1)} MB`
}

export default function ResourcePacks() {
  const { data, loading, refreshing, error, refresh } = useResource(listResourcePacks)
  const paged = usePaged(data ?? [])
  const { showToast } = useGlobalToast()
  const confirm = useConfirm()
  const input = useRef<HTMLInputElement>(null)
  const [uploading, setUploading] = useState('')
  const [busy, setBusy] = useState('')
  const [dragging, setDragging] = useState(false)
  const [failures, setFailures] = useState<string[]>([])

  async function upload(files: File[]) {
    if (uploading || !files.length) return
    setFailures([])
    const failed = []
    for (const file of files) {
      setUploading(file.name)
      try {
        if (!file.name.toLowerCase().endsWith('.zip')) throw new Error('请选择 ZIP 格式的资源包')
        if (file.size > 512 * 1024 ** 2) throw new Error('文件不能超过 512 MiB')
        await uploadResourcePack(file)
      } catch (cause) {
        failed.push(`${file.name} — ${cause instanceof Error ? cause.message : '上传失败'}`)
      }
    }
    setUploading('')
    setFailures(failed)
    if (files.length > failed.length) {
      showToast('success', `已添加 ${files.length - failed.length} 个资源包`)
      paged.setPage(1)
      refresh()
    }
  }

  async function action(name: string, remove: boolean) {
    if (busy) return
    if (remove && !await confirm({ title: `删除资源包「${name}」？`, description: '直链将失效。请先确认没有服务器仍在使用这个资源包。', confirmText: '删除', destructive: true })) return
    setBusy(name)
    try {
      if (remove) {
        await deleteResourcePack(name)
        showToast('success', '已删除资源包')
        refresh()
      } else await downloadResourcePack(name)
    } catch (cause) {
      showToast('error', cause instanceof Error ? cause.message : '操作失败')
    } finally {
      setBusy('')
    }
  }

  return (
    <PageShell title="资源包" description="管理 Minecraft Java 版材质包" width="7xl" actions={<>
      <Button variant="outline" disabled={refreshing} onClick={refresh}>
        <RefreshCw className={refreshing ? 'motion-safe:animate-spin' : ''} />刷新
      </Button>
      <Button disabled={!!uploading} onClick={() => input.current?.click()}>
        {uploading ? <Loader2 className="motion-safe:animate-spin" /> : <Upload />}添加资源包
      </Button>
    </>}>
      <input ref={input} type="file" accept=".zip" multiple className="hidden" aria-label="选择资源包文件"
        onChange={event => { void upload(Array.from(event.target.files ?? [])); event.target.value = '' }} />
      <button type="button" disabled={!!uploading} onClick={() => input.current?.click()}
        onDragOver={event => { event.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={event => { event.preventDefault(); setDragging(false); void upload(Array.from(event.dataTransfer.files)) }}
        className={cn('flex w-full flex-col items-center gap-2 rounded-xl border border-dashed px-4 py-7 text-center transition-colors hover:border-primary hover:bg-muted/50 [&>*]:pointer-events-none',
          dragging && 'border-primary bg-primary/10')}>
        {uploading ? <Loader2 className="size-7 motion-safe:animate-spin" /> : <PackageOpen className="size-7 text-primary" />}
        <span role="status" className="max-w-full truncate text-sm font-medium">{uploading ? `正在上传 ${uploading}` : '拖入 ZIP 文件，或点击选择'}</span>
        <span className="text-xs text-muted-foreground">支持多选，每个文件最大 512 MiB。压缩包根目录需包含 pack.mcmeta。</span>
      </button>
      {!!failures.length && <ul role="alert" className="space-y-1 break-all text-sm text-destructive">
        {failures.map((failure, index) => <li key={index}>{failure}</li>)}
      </ul>}
      <PageSurface title="资源包库" description="持有直链的玩家无需登录即可下载。在「编辑实例 → 服务器属性」中选择后生效。" bodyClassName="p-0">
        {data?.some(pack => !pack.public_url) && <p className="border-b px-5 py-3 text-sm text-muted-foreground">请在「设置 → MCDR 运行」填写公网可达的面板对外基址，以生成下载直链。</p>}
        {loading ? <div className="flex h-40 items-center justify-center"><InlineLoader /></div>
          : error ? <ErrorState message={error} onRetry={refresh} />
          : !data?.length ? <p className="py-10 text-center text-sm text-muted-foreground">还没有资源包。</p>
          : <>
            <ul className="divide-y">
              {paged.pageItems.map(pack => (
                <li key={pack.file_name} className="flex items-center gap-3 px-4 py-4 sm:px-5">
                  <FileArchive className="hidden size-6 shrink-0 text-muted-foreground sm:block" />
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="break-all text-sm font-medium">{pack.file_name}</p>
                    {pack.description && <p className="line-clamp-2 break-words text-sm text-muted-foreground">{pack.description}</p>}
                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
                      <span>格式 {pack.pack_format}</span><span>{fileSize(pack.size)}</span>
                      <time dateTime={pack.uploaded_at}>{new Date(pack.uploaded_at).toLocaleString('zh-CN')}</time>
                    </div>
                    <div className="flex items-center gap-2 text-xs text-muted-foreground">
                      <span className="shrink-0">SHA-1</span><CopyCell value={pack.sha1} />
                    </div>
                    {pack.public_url && <div className="max-w-2xl pt-1"><PackLink url={pack.public_url} label={pack.file_name + ' 下载直链'} /></div>}
                  </div>
                  <RowActions name={pack.file_name} busy={busy === pack.file_name}>
                    <DropdownMenuItem disabled={!!busy} onSelect={() => void action(pack.file_name, false)}><Download />下载</DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem className="text-destructive focus:text-destructive" disabled={!!busy}
                      onSelect={() => void action(pack.file_name, true)}><Trash2 />删除</DropdownMenuItem>
                  </RowActions>
                </li>
              ))}
            </ul>
            <Pagination page={paged.page} pageCount={paged.pageCount} total={paged.total} onPage={paged.setPage} />
          </>}
      </PageSurface>
    </PageShell>
  )
}
