import { expect, test } from '@playwright/test'

test('choose a public ZIP, edit a signed external URL, and clear it without rewriting other properties', async ({ page }) => {
  const server = {
    id: 1, name: '资源测试服', server_type: 'vanilla', mc_version: '1.21.8', loader_version: '',
    status: 'running', min_memory: '1G', max_memory: '2G', port: 25565, protected: false,
    group_id: null, extra_jvm_args: '', java_path_override: '', startup_commands: [], start_command_override: '', mcdr_language: '',
  }
  const sha1 = 'b'.repeat(40)
  const url = 'https://panel.example/game/api/resource-packs/public/' + sha1 + '/Spring.zip'
  const pack = { file_name: 'Spring.zip', public_url: url, sha1 }
  const properties: Record<string,string> = { 'resource-pack': 'https://other.example/old.zip', 'resource-pack-sha1': 'a'.repeat(40),
    'require-resource-pack': 'false', motd: 'demo' }
  const saves: Array<{properties:Record<string,string>;resource_pack_file?:string}> = []
  const writes: string[] = []
  await page.addInitScript(() => {
    localStorage.setItem('mcpanel:auth-token', 'test')
    localStorage.setItem('mcpanel:last-page', 'servers')
  })
  await page.route(u => u.pathname.startsWith('/api/'), async route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (request.method() !== 'GET') writes.push(path)
    let json: unknown = {}
    if (path.endsWith('/bootstrap')) json = { needs_setup:false }
    else if (path.endsWith('/me')) json = { id:1, role:'admin', verified:true, username:'admin' }
    else if (path === '/api/servers') json = [server]
    else if (path === '/api/servers/1') json = server
    else if (path.endsWith('/versions')) json = { versions: ['1.21.8'] }
    else if (path.endsWith('/groups')) json = []
    else if (path.endsWith('/settings')) json = { java_installs: [] }
    else if (path === '/api/resource-packs') json = [pack]
    else if (path.endsWith('/properties')) {
      if (request.method() === 'PATCH') {
        const body = request.postDataJSON()
        saves.push(body)
        Object.assign(properties, body.properties)
      }
      json = { properties }
    }
    await route.fulfill({ json })
  })
  await page.goto('/')
  const dialog = page.getByRole('dialog')
  const select = dialog.getByRole('combobox', { name: '资源包目标' })
  async function open() {
    await page.getByRole('button', { name:/资源测试服 的更多操作/ }).click()
    await page.getByRole('menuitem', { name: '编辑实例' }).click()
    await dialog.getByRole('tab', { name: '服务器属性' }).click()
    await expect(select).toBeEnabled()
  }
  async function choose(option: string) {
    await select.click()
    await page.getByRole('option', { name: option, exact: true }).click()
  }
  const save = dialog.getByRole('button', { name: '保存', exact: true })
  await open()
  await expect(dialog.getByLabel('资源包直链')).toHaveValue('https://other.example/old.zip')
  await choose('Spring.zip')
  await expect(dialog.getByLabel('玩家下载直链')).toHaveValue(url)
  await dialog.getByRole('switch', { name: '强制使用资源包' }).click()
  await dialog.getByRole('tab', { name: '基本' }).click()
  await save.click()
  await expect(dialog).toHaveCount(0)
  expect(saves[0]).toEqual({ resource_pack_file: 'Spring.zip', properties: { 'resource-pack': url, 'resource-pack-sha1': sha1, 'require-resource-pack': 'true' } })
  await open()
  await expect(select).toContainText('Spring.zip')
  await choose('自定义直链')
  await dialog.getByLabel('资源包直链').fill('not-a-url')
  await save.click()
  await expect(page.getByText(/请填写有效的 HTTP/)).toBeVisible()
  expect(writes).toEqual(['/api/servers/1/properties'])
  const external = 'https://cdn.example/file?sig=ok&name=demo.zip'
  await dialog.getByLabel('资源包直链').fill(external)
  await save.click()
  await expect(dialog).toHaveCount(0)
  expect(saves[1]).toEqual({ properties: { 'resource-pack': external, 'resource-pack-sha1': '' } })
  await open()
  await choose('不使用资源包')
  await save.click()
  await expect(dialog).toHaveCount(0)
  expect(saves[2].properties['resource-pack']).toBe('')
  expect(saves[2].properties['require-resource-pack']).toBe('false')
  await open()
  await expect(select).toContainText('不使用资源包')
  await save.click()
  await expect(dialog).toHaveCount(0)
  expect(saves).toHaveLength(3)
})
