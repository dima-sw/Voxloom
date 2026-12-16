import { useEffect, useState } from 'react'
import { Activity, Archive, AudioLines, Boxes, CircleStop, Cpu, Download, FileUp, Gauge, LockKeyhole, Mic, Play, ShieldCheck, Sparkles } from 'lucide-react'
import { api, download, pending, source, type Job, type Model, type Result } from './api'
import { initial, useApp } from './main'
import { fileSize, IconButton, Modal, Ribbons, Select, useText } from './ui'
import benchmarkCases from '../../docs/benchmark_cases.json'

function JobStatus({ job }: {job: Job}) {
  const { onError } = useApp()
  const t = useText()
  return <section className="stack field model-status">
    <div className="row spread"><strong>{job.text}</strong>
      {pending(job) && <IconButton label={t("cancel_996ca55b")} onClick={() => api('/jobs/'+job.id+'/cancel',{}).catch(e => onError(e.message))}><CircleStop /></IconButton>}</div>
    {pending(job) && <progress max={100} value={job.progress || undefined} aria-label={t("progress_3eb3095c")} />}
    {job.error && <small className="error">{job.error}</small>}
    {job.status === 'cancelled' && <small>{t("operation_cancelled_124d7078")}</small>}
    {job.status === 'done' && <small className="good">{typeof job.detail?.archive === 'string' ? job.detail.archive : t("completed_5ecbe2b0")}</small>}
  </section>
}

function ModelCard({model}: {model: Model}) {
  const { jobs, status, submitted, onError } = useApp()
  const t = useText()
  const [dialog, setDialog] = useState<'import'|'delete'|'configure'|'archive'>()
  const [path, setPath] = useState('')
  const [busy, setBusy] = useState(false)
  const job = jobs.find(j => j.params.model === model.id && ['archive','configure','delete','download','import','load','unload','verify'].includes(j.kind))
  async function act(action: string) {
    setBusy(true)
    try {
      const queued = await api<Job>('/models/' + action, {model:model.id,...(path.trim() && ['import','archive','configure'].includes(action) ? {path:path.trim()} : {})})
      submitted(queued)
      setDialog(undefined)
      setPath('')
    } catch (e) { onError((e as Error).message) } finally { setBusy(false) }
  }
  const offline = status?.offline !== false
  const working = busy || !!job && pending(job)
  const confirmations = { import: t("import_snapshot_03361c0e"), archive:t("archive_model_2d53cfd3"),
    configure:t("model_folder_f03f2fc7"),delete:t("delete_model_f38c99bc") }
  return <article className="card stack model-card">
    <div className="row"><span className="cover selected"><Boxes /></span>
      <div className="flex"><h2>{model.name}</h2><small>{model.license} · {model.languages.join(' / ').toUpperCase()} · {fileSize(model.size)}</small></div>
      <span className={'badge ' + (model.installed ? 'good' : '')}>{model.installed ? t("installed_3338a4b4") : t("not_installed_c12b453e")}</span>
    </div>
    <div className="row wrap chips">{model.capabilities.map(c => <span className="badge" key={c}>{c.replaceAll('_',' ')}</span>)}</div>
    <small className="break">{model.path}</small>
    <div className="row spread"><small>{model.vram ? 'VRAM ≈ ' + Math.round(model.vram / 1024) + ' GB' : 'CPU · ONNX'}</small>
      <small title={model.revision}>{model.revision.length === 40 ? model.revision.slice(0,8) : model.revision}</small></div>
    {!model.installed && model.downloaded > 0 && <div className="stack field">
      <small>{fileSize(model.downloaded)} / {fileSize(model.size)}</small><progress max={model.size} value={model.downloaded} />
    </div>}
    <div className="row wrap">
      {!model.installed && <button className="primary" disabled={offline || working} title={offline ? t("turn_off_offline_mode_in_settings_170b43ce") : undefined}
        onClick={() => void act('download')}><Download />{model.downloaded > 0 ? t("resume_f0dbd321") : t("download_c258cb1b")}</button>}
      {model.installed && model.capabilities.includes('tts') && <button className="outline" onClick={() => void act(status?.loaded === model.id ? 'unload' : 'load')} disabled={working}>
        {status?.loaded === model.id ? t("unload_621f7756") : t("load_8d17317c")}</button>}
      <button className="outline" onClick={() => void act('verify')} disabled={working || model.downloaded === 0}><ShieldCheck />{t("verify_c2e2f79a")}</button>
      <button className="outline" onClick={() => setDialog('import')} disabled={working}><FileUp />{t("import_83b52103")}</button>
      {model.installed && <><button className="outline" onClick={() => setDialog('archive')} disabled={working}><Archive />{t("archive_2ff77dd0")}</button>
        <button className="danger" onClick={() => setDialog('delete')} disabled={working}>{t("delete_126a7a10")}</button></>}
      <button className="link" disabled={working} onClick={() => setDialog('configure')}>{t("change_folder_2f2eb7ba")}</button>
    </div>
    {job && <JobStatus job={job} />}
    {dialog && <Modal title={confirmations[dialog]} onClose={() => {setDialog(undefined);setPath('')}}>
      {dialog === 'delete' ? <p>{t("remove_the_verified_local_snapshot_for_544c581d")} {model.name}?</p> :
        <label>{dialog === 'archive' ? t("optional_destination_defaults_to_data_expo_79c4b98a") :
          dialog === 'import' ? t("local_zip_or_folder_path_f152d349") : t("parent_directory_for_models_04607c03")}
          <input value={path} onChange={e => setPath(e.target.value)} placeholder="D:\\LocalVoice\\Models" />
        </label>}
      <button className={dialog === 'delete' ? 'danger outline' : 'primary'} disabled={busy || (['import','configure'].includes(dialog) && !path.trim())}
        onClick={() => void act(dialog)}>{t("confirm_f301a269")}</button>
    </Modal>}
  </article>
}

export function System() {
  const { page, models, status, submitted, jobs, notify, onError, language, setLanguage } = useApp()
  const t = useText()
  const [tools, setTools] = useState<{asr:boolean;translation:boolean}>()
  const [busy, setBusy] = useState(false)
  const toolJob = jobs.find(j => j.kind === 'language_download')
  useEffect(() => { api<{asr:boolean;translation:boolean}>('/tools').then(setTools).catch(() => undefined) }, [toolJob?.status])
  if (page === 'models') return <div className="stack">
    <div className="grid">{models.map(m => <ModelCard key={m.id} model={m} />)}</div>
    {!!tools && <section className="card stack">
      <h2>{t("transcription_and_translation_46da7668")}</h2>
      <div className="row wrap"><span className="badge">Whisper Base · {tools.asr ? t("installed_3338a4b4") : t("not_installed_c12b453e")}</span>
        <span className="badge">OPUS-MT IT ↔ EN · {tools.translation ? t("installed_3338a4b4") : t("not_installed_c12b453e")}</span></div>
      {(!tools.asr || !tools.translation) && <button className="outline align-top" disabled={status?.offline !== false || !!toolJob && pending(toolJob)}
        onClick={async () => { try { submitted(await api<Job>('/tools/download',{})) } catch (e) { onError((e as Error).message) } }}><Download />{t("download_models_about_1_gb_22b79472")}</button>}
      {toolJob && <JobStatus job={toolJob} />}
    </section>}
  </div>
  if (page === 'settings') return <div className="grid">
    <section className="card stack">
      <h2 className="row"><LockKeyhole />{t("network_3fc69c2e")}</h2>
      <p>{t("offline_mode_blocks_model_downloads_genera_3d8d3c93")}</p>
      <label className="row"><input type="checkbox" checked={status?.offline ?? true} disabled={!status || busy} onChange={async e => {
        setBusy(true)
        try { await api('/system/offline',{offline:e.target.checked}); notify(t("setting_saved_4a898f82")) }
        catch (err) { onError((err as Error).message) } finally{setBusy(false)}
      }} />{t("offline_mode_86d388e8")}</label>
    </section>
    <section className="card stack">
      <h2>{t("interface_ad2e42f5")}</h2>
      <label>{t("interface_language_1b0ebaab")}<Select value={language} onChange={e => setLanguage(e.target.value === 'en' ? 'en' : 'it')}><option value="it">Italiano</option><option value="en">English</option></Select></label>
      <small>LocalVoice Studio · {status?.version || '—'}</small>
    </section>
  </div>
  return <div className="stack">
    {status ? <section className="card stack">
      <div className="row"><span className="cover selected"><Cpu /></span><div><h2>{status.gpu}</h2><small>{status.cuda ? 'CUDA · Driver ' + status.driver + ' · SM ' + status.compute_cap : 'CPU'}</small></div></div>
      <div className="grid">
        <Meter label="VRAM" value={status.vram_used} max={status.vram_total} unit="MiB" />
        <Meter label="RAM" value={status.ram_used} max={status.ram_total} unit="MiB" />
        <Meter label={t("gpu_usage_c505de30")} value={status.gpu_util} max={100} unit="%" />
        <Meter label={t("cpu_usage_f49a6c51")} value={status.cpu_util} max={100} unit="%" />
      </div>
      <p>{t("temperature_b515cd99")} {status.temp == null ? '—' : status.temp + ' °C'} · {t("resident_model_e80946dc")} {status.loaded || '—'}</p>
    </section> : <section className="card"><p>{t("waiting_for_system_status_d60f4584")}</p></section>}
  </div>
}

function Meter({label,value,max,unit}: {label:string;value:number;max:number;unit:string}) {
  return <div className="card stack field">
    <div className="row spread"><strong>{label}</strong><small className="mono">{value} / {max} {unit}</small></div>
    <progress aria-label={label} value={value} max={Math.max(max, 1)} />
  </div>
}

interface Ratings {naturalness?:number; expression?:number; similarity?:number; notes?:string}
interface Benchmark extends Result {
  ratings: Ratings
  metrics?: {wer:number; cer:number; transcript:string; asr:string} | null
}

export function Bench() {
  const { jobs, models, listen, submitted, onError, notify } = useApp()
  const t = useText()
  const [script, setScript] = useState('')
  const [language, setLanguage] = useState('it')
  const [choice, setChoice] = useState<string[]>(['voxcpm2','kokoro'])
  const [rows, setRows] = useState<Benchmark[]>([])
  const [rating, setRating] = useState<Benchmark>()
  const [busy, setBusy] = useState(false)
  const [asr, setAsr] = useState(false)
  const completed = jobs.filter(j => ['tts','design','measure_asr','language_download'].includes(j.kind) && j.status === 'done').length
  async function refresh() { setRows(await api<Benchmark[]>('/benchmarks')) }
  useEffect(() => { refresh().catch(e => onError(e.message)) }, [completed, onError])
  useEffect(() => { api<{asr:boolean}>('/tools').then(tools=>setAsr(tools.asr)).catch(e=>onError(e.message)) }, [completed, onError])
  const installed = models.filter(m => m.installed && m.capabilities.includes('tts'))
  async function run() {
    setBusy(true)
    try {
      for (const model of installed.filter(m => choice.includes(m.id))) {
        const opts = model.id === 'kokoro' ? { device:'cpu',precision:'fp32',voice_id:language === 'it' ? 'if_sara' : 'af_heart' } : {}
        submitted(await api<Job>('/tts', { ...initial, ...opts, text:script, language, model:model.id }))
      }
    } catch (e) { onError((e as Error).message) } finally { setBusy(false) }
  }
  return <div className="stack">
    <section className="card stack">
      <div className="row spread wrap"><h2>{t("compare_with_the_same_script_00872c9b")}</h2>
        <Select aria-label={t("sample_script_a29b6b56")} value="" onChange={e => {
          const selected = benchmarkCases[e.target.value as keyof typeof benchmarkCases]
          if (selected) { setLanguage(selected.language); setScript(selected.text) }
        }}><option value="">{t("load_a_test_script_6af52c04")}</option>
          {Object.entries(benchmarkCases).map(([k,v]) => <option key={k} value={k}>{v.label}</option>)}</Select></div>
      <textarea aria-label={t("script_to_compare_84959e83")} value={script} onChange={e => setScript(e.target.value)} />
      <div className="row wrap">
        <Select aria-label={t("language_fa78765b")} value={language} onChange={e => setLanguage(e.target.value)}><option value="it">Italiano</option><option value="en">English</option></Select>
        {installed.map(m => <label key={m.id} className="row"><input type="checkbox" checked={choice.includes(m.id)} onChange={e => setChoice(old => e.target.checked ? [...old,m.id] : old.filter(key => key !== m.id))} />{m.name}</label>)}
      </div>
      <button className="primary align-top" disabled={busy || !script.trim() || !installed.some(m => choice.includes(m.id))} onClick={() => void run()}><Gauge />{t("run_comparison_d1fa3b53")}</button>
    </section>
    <section className="card stack">
      <div className="row spread"><h2>{t("generation_measurements_e5d8b5bd")}</h2>
        <button className="outline" disabled={!rows.length} onClick={() => download(new Blob([JSON.stringify(rows,null,2)],{type:'application/json'}),'LocalVoice-benchmarks.json')}><Download />JSON</button></div>
      {asr && <small>{t("wer_and_cer_compare_the_script_to_a_whispe_dd08d870")}</small>}
      {rows.length ? <div className="table-scroll"><table><thead><tr>
        <th>{t("play_78f483c0")}</th><th>{t("model_script_dabea9b4")}</th><th>{t("load_5e9413bb")} (s)</th><th>{t("synthesis_6df5767a")} (s)</th><th>Audio (s)</th><th>RTF</th><th>VRAM (MiB)</th><th>RAM (MiB)</th><th>kHz</th><th>{t("file_6b6412b4")}</th><th>{t("score_6b0c36d1")}</th>
        {asr && <th>WER / CER</th>}
      </tr></thead><tbody>{rows.map(row => <tr key={row.id}>
        <td><IconButton label={t("play_78f483c0")} onClick={() => listen(source(row))}><Play /></IconButton></td>
        <td className="bench-text"><b>{row.model}</b><small className="ellipsis" title={row.text}>{row.text}</small></td>
        <td>{row.load_seconds.toFixed(2)}</td><td>{row.seconds.toFixed(2)}</td><td>{row.duration.toFixed(2)}</td><td>{row.rtf.toFixed(2)}</td>
        <td>{Math.round(row.peak_vram)}</td><td>{Math.round(row.peak_ram)}</td><td>{row.sample_rate / 1000}</td><td>{fileSize(row.size)}</td>
        <td><button className="link" onClick={() => setRating({...row,ratings: {naturalness:row.ratings.naturalness,expression:row.ratings.expression,similarity:row.ratings.similarity,notes:row.ratings.notes}})}>{row.ratings.naturalness ?? t("rate_9579b93b")}</button></td>
        {asr && <td>{row.metrics ? <span title={row.metrics.transcript}>{(row.metrics.wer*100).toFixed(1)}% / {(row.metrics.cer*100).toFixed(1)}%</span>
          : <button className="link" disabled={jobs.some(j=>j.kind==='measure_asr' && j.params.audio_id===row.id && pending(j))}
            onClick={()=>api<Job>('/benchmarks/'+row.id+'/measure',{}).then(submitted).catch(e=>onError(e.message))}>{t("measure_11524682")}</button>}</td>}
      </tr>)}</tbody></table></div> : <p>{t("waiting_for_the_first_generation_8709b6c3")}</p>}
    </section>
    {rating && <Modal title={t("manual_rating_c9dea5df")} onClose={() => setRating(undefined)}>
      {([['naturalness',t("naturalness_b425d57f")],['expression',t("expressiveness_5f477da9")],['similarity',t("similarity_5ad74e43")]] as const).map(([key,title]) =>
        <label key={key}>{title}<Select value={rating.ratings[key] ?? ''} onChange={e => setRating({...rating,ratings:{...rating.ratings,[key]:e.target.value ? +e.target.value : null}})}><option value="">—</option>{[1,2,3,4,5].map(n => <option key={n}>{n}</option>)}</Select></label>)}
      <label>{t("notes_468d78a4")}<textarea value={rating.ratings.notes || ''} onChange={e => setRating({...rating,ratings:{...rating.ratings,notes:e.target.value}})} /></label>
      <button className="primary" onClick={async () => {
        try {
          await api('/benchmarks/'+rating.id,{...rating.ratings,notes:rating.ratings.notes || ''})
          await refresh(); setRating(undefined); notify(t("rating_saved_7be3b6eb"))
        } catch (e) { onError((e as Error).message) }
      }}>{t("save_b0e4dc33")}</button>
    </Modal>}
  </div>
}

export function Overview() {
  const { models, status, go, jobs, voices } = useApp()
  const t = useText()
  return <div className="stack">
    <section className="hero card stack">
      <Ribbons />
      <h2>LocalVoice Studio</h2>
      <p>{t("generate_and_work_with_voices_on_this_comp_922579fb")}</p>
      <div className="row wrap"><button className="primary" onClick={() => go('tts')}><AudioLines />{t("text_to_speech_20cf2552")}</button>
        <button className="outline" onClick={() => go('design')}><Sparkles />Voice Design</button>
        <button className="outline" onClick={() => go('clone')}><Mic />{t("voice_cloning_35134780")}</button></div>
    </section>
    <div className="grid">
      <button className="card overview-card" onClick={() => go('models')}><Boxes /><span>{t("installed_models_27c704a7")}</span><strong>{models.filter(m => m.installed).length}</strong></button>
      <button className="card overview-card" onClick={() => go('voices')}><Mic /><span>{t("voice_profiles_0ca136d1")}</span><strong>{voices.length}</strong></button>
      <button className="card overview-card" onClick={() => go('history')}><Activity /><span>{t("jobs_queued_abc96388")}</span><strong>{jobs.filter(pending).length}</strong></button>
      <button className="card overview-card" onClick={() => go('gpu')}><Cpu /><span>{status?.gpu || 'GPU'}</span><strong>{status?.gpu_util ?? 0}%</strong></button>
    </div>
  </div>
}
