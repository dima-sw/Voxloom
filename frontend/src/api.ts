import { localizeError } from './locales/errors'
import type { Source } from './Player'

export interface Voice {
  id: string; name: string; description: string; tags: string[]; language: string; languages: string[]
  type: 'clone' | 'design'; url: string; created_at: string; model: string; transcript: string
  authorized: boolean; metadata: {noise_db?: number; clipped_pct?: number; duration?: number; seed?: number}
}
export interface Result {
  id: string; url: string; duration: number; sample_rate: number; seed: number | null
  seconds: number; rtf: number; load_seconds: number; peak_vram: number; peak_ram: number; size: number
  text: string; created_at: string; model?: string; language?: string; device?: string; precision?: string
  kind: string; job_id?: string; segments?: number; noise_db?: number; clipped_pct?: number
  pronunciation_variant?: 'original' | 'dictionary'
}
export interface Speech {
  text: string; language: string; model: string; voice_id: string | null; style: string; seed: number | null
  precision: string; device: string; steps: number; cfg: number; variants: number; enhanced: boolean; stream: boolean
  pronunciation?: boolean
}
export interface Job {
  id: string; kind: string; text: string; created_at: string; params: Partial<Speech> & {audio_id?: string}
  status: 'queued' | 'running' | 'done' | 'error' | 'cancelled'; progress: number; results: Result[]
  error?: string | null; detail?: any
}
export interface Model {
  id: string; name: string; size: number; downloaded: number; installed: boolean; path: string
  license: string; languages: string[]; capabilities: string[]; revision: string; repo: string
  installed_at: string | null; vram: number
}
export interface Status {
  gpu: string; cuda: boolean; driver: string; compute_cap: string; vram_used: number; vram_total: number
  gpu_util: number; temp: number | null; cpu_util: number; ram_used: number; ram_total: number
  loaded: string | null; offline: boolean; version: string
}
export interface Common {
  listen: (source: Source | null) => void; onError: (message: string) => void
  voices: Voice[]; jobs: Job[]
}

export const pending = (job: Job) => job.status === 'running' || job.status === 'queued'
export const source = (audio: Result, autoplay = true): Source => ({
  url: audio.url, id: audio.id, title: audio.text,
  subtitle: [audio.model || audio.kind, audio.sample_rate / 1000 + ' kHz'].join(' · '), autoplay,
})

export async function api<T = unknown>(path: string, body?: object, method?: string): Promise<T> {
  const form = body instanceof FormData
  const res = await fetch('/api' + path, {
    method: method || (body ? 'POST' : 'GET'),
    headers: form || !body ? {} : { 'Content-Type': 'application/json' },
    body: form ? body : body ? JSON.stringify(body) : undefined
  })
  const json = res.headers.get('Content-Type')?.includes('application/json')
  if (!res.ok) {
    const err = json ? (await res.json()).detail : await res.text()
    throw new Error(Array.isArray(err) ? err.map(e => e.loc.join('.') + ' — ' + e.msg).join(' · ') : localizeError(err || res.statusText))
  }
  return (json ? await res.json() : await res.blob()) as T
}

export function download(blob: Blob, name: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 60000)
}
