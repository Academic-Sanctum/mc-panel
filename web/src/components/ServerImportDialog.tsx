import { useEffect, useRef, useState } from 'react'
import { ArrowUp, FileArchive, Folder, FolderOpen, Loader2, Upload } from 'lucide-react'
import { confirmImport, discardImport, browseServerDirectories, getTransfer, importServerSource, uploadFile, waitTransfer, type LocalDirectories, type UploadState } from '@/api/uploads'
import { UploadProgress } from '@/components/UploadProgress'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { EnumSelect } from '@/components/ui/enum-select'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { nsKey } from '@/config'

const EXTENSIONS = ['.zip', '.rar', '.7z', '.tar.gz', '.tar']
const TASK_KEY = nsKey('server-import-task')

export function ServerImportDialog({ onClose, onImported }: { onClose: () => void; onImported: () => void }) {
  const [mode, setMode] = useState<'package' | 'local'>('package')
  const [source, setSource] = useState<'upload' | 'url'>('upload')
  const [file, setFile] = useState<File | null>(null)
  const [url, setUrl] = useState('')
  const [path, setPath] = useState('')
  const [directory, setDirectory] = useState<LocalDirectories | null>(null)
  const [browsing, setBrowsing] = useState(false)
  const [progress, setProgress] = useState<UploadState | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [startCommand, setStartCommand] = useState<'original' | 'panel'>('original')
  const [handler, setHandler] = useState<'auto' | 'vanilla_handler' | 'forge_handler' | 'velocity_handler'>('auto')
  const controller = useRef<AbortController | null>(null)
  const browserController = useRef<AbortController | null>(null)
  const fileInput = useRef<HTMLInputElement | null>(null)
  const imported = useRef(onImported)
  imported.current = onImported
  useEffect(() => {
    const id = localStorage.getItem(TASK_KEY)
    const abort = new AbortController()
    controller.current = abort
    if(id) {
      setBusy(true)
      void getTransfer(id, abort.signal).then(state=>waitTransfer(state,setProgress,abort.signal)).then(state=>{
        setProgress(state)
        if(state.status==='review')return
        localStorage.removeItem(TASK_KEY)
        imported.current()
      }).catch(err=>{
        if(!abort.signal.aborted) {
          setError(err instanceof Error?err.message:'读取导入进度失败')
          if(err?.status===404) localStorage.removeItem(TASK_KEY)
        }
      }).finally(()=>{if(!abort.signal.aborted)setBusy(false)})
    }
    return ()=>{controller.current?.abort();browserController.current?.abort()}
  }, [])

  const browse = async (value: string) => {
    browserController.current?.abort()
    const abort=new AbortController()
    browserController.current=abort
    setBrowsing(true);setError('')
    try {
      const result=await browseServerDirectories(value,abort.signal)
      setDirectory(result);setPath(result.path)
    } catch(err) {if(!abort.signal.aborted)setError(err instanceof Error?err.message:'读取目录失败')}
    finally {if(!abort.signal.aborted)setBrowsing(false)}
  }
  const selectFile = (next?: File) => {
    if(!next || busy)return
    if(!EXTENSIONS.some(ext=>next.name.toLowerCase().endsWith(ext))) {setError('支持 ZIP、RAR、7Z、TAR.GZ、TAR 格式');return}
    if(next.size>20*1024**3) {setError('文件不能超过 20 GiB');return}
    setFile(next);setProgress(null);setError('')
  }
  const start = async () => {
    if(busy)return
    const abort=new AbortController()
    controller.current=abort
    setBusy(true);setError('')
    try {
      let result: UploadState
      if(progress?.status==='review') {
        result=await confirmImport(progress.id,{start_command:progress.preview?.start_command ? startCommand : 'panel',handler})
      } else if(mode==='package' && source==='upload') {
        if(!file)return
        result=await uploadFile(file,{kind:'package',review:true},setProgress,abort.signal)
      } else {
        result=await importServerSource(mode==='local'?'local':'url',mode==='local'?path:url)
      }
      localStorage.setItem(TASK_KEY,result.id)
      result=await waitTransfer(result,setProgress,abort.signal)
      if(result.status==='review')return
      localStorage.removeItem(TASK_KEY)
      imported.current()
    } catch(err) {if(!abort.signal.aborted)setError(err instanceof Error?err.message:'导入失败')}
    finally {if(!abort.signal.aborted)setBusy(false)}
  }
  const valid=mode==='local'?!!path.trim():source==='upload'?!!file:!!url.trim()
  return <Dialog open onOpenChange={open=>{if(!open&&!busy)onClose()}}>
    <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl" onInteractOutside={e=>{if(busy)e.preventDefault()}}>
      <DialogHeader><DialogTitle>导入服务器</DialogTitle><DialogDescription>支持 MCDR 实例与原版服务端。</DialogDescription></DialogHeader>
      <div className="space-y-4 min-w-0">
        {progress?.status!=='review' && <>
        <Tabs value={mode} onValueChange={value=>{setMode(value as typeof mode);setProgress(null);setError('');if(value==='local'&&!directory)void browse('')}}>
          <TabsList className="grid w-full grid-cols-2"><TabsTrigger value="package" disabled={busy}>服务器包</TabsTrigger><TabsTrigger value="local" disabled={busy}>本地文件夹</TabsTrigger></TabsList>
        </Tabs>
        {mode==='package'? <div className="space-y-3">
          <div className="flex gap-2"><Button variant={source==='upload'?'secondary':'ghost'} size="sm" disabled={busy} onClick={()=>setSource('upload')}>上传文件</Button><Button variant={source==='url'?'secondary':'ghost'} size="sm" disabled={busy} onClick={()=>setSource('url')}>下载直链</Button></div>
          {source==='upload'? <div onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();selectFile(e.dataTransfer.files[0])}}>
            <input ref={fileInput} type="file" accept={EXTENSIONS.join(',')} aria-label="服务器包" className="hidden" disabled={busy} onChange={e=>{selectFile(e.target.files?.[0]);e.target.value=''}} />
            <button type="button" aria-label="选择服务器包" disabled={busy} onClick={()=>fileInput.current?.click()} className="flex w-full min-w-0 items-center gap-3 rounded-xl border border-dashed p-5 text-left hover:bg-muted/40 disabled:opacity-50">
              <FileArchive className="h-6 w-6 shrink-0 text-primary"/><span className="min-w-0"><span className="block truncate font-medium">{file?.name??'选择或拖入服务器包'}</span><span className="mt-1 block text-xs text-muted-foreground">{file?`${(file.size/1024**2).toFixed(1)} MiB`:'ZIP / RAR / 7Z / TAR.GZ / TAR · 最大 20 GiB'}</span></span>
            </button>
          </div>:<div className="space-y-2"><Label htmlFor="import-url">下载直链</Label><Input id="import-url" value={url} disabled={busy} placeholder="https://example.com/server.zip" onChange={e=>setUrl(e.target.value)}/><p className="text-xs text-muted-foreground">由面板下载并导入，无需先下载到浏览器。</p></div>}
        </div>:<div className="space-y-3">
          <div className="flex gap-2"><Input id="import-path" aria-label="服务器文件夹" className="h-8 text-xs" value={path} disabled={busy} placeholder="输入绝对路径，或在下方浏览" onChange={e=>setPath(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();void browse(path)}}}/><Button variant="outline" size="sm" className="h-8 text-xs" disabled={busy||browsing} onClick={()=>void browse(path)}>浏览</Button></div>
          <div className="rounded-lg border">
            <div className="flex h-8 items-center gap-2 border-b px-2 text-xs text-muted-foreground"><FolderOpen className="h-3.5 w-3.5 shrink-0"/><span className="min-w-0 flex-1 truncate" title={directory?.path}>{directory?.path||'本机磁盘'}</span><Button variant="ghost" size="icon" className="h-6 w-6" disabled={busy||browsing||directory?.parent==null} aria-label="上一级目录" onClick={()=>void browse(directory?.parent??'')}><ArrowUp className="h-3.5 w-3.5"/></Button></div>
            <div className="h-48 overflow-y-auto p-1">{browsing?<div className="flex h-full items-center justify-center"><Loader2 className="h-4 w-4 animate-spin"/></div>:directory?.directories.length?directory.directories.map(item=><button key={item.path} type="button" disabled={busy} className="flex h-7 w-full items-center gap-2 rounded px-2 text-left text-xs leading-4 hover:bg-muted disabled:opacity-50" onClick={()=>void browse(item.path)}><Folder className="h-3.5 w-3.5 shrink-0 text-muted-foreground"/><span className="truncate">{item.name}</span></button>):<p className="p-2 text-xs text-muted-foreground">没有子文件夹，可以导入当前目录。</p>}</div>
          </div>
        </div>}
        </>}
        {progress?.status==='review' && progress.preview && <fieldset disabled={busy} className="min-w-0 space-y-4">
          <legend className="break-all font-medium">确认导入 {progress.preview.name}（{progress.preview.server_type}）</legend>
          <div className="space-y-2">
            <Label htmlFor="import-command">启动命令</Label>
            <EnumSelect id="import-command" disabled={busy || !progress.preview.start_command}
              value={progress.preview.start_command ? startCommand : 'panel'}
              onValueChange={value => setStartCommand(value as typeof startCommand)}>
              {progress.preview.start_command && <option value="original">保留原命令</option>}
              <option value="panel">由面板生成</option>
            </EnumSelect>
            {progress.preview.start_command && startCommand === 'original' && <>
              <pre className="max-h-32 overflow-auto whitespace-pre-wrap break-all rounded-md bg-muted p-3 text-xs">{typeof progress.preview.start_command==='string'?progress.preview.start_command:JSON.stringify(progress.preview.start_command)}</pre>
              {progress.original_command_supported === false && <p role="alert" className="text-sm text-destructive">可以保留原命令导入。启动此实例前需在维护时更新并重启 MCDR 托管服务。</p>}
            </>}
          </div>
          <div className="space-y-2">
            <Label htmlFor="import-handler">MCDR Handler</Label>
            <EnumSelect id="import-handler" disabled={busy} value={handler} onValueChange={value => setHandler(value as typeof handler)}>
              <option value="auto">自动（{progress.preview.handler}）</option>
              {['vanilla_handler','forge_handler','velocity_handler'].map(h=><option key={h} value={h}>{h}</option>)}
            </EnumSelect>
          </div>
          <div className="space-y-1">
            <p className="break-all text-sm">插件目录 <span className="font-mono">{progress.preview.plugin_directories.join('、') || '无'}</span></p>
            {!progress.preview.plugin_directories.includes('plugins') && <p className="text-xs text-muted-foreground">面板管理的 plugins 目录不在加载列表中，新装插件需另行配置。</p>}
          </div>
          <p className="text-xs leading-5 text-muted-foreground">导入后不会自动开服。保留原命令时，Java 和内存由原命令决定。请确认来源可信且路径适用于本机。</p>
        </fieldset>}
        {progress && progress.status !== 'review' && <UploadProgress state={progress}/>}
        {progress?.status==='done'&&<p className="text-sm text-muted-foreground">导入完成，可在实例列表查看并启动服务器。</p>}
        {error&&<p role="alert" className="text-sm text-destructive">{error}</p>}
        <div className="flex flex-wrap justify-end gap-2">
          {busy&&progress?.status==='uploading'?<Button variant="outline" onClick={()=>{controller.current?.abort();setBusy(false)}}>暂停</Button>:null}
          {progress?.status==='review' && <Button variant="outline" disabled={busy} onClick={async()=>{setBusy(true);try{await discardImport(progress.id);localStorage.removeItem(TASK_KEY);setProgress(null);setHandler('auto');setStartCommand('original')}catch(err){setError(err instanceof Error?err.message:'取消失败')}finally{setBusy(false)}}}>取消导入</Button>}
          <Button variant="outline" disabled={busy} onClick={onClose}>关闭</Button>
          {progress?.status!=='done'&&<Button disabled={busy||(!valid&&progress?.status!=='review')} className="gap-2" onClick={()=>void start()}>{busy?<Loader2 className="h-4 w-4 animate-spin"/>:<Upload className="h-4 w-4"/>}{busy?'处理中…':progress?.status==='review'?'确认导入':'识别服务器'}</Button>}
        </div>
      </div>
    </DialogContent>
  </Dialog>
}
