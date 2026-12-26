import { execFileSync, spawn } from 'node:child_process'
import { createReadStream, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { basename, join } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'

const [setup, next] = process.argv.slice(2)
const PORT = 8123
const DEBUG_PORT = 9223
const newVersion = /^version: (.+)$/m.exec(readFileSync(join(next, 'latest.yml'), 'utf8'))[1].trim()
const programs = join(process.env.LOCALAPPDATA, 'Programs')
const config = join(process.env.APPDATA, 'Lantern', 'overlay', 'config.yaml')

const server = createServer((req, res) => {
  const file = join(next, basename(new URL(req.url, 'http://x').pathname))
  console.log('  request', basename(file))
  if (!existsSync(file)) return void res.writeHead(404).end()
  res.writeHead(200, { 'content-length': statSync(file).size })
  createReadStream(file).pipe(res)
}).listen(PORT, '127.0.0.1')

const powershell = (cmd) => execFileSync('powershell', ['-NoProfile', '-Command', cmd], { encoding: 'utf8' }).trim()
const appDir = () => {
  const dir = readdirSync(programs).find((d) => existsSync(join(programs, d, 'Lantern.exe')))
  if (!dir) throw new Error('Lantern.exe is not installed')
  return join(programs, dir)
}
const version = () => powershell(`(Get-Item '${join(appDir(), 'Lantern.exe')}').VersionInfo.ProductVersion`)
const running = () => execFileSync('tasklist', ['/fi', 'imagename eq Lantern.exe'], { encoding: 'utf8' }).includes('Lantern.exe')

async function until(what, seconds, test) {
  for (let i = 0; i < seconds; i++) {
    try {
      if (await test()) return
    } catch { }
    await sleep(1000)
  }
  throw new Error(`timed out: ${what}`)
}

async function inWindow(expression) {
  const pages = await (await fetch(`http://127.0.0.1:${DEBUG_PORT}/json`)).json()
  const ws = new WebSocket(pages.find((p) => p.type === 'page').webSocketDebuggerUrl)
  await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = fail })
  const answer = new Promise((ok) => {
    ws.onmessage = (m) => ok(JSON.parse(m.data))
    ws.onclose = () => ok({})
  })
  ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression, awaitPromise: true, returnByValue: true } }))
  const value = (await answer).result?.result?.value
  ws.close()
  return value
}

async function installCurrent() {
  execFileSync(setup, ['/S'])
  writeFileSync(join(appDir(), 'resources', 'app-update.yml'),
    `provider: generic\nurl: http://127.0.0.1:${PORT}\nupdaterCacheDirName: lantern-updater\n`)
  console.log('installed', version())
  if (version().startsWith(newVersion)) throw new Error('the current build is not older')
  spawn(join(appDir(), 'Lantern.exe'), [`--remote-debugging-port=${DEBUG_PORT}`], { detached: true, stdio: 'ignore' }).unref()
  let last = ''
  await until('update downloaded', 120, async () => {
    const s = JSON.stringify(await inWindow('window.ritual.getUpdate()'))
    if (s !== last) console.log(' ', (last = s))
    return s.includes('"ready"')
  })
}

mkdirSync(join(config, '..'), { recursive: true })
writeFileSync(config, 'thresholds:\n  highlight: 3 ex\n')

await installCurrent()
await inWindow('void window.ritual.installUpdate()')
await until('new version installed by the button', 120, () => version().startsWith(newVersion))
await until('launcher started again', 60, running)
console.log('ok   the button updates and restarts')
await sleep(5000)
execFileSync(join(appDir(), 'Lantern.exe'), ['--quit'])
await until('launcher closed', 30, () => !running())

rmSync(join(process.env.LOCALAPPDATA, 'lantern-updater'), { recursive: true, force: true })
await installCurrent()
execFileSync(join(appDir(), 'Lantern.exe'), ['--quit'])
await until('new version installed on quit', 120, () => version().startsWith(newVersion))
console.log('ok   quitting installs the update')
if (!readFileSync(config, 'utf8').includes('3 ex')) throw new Error('config.yaml was changed')
console.log('ok   settings survive updates')
server.close()
process.exit(0)
