import { useRef, useState } from 'react'
import { BookOpen, Copy, Download, KeyRound, RefreshCw, Trash2 } from 'lucide-react'

import { downloadApiReference, getKeyStatus, issueKey, revokeKey } from '@/api/adminApi'
import { ApiReferenceDialog } from '@/components/ApiReferenceDialog'
import { InlineLoader } from '@/components/PageLoader'
import { PageSurface } from '@/components/layout/PageScaffold'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { ErrorState } from '@/components/ui/error-state'
import { Input } from '@/components/ui/input'
import { useConfirm } from '@/components/ui/use-confirm'
import { useGlobalToast } from '@/components/ui/use-global-toast'
import { useResource } from '@/lib/use-resource'

export function AdminApiSettings() {
  const { data, error, loading, refresh, patch } = useResource(getKeyStatus)
  const [secret, setSecret] = useState('')
  const [pending, setPending] = useState(false)
  const [docsOpen, setDocsOpen] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const secretInput = useRef<HTMLInputElement>(null)
  const confirm = useConfirm()
  const { showToast } = useGlobalToast()

  async function changeKey(revoke: boolean) {
    if (!data || pending) return
    if (data.enabled && !await confirm({
      title: revoke ? '撤销 API 密钥？' : '重新生成 API 密钥？',
      description: '旧密钥将立即失效，使用它的脚本和实时连接将停止工作。',
      confirmText: revoke ? '确认撤销' : '重新生成',
      variant: 'destructive',
    })) return

    setPending(true)
    try {
      if (revoke) {
        const status = await revokeKey()
        patch(() => status)
        showToast('success', '密钥已撤销')
      } else {
        const { key, ...status } = await issueKey(data.enabled)
        patch(() => status)
        setSecret(key)
      }
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : '密钥操作失败')
      refresh()
    } finally {
      setPending(false)
    }
  }

  async function copySecret() {
    try {
      await navigator.clipboard.writeText(secret)
      showToast('success', '已复制密钥')
    } catch {
      secretInput.current?.select()
      showToast('info', '已选中密钥，请手动复制')
    }
  }

  async function download() {
    setDownloading(true)
    try {
      await downloadApiReference()
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : '文档下载失败')
    } finally {
      setDownloading(false)
    }
  }

  const downloadButton = (
    <Button variant="outline" size="sm" onClick={download} disabled={downloading}>
      <Download />{downloading ? '正在下载…' : '下载 Markdown'}
    </Button>
  )

  return (
    <PageSurface title="管理员 API 密钥" description="每个账号可创建一把密钥，供自动化脚本以管理员权限操作面板。">
      {loading ? <InlineLoader /> : error || !data ? (
        <ErrorState message={error || '无法读取密钥状态'} onRetry={refresh} />
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex items-center gap-3 text-sm font-medium">
              <span className="flex items-center gap-2">
                <span className={`size-2 rounded-full ${data.enabled ? 'bg-emerald-500' : 'bg-muted-foreground/50'}`} />
                {data.enabled ? '已启用' : '尚未创建'}
              </span>
              {data.enabled && <code className="font-mono text-muted-foreground">mcp_••••••{data.suffix}</code>}
            </div>
            <p className="text-xs leading-5 text-muted-foreground">
              {data.created_at && `生成于 ${new Date(data.created_at).toLocaleString('zh-CN')} · `}
              密钥可以删除实例和执行控制台命令，请妥善保管。
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant={data.enabled ? 'outline' : 'default'} disabled={pending} onClick={() => changeKey(false)}>
              {data.enabled ? <RefreshCw /> : <KeyRound />}{data.enabled ? '重新生成' : '创建密钥'}
            </Button>
            {data.enabled && (
              <Button size="sm" variant="outline" className="text-destructive hover:text-destructive" disabled={pending} onClick={() => changeKey(true)}>
                <Trash2 />撤销密钥
              </Button>
            )}
          </div>
        </div>
      )}
      <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border-t pt-5">
        <div className="space-y-1">
          <h3 className="text-sm font-medium">接口文档</h3>
          <p className="text-sm text-muted-foreground">查询 HTTP 和 WebSocket 接口、参数及调用示例。</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => setDocsOpen(true)}><BookOpen />查看文档</Button>
          {downloadButton}
        </div>
      </div>

      <Dialog open={!!secret} onOpenChange={open => { if (!open) setSecret('') }}>
        <DialogContent className="w-[calc(100%-2rem)]" onInteractOutside={event => event.preventDefault()}>
          <DialogHeader>
            <DialogTitle>保存 API 密钥</DialogTitle>
            <DialogDescription>完整密钥只显示这一次。请先复制到安全的位置，关闭后只能重新生成。</DialogDescription>
          </DialogHeader>
          <Input ref={secretInput} aria-label="完整密钥" className="font-mono text-xs" readOnly value={secret} onFocus={e => e.target.select()} />
          <DialogFooter className="gap-2">
            <Button variant="outline" onClick={() => setSecret('')}>我已保存</Button>
            <Button onClick={copySecret}><Copy />复制密钥</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {docsOpen && <ApiReferenceDialog onClose={() => setDocsOpen(false)} downloadButton={downloadButton} />}
    </PageSurface>
  )
}
