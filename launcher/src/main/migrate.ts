import { app } from 'electron'
import { cpSync, existsSync, renameSync } from 'node:fs'
import { join } from 'node:path'

export function copyOldData(from: string, to: string): boolean {
  const old = join(from, 'overlay')
  const target = join(to, 'overlay')
  if (!existsSync(old) || existsSync(target)) return false
  cpSync(old, `${target}.part`, { recursive: true })
  if (existsSync(join(from, 'launcher.json'))) cpSync(join(from, 'launcher.json'), join(to, 'launcher.json'))
  renameSync(`${target}.part`, target)
  return true
}

export function adoptOldData(): boolean {
  if (!app.isPackaged || process.env.RITUAL_DATA_DIR) return false
  try {
    return copyOldData(join(app.getPath('appData'), 'Ritual Overlay'), app.getPath('userData'))
  } catch (e) {
    console.error('Could not copy the old settings:', e)
    return false
  }
}
