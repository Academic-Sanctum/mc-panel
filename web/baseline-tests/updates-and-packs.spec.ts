import { expect, test, type Page } from '@playwright/test'

async function init(page: Page, view: string) {
  await page.addInitScript(view => {
    localStorage.setItem('mcpanel:auth-token', 'test')
    localStorage.setItem('mcpanel:last-page', view)
    localStorage.setItem('mcpanel:theme', 'dark')
  }, view)
}

test('checking for updates is read-only on running servers and selects a compatible release on stopped ones', async ({ page }) => {
  await init(page, 'mods')
  const server = { id: 1, name: '运行中实例', server_type: 'fabric', status: 'running', mc_version: '1.21.8', protected: false }
  const files = [
    { file_name: 'Test-1.jar', name: 'Test', id: 'test', version: '1.0', loader: 'fabric', enabled: true },
    { file_name: 'Local.jar.disabled', name: 'Local', id: 'local', version: '0.2', loader: 'fabric', enabled: false },
  ]
  const checks: string[] = []
  const writes: string[] = []
  await page.route(url => url.pathname.startsWith('/api/'), async route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (request.method() !== 'GET') writes.push(path)
    let json: unknown = {}
    if (path.endsWith('/bootstrap')) json = { needs_setup: false }
    else if (path.endsWith('/me')) json = { id: 1, role: 'helper', verified: true, username: 'helper' }
    else if (path === '/api/servers') json = [server, { ...server, id: 2, name: '已停服实例', status: 'stopped' }]
    else if (path.endsWith('/updates')) {
      checks.push(path)
      json = { rows: [
        { file_name: files[0].file_name, status: 'available', source: 'Modrinth', version: '2.0', version_id: 'new', detail: '' },
        { file_name: files[1].file_name, status: 'unknown', source: '', version: null, version_id: null, detail: '未识别此文件' },
      ] }
    } else if (path.endsWith('/versions')) json = {
      mc_version: '1.21.8', sha1: 'a'.repeat(40), source: 'Modrinth',
      versions: [{ id: 'old', version: '0.9', file_name: 'old.jar' }, { id: 'new', version: '2.0', file_name: 'new.jar' }],
    }
    else if (path.startsWith('/api/mods/server/')) json = files
    await route.fulfill({ json })
  })
  await page.goto('/')
  const check = page.getByRole('button', { name: '检查更新', exact: true })
  await check.click()
  await expect(page.getByRole('status')).toContainText('1 个可更新')
  const update = page.getByRole('button', { name: '更新至 2.0' })
  await expect(update).toBeDisabled()
  await expect(page.getByText('未识别此文件')).toBeVisible()
  await page.getByRole('button', { name: '只看可更新' }).click()
  await expect(page.getByText('Local.jar.disabled')).toHaveCount(0)
  await page.getByRole('combobox').click()
  await page.getByRole('option', { name: '已停服实例' }).click()
  await expect(update).toHaveCount(0)
  await check.click()
  await update.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('combobox')).toContainText('2.0')
  await expect(dialog.getByText('new.jar')).toBeVisible()
  await expect(dialog.getByRole('button', { name: '确认替换' })).toBeEnabled()
  expect(checks).toEqual(['/api/mods/server/1/updates', '/api/mods/server/2/updates'])
  expect(writes).toEqual([])
})

test('resource pack library supports multi-file upload, download and confirmed deletion on mobile', async ({ page }) => {
  await init(page, 'resource-packs')
  const pack = { file_name: '春天.zip', description: '生存材质', pack_format: '70 – 80', sha1: 'b'.repeat(40),
    public_url: 'https://panel.example/api/resource-packs/public/' + 'b'.repeat(40) + '/spring.zip',
    size: 123456, uploaded_at: '2026-12-31T00:00:00Z' }
  let present = false
  let uploads = 0
  await page.route(url => url.pathname.startsWith('/api/'), async route => {
    const req = route.request()
    const path = decodeURIComponent(new URL(req.url()).pathname)
    let json: unknown = {}
    if (path.endsWith('/bootstrap')) json = { needs_setup: false }
    else if (path.endsWith('/me')) json = { id: 1, role: 'admin', verified: true, username: 'admin' }
    else if (path.startsWith('/api/resource-packs')) {
      expect(req.headers().authorization).toBe('Bearer test')
      if (path.endsWith('/upload')) {
        expect(req.headers()['content-type']).toContain('multipart/form-data; boundary=')
        expect(req.postDataBuffer()?.toString()).toContain('name="file"')
        uploads++
        if (present) return route.fulfill({ status: 409, json: { error: '同名资源包已存在' } })
        present = true
        json = pack
      } else if (path === '/api/resource-packs/春天.zip/download') {
        return route.fulfill({ contentType: 'application/zip', body: 'fixture' })
      } else if (req.method() === 'DELETE') {
        expect(path).toBe('/api/resource-packs/春天.zip')
        present = false
        json = { ok: true }
      } else json = present ? [pack] : []
    }
    await route.fulfill({ json })
  })
  await page.goto('/')
  await expect(page.getByRole('navigation').getByText('资源包')).toBeVisible()
  await expect(page.getByText('还没有资源包。')).toBeVisible()
  const input = page.getByLabel('选择资源包文件')
  const file = { name: pack.file_name, mimeType: 'application/zip', buffer: Buffer.from('pack') }
  await input.setInputFiles([file, { ...file, name: 'other.jar' }])
  await expect(page.getByText('生存材质')).toBeVisible()
  await expect(page.getByLabel('春天.zip 下载直链')).toHaveValue(pack.public_url)
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.getByRole('button', { name: '复制直链' }).click()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(pack.public_url)
  await expect(page.getByText(/请选择 ZIP/)).toBeVisible()
  await input.setInputFiles(file)
  await expect(page.getByText(/同名资源包已存在/)).toBeVisible()
  expect(uploads).toBe(2)
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  const more = page.getByRole('button', { name: /春天.zip 的更多操作/ })
  await more.click()
  const download = page.waitForEvent('download')
  await page.getByRole('menuitem', { name: '下载' }).click()
  expect((await download).suggestedFilename()).toBe(pack.file_name)
  await more.click()
  await page.getByRole('menuitem', { name: '删除' }).click()
  await expect(page.getByRole('dialog')).toContainText('删除资源包')
  expect(present).toBe(true)
  await page.getByRole('dialog').getByRole('button', { name: '删除' }).click()
  await expect(page.getByText('还没有资源包。')).toBeVisible()
  expect(present).toBe(false)
})
