import { localizeError } from './locales/errors'
import { createRoot } from 'react-dom/client'
import { useState, useEffect, useRef, useCallback, useContext, createContext } from 'react'
import { Activity, AudioLines, BookOpen, Boxes, ChevronRight, CircleCheck, CircleX, FileAudio, FolderOpen, Gauge, History, Languages, LayoutDashboard, ListMusic, LockKeyhole, Mic, PanelLeft, PanelRight, Radio, Settings2, SlidersHorizontal, Sparkles, Speech, UsersRound, Waves, X } from 'lucide-react'
import { api, pending, source, type Job, type Model, type Result, type Speech as SpeechParams, type Status, type Voice } from './api'
import { IconButton, Language, useStored, useText } from './ui'
import { Player, type Source } from './Player'
import { Compose, HistoryList } from './Compose'
import { Clone, Library, VoiceForm } from './Voices'
import { ExportDialog, Files } from './Files'
import { System, Bench, Overview } from './System'
import { Studio } from './Studio'
import { Dubbing } from './Dubbing'
import { Conversion } from './Conversion'
import './base.css'
import './layout.css'

const pages = {
  overview: [LayoutDashboard, 'Panoramica', 'Overview'],
  tts: [AudioLines, 'Sintesi vocale', 'Text to speech'],
  design: [Sparkles, 'Voice Design', 'Voice design'],
  clone: [Mic, 'Clona voce', 'Voice cloning'],
  changer: [Waves, 'Cambia voce', 'Voice changer'],
  studio: [SlidersHorizontal, 'Studio', 'Studio'],
  audiobooks: [BookOpen, 'Audiolibri', 'Audiobooks'],
  dubbing: [Speech, 'Doppiaggio', 'AI dubbing'],
  editor: [Radio, 'Editor audio', 'Audio editor'],
  voices: [UsersRound, 'Le mie voci', 'My voices'],
  projects: [FolderOpen, 'Progetti', 'Projects'],
  history: [History, 'Cronologia', 'History'],
  files: [FileAudio, 'File audio', 'Audio files'],
  models: [Boxes, 'Modelli AI', 'AI models'],
  bench: [Gauge, 'Benchmark Lab', 'Benchmark Lab'],
  gpu: [Activity, 'Monitor GPU', 'GPU monitor'],
  settings: [Settings2, 'Impostazioni', 'Settings']
} as const
export type Page = keyof typeof pages
const groups: [string, string, Page[]][] = [
  ['', '', ['overview']], ['Crea', 'Create', ['tts', 'design', 'clone', 'changer']],
  ['Produzione', 'Production', ['studio', 'audiobooks', 'dubbing', 'editor']],
  ['Libreria', 'Library', ['voices', 'projects', 'history', 'files']],
  ['Sistema', 'System', ['models', 'bench', 'gpu', 'settings']]
]
export const initial: SpeechParams = { text: '', style: '', language: 'auto', model: 'voxcpm2', seed: null,
  voice_id: null, device: 'cuda', precision: 'bf16', steps: 10, cfg: 2, variants: 1, enhanced: false, stream: false, pronunciation: false }

function useData() {
  const [language, setLanguage] = useStored<'it'|'en'>('lang', 'en')
  const [page, go] = useState<Page>('tts')
  const [jobs, setJobs] = useState<Job[]>([])
  const [voices, setVoices] = useState<Voice[]>([])
  const [models, setModels] = useState<Model[]>([])
  const [status, setStatus] = useState<Status>()
  const [current, listen] = useState<Source | null>(null)
  const [profile, saveProfile] = useState<Result | Voice | null>(null)
  const [output, exportFile] = useState<Source | null>(null)
  const [draft, setDraft] = useStored('speech', initial)
  const [design, setDesign] = useStored('design', { ...initial, variants: 2 })
  const [notice, setNotice] = useState<{ message: string, error: boolean }>()
  const [disconnected, disconnect] = useState(false)
  const previous = useRef<Map<string, string>>(new Map())
  const watched = useRef(new Set<string>())
  const notify = useCallback((message: string) => setNotice({ message, error: false }), [])
  const onError = useCallback((message: string) => setNotice({ message: localizeError(message), error: true }), [])
  const refresh = useCallback(async () => {
    try { setVoices(await api<Voice[]>('/voices')) } catch (e) { onError((e as Error).message) }
  }, [onError])
  useEffect(() => {
    if (!notice || notice.error) return
    const id = setTimeout(() => setNotice(undefined), 4500)
    return () => clearTimeout(id)
  }, [notice])
  useEffect(() => {
    let closed = false, timer: number, monitor: number
    refresh()
    const pollSystem = async () => {
      try {
        const [stats, catalog] = await Promise.all([api<Status>('/system/status'), api<Model[]>('/models')])
        if (!closed) { setStatus(stats); setModels(catalog) }
      } catch { if (!closed) setStatus(undefined) }
      finally { if (!closed) monitor = window.setTimeout(pollSystem, 2400) }
    }
    const poll = async () => {
      let delay = 2000
      try {
        const list = await api<Job[]>('/jobs')
        if (closed) return
        setJobs(list)
        disconnect(false)
        for (const job of list) {
          if (pending(job)) { delay = 650; continue }
          const last = previous.current.get(job.id)
          if (last !== 'queued' && last !== 'running' && !watched.current.has(job.id)) continue
          watched.current.delete(job.id)
          if (job.error) onError(job.error)
          else if (job.status === 'done') {
            if (job.results[0]) listen(source(job.results[0], false))
            else notify(typeof job.detail === 'string' ? job.detail : job.text + ' ✓')
          }
        }
        previous.current = new Map(list.map(j => [j.id, j.status]))
      } catch { if (!closed) disconnect(true) }
      finally { if (!closed) timer = window.setTimeout(poll, delay) }
    }
    pollSystem()
    poll()
    return () => { closed = true; clearTimeout(timer); clearTimeout(monitor) }
  }, [refresh, notify, onError])
  function submitted(job: Job) {
    watched.current.add(job.id)
    setJobs(old => [job, ...old.filter(x => x.id !== job.id)])
  }
  function useVoice(voice: Voice) {
    setDraft(old => ({ ...old, model: 'voxcpm2', voice_id: voice.id, enhanced: false,
      ...(old.model === 'kokoro' ? { device: 'cuda', precision: 'bf16' } : {}) }))
    go('tts')
  }
  return { language, setLanguage, page, go, jobs, voices, models, status, current, listen, output, exportFile,
    draft, setDraft, design, setDesign, notice, setNotice, disconnected, notify, onError, refresh, submitted, useVoice, profile, saveProfile }
}

const Context = createContext<ReturnType<typeof useData> | null>(null)
export function useApp() { return useContext(Context)! }

function Shell() {
  const { language, setLanguage, page, go, jobs, voices, models, listen, status, current, output, exportFile, notice, setNotice,
    disconnected, onError, profile } = useApp()
  const [collapsed, setCollapsed] = useStored('collapsed', false)
  const [width, setWidth] = useStored('panel', 338)
  const t = useText()
  const main = useRef<HTMLElement>(null)
  useEffect(() => {
    document.documentElement.lang = language
    main.current?.scrollTo(0, 0)
  }, [page, language])
  const active = jobs.filter(pending)
  const group = groups.find(g => g[2].includes(page))!
  const title = t(pages[page][1], pages[page][2])
  const compact = collapsed || false
  return <div className={'shell ' + (compact ? 'compact' : '')} style={{ '--right': width + 'px' } as React.CSSProperties}>
    <aside className="sidebar">
      <div className="brand row"><img width={35} height={35} src="/mark.svg" alt="" /><span>LocalVoice <em>Studio</em></span></div>
      <nav>
        {groups.map(([it, en, links]) => <section key={it}>
          {it && <h3>{t(it, en)}</h3>}
          {links.map(key => {
            const [Icon, it, en] = pages[key]
            return <button key={key} aria-label={t(it, en)} title={t(it, en)} aria-current={page === key ? 'page' : undefined}
              onClick={() => go(key)}><Icon /><span>{t(it, en)}</span></button>
          })}
        </section>)}
      </nav>
      {status && <button className="gpu" onClick={() => go('gpu')} title={status.gpu}>
        <span className="row"><i className="dot" /><b className="ellipsis">{status.gpu.replace('NVIDIA GeForce ', '')}</b></span>
        {status.cuda && <><progress max={status.vram_total} value={status.vram_used} />
        <small className="row spread"><span>VRAM</span><span>{(status.vram_used/1024).toFixed(1)} / {Math.round(status.vram_total/1024)} GB</span></small></>}
      </button>}
    </aside>
    <header className="row spread">
      <div className="row">
        <IconButton label={t("toggle_sidebar_1d6aa2aa")} onClick={() => setCollapsed(!compact)}><PanelLeft /></IconButton>
        <span className="divider" />
        {group[0] && <><span className="muted">{t(group[0], group[1])}</span><ChevronRight className="muted tiny" /></>}
        <b>{title}</b>
      </div>
      <div className="row">
        <button className="local" onClick={() => go('settings')}><LockKeyhole className="tiny" />
          {disconnected ? t("disconnected_21703ea6") : !status ? '…' : status.offline ? 'Offline' : t("local_33da474c")}
        </button>
        <button onClick={() => go('history')} title={t("job_queue_20bca4f0")}><ListMusic />{t("queue_e830d030")}<b className="count">{active.length}</b></button>
        <span className="divider" />
        <button onClick={() => setLanguage(language === 'it' ? 'en' : 'it')} title={t("passa_all_italiano_71d9f71c")}><Languages />{language.toUpperCase()}</button>
      </div>
    </header>
    <main ref={main}>
      <div className="content" key={page}>
        <div className="row spread heading">
          <h1>{title}</h1>
          {(page === 'tts' || page === 'design') && <label className="row resize" title={t("panel_width_d0ed0293")}>
            <PanelRight /><input type="range" min="290" max="450" value={width} onChange={e => setWidth(+e.target.value)} />
          </label>}
        </div>
        {disconnected && <p className="card error">{t("server_unreachable_check_start_cmd_reconne_79bb98a1")}</p>}
        {(page === 'tts' || page === 'design') && <Compose />}
        {page === 'voices' && <Library />}
        {page === 'clone' && <Clone />}
        {(page === 'studio' || page === 'audiobooks' || page === 'projects') && <Studio mode={page} jobs={jobs} voices={voices} listen={listen} onError={onError} />}
        {page === 'changer' && <Conversion />}
        {page === 'dubbing' && <Dubbing jobs={jobs} voices={voices} listen={listen} onError={onError}
          speechReady={models.some(m => m.id === 'voxcpm2' && m.installed)} cuda={status?.cuda !== false} openModels={() => go('models')} />}
        {page === 'history' && <HistoryList />}
        {(page === 'files' || page === 'editor') && <Files />}
        {(page === 'models' || page === 'gpu' || page === 'settings') && <System />}
        {page === 'bench' && <Bench />}
        {page === 'overview' && <Overview />}
      </div>
    </main>
    <Player source={current} onExport={() => exportFile(current)} onError={onError} />
    {profile && <VoiceForm item={profile} />}
    {output && <ExportDialog item={output} />}
    {notice && <div role="alert" className={'notice row ' + (notice.error ? 'error' : 'good')}>
      {notice.error ? <CircleX /> : <CircleCheck />}<span className="break flex">{notice.message}</span>
      <IconButton label={t("close_3496b1fc")} onClick={() => setNotice(undefined)}><X /></IconButton>
    </div>}
  </div>
}

function App() {
  const state = useData()
  return <Context.Provider value={state}><Language.Provider value={state.language}><Shell /></Language.Provider></Context.Provider>
}
createRoot(document.getElementById('root')!).render(<App />)
