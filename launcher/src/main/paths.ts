import { app } from 'electron'
import { existsSync } from 'node:fs'
import { join } from 'node:path'

const REPO = join(app.getAppPath(), '..')

export const DATA_DIR =
  process.env.RITUAL_DATA_DIR ?? (app.isPackaged ? join(app.getPath('userData'), 'overlay') : REPO)

export const CONFIG_FILE = join(DATA_DIR, 'config.yaml')
export const ICON_DIR = join(DATA_DIR, 'data', 'icons')
export const PRICES_FILE = join(DATA_DIR, 'cache', 'prices.json')

export const ROUTE_IMAGE = join(DATA_DIR, 'cache', 'route.jpg')

export const WEALTH_FILE = join(DATA_DIR, 'cache', 'wealth.json')

export const CONFIG_EXAMPLE = app.isPackaged
  ? join(process.resourcesPath, 'config.example.yaml')
  : join(REPO, 'config.example.yaml')

export const IMAGE_DIR = app.isPackaged
  ? join(process.resourcesPath, 'images')
  : join(app.getAppPath(), 'resources')

export function engineCommand(): { file: string; args: string[]; cwd: string } {
  if (app.isPackaged) {
    const dir = join(process.resourcesPath, 'engine')
    return { file: join(dir, 'ritual-engine.exe'), args: [], cwd: dir }
  }
  const venv = [join(REPO, '.venv', 'Scripts', 'python.exe'), join(REPO, '.venv', 'bin', 'python')]
  const python = process.env.RITUAL_PYTHON ?? venv.find((p) => existsSync(p)) ?? 'python'
  return { file: python, args: ['-m', 'ritual'], cwd: REPO }
}
