import { useEffect, useRef, useState } from 'react'
import { AudioLines, Download, FileUp, LoaderCircle, Play, SlidersHorizontal } from 'lucide-react'
import { api, download, source, type Job, type Result } from './api'
import { defaults, Effects } from './Effects'
import { useApp } from './main'
import type { Source } from './Player'
import { clock, fileSize, IconButton, Modal, Select, useText } from './ui'

export function ExportDialog({ item }: {item: Source}) {
  const { exportFile, onError } = useApp()
  const t = useText()
  const [format, setFormat] = useState('wav')
  const [rate, setRate] = useState('')
  const [bitrate, setBitrate] = useState('')
  const [effects, setEffects] = useState(defaults)
  const [busy, setBusy] = useState(false)
  const close = () => { if (!busy) exportFile(null) }
  async function render() {
    if (!item.id) return
    setBusy(true)
    try {
      const file = await api<Blob>('/audio/' + item.id + '/export', {format, sample_rate:rate ? +rate : null, bitrate:bitrate ? +bitrate : null, effects})
      download(file, 'LocalVoice-' + item.id.slice(0,8) + '.' + format)
      exportFile(null)
    } catch (e) { onError((e as Error).message) } finally { setBusy(false) }
  }
  return <Modal title={t("export_audio_5b1594a5")} onClose={close}>
    <form className="stack" onSubmit={e => { e.preventDefault(); void render() }}>
      <p className="ellipsis" title={item.title}>{item.title}</p>
      <div className="pair">
        <label>{t("format_d78ef26e")}<Select value={format} onChange={e => { setFormat(e.target.value); setBitrate('') }}>
          {['wav','mp3','flac','ogg'].map(f => <option value={f} key={f}>{f.toUpperCase()}</option>)}
        </Select></label>
        <label>{t("sample_rate_4093a56d")}<Select value={rate} onChange={e => { setRate(e.target.value); setBitrate('') }}>
          <option value="">{t("original_d8a30f33")}</option>{[16000,22050,24000,32000,44100,48000].map(r => <option key={r} value={r}>{r / 1000} kHz</option>)}
        </Select></label>
      </div>
      {(format === 'mp3' || format === 'ogg') && <label>Bitrate (kbps)
        <input type="number" min={8} max={320} step={1} placeholder={t("automatic_dce6f0be")} value={bitrate} onChange={e => setBitrate(e.target.value)} />
        <small>{t("available_bitrates_depend_on_the_format_an_39eae8c2")}</small></label>}
      <details><summary>{t("export_effects_b2f56e2c")}</summary><Effects value={effects} onChange={setEffects} /></details>
      <button className="primary" disabled={busy || !item.id}>{busy ? <LoaderCircle className="spin" /> : <Download />}{t("download_c258cb1b")}</button>
    </form>
  </Modal>
}

export function Files() {
  const { page, jobs, current, listen, exportFile, onError, submitted } = useApp()
  const t = useText()
  const editing = page === 'editor'
  const picker = useRef<HTMLInputElement>(null)
  const [files, setFiles] = useState<Result[]>([])
  const [selected, setSelected] = useState(current?.id || '')
  const [effects, setEffects] = useState(defaults)
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const audio = files.find(item => item.id === selected)
  const completions = jobs.filter(j => j.status === 'done' && j.results.length > 0).length
  useEffect(() => {
    let cancelled = false
    api<Result[]>('/audio').then(values => { if (!cancelled) setFiles(values) }).catch(e => { if (!cancelled) onError(e.message) })
    return () => { cancelled = true }
  }, [completions, onError])
  async function ingest(file: File) {
    setBusy(true)
    const form = new FormData()
    form.set('file', file)
    try {
      const added = await api<Result>('/audio/import', form)
      setFiles(old => [added, ...old])
      setSelected(added.id)
      listen(source(added, false))
    } catch (e) { onError((e as Error).message) } finally { setBusy(false) }
  }
  async function edit() {
    if (!audio) return
    setBusy(true)
    try { submitted(await api<Job>('/audio/' + audio.id + '/edit', {effects})) }
    catch (e) { onError((e as Error).message) } finally { setBusy(false) }
  }
  return <div className={editing ? 'split' : 'stack'}>
    <section className="card stack align-top">
      <div className="row spread wrap">
        <input ref={picker} type="file" accept="audio/*,video/*,.flac,.mkv,.webm" style={{display:'none'}}
          onChange={e => { const f=e.target.files?.[0]; e.target.value=''; if (f) void ingest(f) }} />
        <input type="search" className="flex" aria-label={t("search_files_44767d43")} placeholder={t("search_audio_files_c6bfd61d")} value={query} onChange={e => setQuery(e.target.value)} />
        <button className="outline" disabled={busy} onClick={() => picker.current?.click()}>{busy ? <LoaderCircle className="spin" /> : <FileUp />}{t("import_83b52103")}</button>
      </div>
      {!files.length && <div className="empty row"><AudioLines /><p>{t("import_a_file_or_generate_a_track_with_a_s_fedaf2ac")}</p></div>}
      {files.filter(item => item.text?.toLowerCase().includes(query.toLowerCase())).map(item => <article key={item.id} className={'row result file-row ' + (selected === item.id ? 'chosen' : '')}>
        <IconButton label={t("play_78f483c0")} onClick={() => { setSelected(item.id); listen(source(item)) }}><Play /></IconButton>
        <button className="flex file-title" onClick={() => { setSelected(item.id); listen(source(item,false)) }}>
          <b className="ellipsis" title={item.text}>{item.text}</b><small>{clock(Math.round(item.duration))} · {item.sample_rate / 1000} kHz · {fileSize(item.size)}</small>
        </button>
        <IconButton label={t("export_e472f62b")} onClick={() => exportFile(source(item))}><Download /></IconButton>
      </article>)}
    </section>
    {editing && <form className="card stack align-top" onSubmit={e => { e.preventDefault(); void edit() }}>
      <h2 className="row"><SlidersHorizontal />{t("post_production_e2ba1f1c")}</h2>
      <label>{t("source_0093320c")}<Select value={selected} onChange={e => { setSelected(e.target.value); const match = files.find(item => item.id === e.target.value); if (match) listen(source(match,false)) }}>
        <option value="">{t("select_file_8557d2ed")}</option>{files.map(item => <option key={item.id} value={item.id}>{item.text}</option>)}
      </Select></label>
      <Effects value={effects} onChange={setEffects} />
      <button className="primary" disabled={busy || !audio}>{t("render_new_track_ffc80e0d")}</button>
    </form>}
  </div>
}
