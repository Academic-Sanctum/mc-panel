import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'

test('管理员可管理个人密钥，查阅接口并下载完整文档', async ({ page }) => {
  const secret = 'mcp_test_value_only_shown_once'
  let enabled = false
  let rotations = 0
  await page.addInitScript(() => {
    localStorage.setItem('mcpanel:auth-token', 'owner-session')
    localStorage.setItem('mcpanel:last-page', 'settings')
  })
  await page.route(url => url.pathname.startsWith('/api/'), async route => {
    const request = route.request()
    const { pathname, searchParams } = new URL(request.url())
    let json: unknown = {}
    if (pathname.endsWith('/bootstrap')) json = { needs_setup: false }
    if (pathname.endsWith('/me')) json = { id: 1, username: 'owner', role: 'owner', verified: true }
    if (pathname === '/api/settings') json = { java_installs: [] }
    if (pathname === '/api/settings/runtime') json = { processes: [], queued: [], status: 'stopped' }
    if (pathname.startsWith('/api/admin-api/')) {
      expect(request.headers().authorization).toBe('Bearer owner-session')
      expect(request.url()).not.toContain(secret)
    }
    if (pathname === '/api/admin-api/key') {
      if (request.method() === 'POST') {
        if (enabled) {
          expect(searchParams.get('replace')).toBe('true')
          rotations++
        }
        enabled = true
      }
      if (request.method() === 'DELETE') enabled = false
      json = { enabled, suffix: enabled ? secret.slice(-6) : null, created_at: null,
        key: request.method() === 'POST' ? secret : undefined }
    }
    if (pathname === '/api/admin-api/docs') {
      json = {
        guide: ['密钥权限上限为 admin'], example: 'curl …',
        operations: [
          { method: 'GET', path: '/api/servers', group: '实例', title: '列出实例', access: '支持密钥', params: [] },
          { method: 'POST', path: '/api/groups', group: '互联组', title: '创建互联组', access: '支持密钥',
            params: [{ name: 'name', source: '正文', kind: 'string', required: true }], body: 'application/json' },
        ],
      }
    }
    if (pathname === '/api/admin-api/docs.md') {
      return route.fulfill({ contentType: 'text/markdown', body: '# MC Panel\nGET /api/servers\nPOST /api/groups' })
    }
    await route.fulfill({ json })
  })

  await page.goto('/')
  await page.getByRole('tab', { name: '管理 API' }).click()
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await button('创建密钥').click()
  await expect(page.getByLabel('完整密钥')).toHaveValue(secret)
  await button('我已保存').click()
  await expect(page.getByLabel('完整密钥')).toHaveCount(0)
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain(secret)
  await button('重新生成').click()
  await page.getByRole('alertdialog').getByRole('button', { name: '重新生成' }).click()
  await button('我已保存').click()
  expect(rotations).toBe(1)
  await page.setViewportSize({ width: 390, height: 844 })
  await button('查看文档').click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('searchbox').fill('POST /api/groups')
  await expect(dialog.getByText('列出实例')).toHaveCount(0)
  await dialog.getByText('创建互联组').click()
  await expect(dialog.getByText('name', { exact: true })).toBeVisible()
  const download = page.waitForEvent('download')
  await dialog.getByRole('button', { name: '下载 Markdown' }).click()
  const file = await download
  expect(file.suggestedFilename()).toBe('mc-panel-api.md')
  expect(await readFile(await file.path(), 'utf8')).toContain('GET /api/servers')
  await page.keyboard.press('Escape')
  await button('撤销密钥').click()
  await button('确认撤销').click()
  await expect(button('创建密钥')).toBeVisible()
  expect(enabled).toBe(false)
})
