import { useEffect, useRef, useState } from 'react'
import { AudioLines, Download, FolderPlus, Play, Plus, Redo2, Trash2, Undo2, Upload } from 'lucide-react'
import { api, source, type Common, type Job, type Result } from './api'
import { clock, IconButton, Select, useText } from './ui'
import './production.css'

interface Clip {
  audio_id: string; text: string; duration: number; start: number; trim_start: number
  trim_end: number | null; volume: number; fade_in: number; fade_out: number
}
interface Track { name: string; voice_id: string | null; volume: number; mute: boolean; solo: boolean; clips: Clip[] }
interface Project { id: string; name: string; tracks: Track[]; updated_at: string; category?: string }
const track = (name: string): Track => ({ name, voice_id: null, volume: 0, mute: false, solo: false, clips: [] })
const end = (clip: Clip) => clip.start + (clip.trim_end ?? clip.duration) - clip.trim_start

export function Studio({ mode, listen, onError, voices, jobs }: Common & { mode:'studio'|'projects'|'audiobooks' }) {
  const t = useText()
  const [list, setList] = useState<Project[]>([])
  const [doc, setDoc] = useState<Project>()
  const [files, setFiles] = useState<Result[]>([])
  const [selected, select] = useState<[number,number]>()
  const [target, setTarget] = useState(0)
  const [script, setScript] = useState('')
  const [fileId, chooseFile] = useState('')
  const [saved, setSaved] = useState(true)
  const [busy, setBusy] = useState(false)
  const [past, setPast] = useState<Project[]>([])
  const [future, setFuture] = useState<Project[]>([])
  const fileInput = useRef<HTMLInputElement>(null)
  const scale = 68
  const drag = useRef<{track: number; index: number; x: number} | null>(null)
  const waiting = useRef<{ job:string; project:string; track:number; index?:number } | undefined>(undefined)
  const changed = useRef(false)
  const saveChain = useRef(Promise.resolve())
  const report = (error: unknown) => onError((error as Error).message)

  useEffect(() => {
    api<Project[]>('/projects').then(setList).catch(report)
    api<Result[]>('/audio').then(setFiles).catch(report)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!doc || !changed.current) return
    const persist = () => {
      const { id, updated_at, ...data } = doc
      void updated_at
      saveChain.current = saveChain.current.catch(() => {}).then(async () => {
        const updated = await api<Project>('/projects/' + id, data, 'PUT')
        setList(old => old.map(row => row.id === id ? updated : row))
        setSaved(true)
      }).catch(e => onError(e.message))
      changed.current = false
    }
    persist()
  }, [doc, onError])

  function activate(project: Project) {
    setDoc(project)
    select(undefined)
    setTarget(0)
    setPast([])
    setFuture([])
  }
  function edit(next: Project) {
    if (!doc) return
    setPast(old => [...old.slice(-29), doc])
    setFuture([])
    changed.current = true
    setSaved(false)
    setDoc(next)
  }
  function modifyTrack(index: number, patch: (entry: Track) => Track) {
    if (doc) edit({ ...doc, tracks: doc.tracks.map((entry,i) => i === index ? patch(entry) : entry) })
  }
  function modifyClip(i:number, j:number, patch: Partial<Clip>) {
    modifyTrack(i, tr => ({ ...tr, clips: tr.clips.map((clip,k) => k === j ? {...clip, ...patch} : clip) }))
  }
  function append(result: Result, index: number, replace?:number) {
    const tr = doc?.tracks[index]
    if (!tr) return
    const previous = replace === undefined ? undefined : tr.clips[replace]
    const clip: Clip = { audio_id: result.id, text: result.text, duration: result.duration,
      start: previous?.start ?? Math.max(0, ...tr.clips.map(end)), trim_start: 0, trim_end: null,
      volume: previous?.volume ?? 0, fade_in: .008, fade_out: .015 }
    modifyTrack(index, row => ({...row, clips: replace === undefined ? [...row.clips,clip] :
      row.clips.map((old,j) => j === replace ? clip : old)}))
    select([index, replace ?? tr.clips.length])
  }
  useEffect(() => {
    const current = waiting.current
    if (!current) return
    const job = jobs.find(row => row.id === current.job)
    if (!job || job.status === 'running' || job.status === 'queued') return
    waiting.current = undefined
    setBusy(false)
    if (job.error) onError(job.error)
    const result = job.results[0]
    if (result) {
      setFiles(old => [result,...old])
      if (doc?.id === current.project) append(result, current.track, current.index)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobs, doc])

  async function create() {
    try {
      const project = await api<Project>('/projects', { name: mode === 'audiobooks' ? t("new_audiobook_1f961e74") : t("new_project_b867a0c7"),
        tracks: [track(t("narrator_76370c63"))], category: mode === 'audiobooks' ? 'audiobook' : 'studio' })
      setList(old => [project,...old]); activate(project)
    } catch (e) { report(e) }
  }
  async function importFile(file?: File) {
    if (!file) return
    try {
      const data = new FormData()
      data.append('file',file)
      const result = await api<Result>('/audio/import',data)
      setFiles(old => [result,...old])
      append(result,target)
    } catch (e) { report(e) }
  }
  async function generate(replace?:number) {
    if (!doc || busy || !script.trim()) return
    const index = replace === undefined ? target : selected?.[0] ?? target
    setBusy(true)
    try {
      const job = await api<Job>('/tts', {text: script, model:'voxcpm2', voice_id: doc.tracks[index].voice_id})
      waiting.current = {job:job.id, project:doc.id, track:index, index:replace}
    } catch (e) { setBusy(false); report(e) }
  }
  async function mix(index?:number) {
    if (!doc) return
    try {
      const { id, updated_at, ...data } = doc
      void updated_at
      await saveChain.current
      await api('/projects/'+id, data, 'PUT')
      const job = await api<Job>('/projects/'+id+'/mix', index === undefined ? {} : {track:index})
      const poll = async () => {
        const status = await api<Job>('/jobs/'+job.id)
        if (status.error) throw new Error(status.error)
        if (status.results[0]) listen(source(status.results[0], false))
        else if (status.status === 'queued' || status.status === 'running') window.setTimeout(() => poll().catch(report), 500)
      }
      await poll()
    } catch (e) { report(e) }
  }
  if (!doc) return <div className="stack">
    <div className="row"><button className="primary" onClick={create}><FolderPlus />{t("create_project_a0de49e7")}</button></div>
    <div className="grid">{list.filter(row => mode !== 'audiobooks' || row.category === 'audiobook').map(row =>
      <div key={row.id} className="card row spread">
        <button className="flex" onClick={() => activate(row)}><AudioLines />{row.name} · {row.tracks.length} {t("tracks_dd54e400")}</button>
        <IconButton label={t("delete_project_b964cfb5")} onClick={async () => {
          if (!window.confirm(t("delete_this_project_audio_files_will_remai_365d3c85"))) return
          try { await api('/projects/'+row.id, undefined, 'DELETE'); setList(list.filter(item => item.id !== row.id)) }
          catch (e) { report(e) }
        }}><Trash2 /></IconButton>
      </div>)}</div>
  </div>

  const clip = selected && doc.tracks[selected[0]]?.clips[selected[1]]
  const seconds = Math.max(12,...doc.tracks.flatMap(tr => tr.clips.map(end)))
  const ticks = Array.from({length:Math.min(101,Math.ceil(seconds / Math.max(2,Math.ceil(seconds/100)))+1)},
    (_,i) => i*Math.max(2,Math.ceil(seconds/100)))
  const width = Math.min(80000,(seconds+2)*scale)
  const px = width / (seconds+2)
  return <div className="stack">
    <div className="card stack">
      <div className="row wrap">
        <button className="outline" onClick={() => setDoc(undefined)}>{t("projects_59713f78")}</button>
        <input aria-label={t("project_name_ce547404")} className="flex" value={doc.name} onChange={e => edit({...doc,name:e.target.value})} />
        <small>{saved ? t("saved_2d1cc7f8") : t("saving_57bc02e3")}</small>
        <IconButton label={t("undo_3c0a9425")} disabled={!past.length} onClick={() => {
          changed.current = true; setFuture([doc,...future]); setDoc(past.at(-1)); setPast(past.slice(0,-1)); select(undefined)
        }}><Undo2 /></IconButton>
        <IconButton label={t("redo_aa5d9b5a")} disabled={!future.length} onClick={() => {
          changed.current = true; setPast([...past,doc]); setDoc(future[0]); setFuture(future.slice(1)); select(undefined)
        }}><Redo2 /></IconButton>
        <button className="primary" disabled={!doc.tracks.some(tr => tr.clips.length)} onClick={() => mix()}><Download />{t("render_mix_ebbc0669")}</button>
      </div>
      <div className="timeline">
        <div className="timeline-scale" style={{width}}>
          {ticks.map(n => <span key={n} style={{left:px*n}}>{clock(n)}</span>)}
        </div>
        {doc.tracks.map((tr,i) => <div className="track-row" key={i}>
          <div className="track-controls row">
            <input aria-label={t("track_name_a6c6423f")} value={tr.name} onChange={e => modifyTrack(i,row=>({...row,name:e.target.value}))} />
            <Select aria-label={t("voice_4ce4c29c")} value={tr.voice_id ?? ''} onChange={e => modifyTrack(i,row=>({...row,voice_id:e.target.value||null}))}>
              <option value="">{t("auto_voice_3b86cc6d")}</option>
              {voices.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}
            </Select>
            <label className="row"><input type="checkbox" checked={tr.mute} onChange={e => modifyTrack(i,row=>({...row,mute:e.target.checked}))} />Mute</label>
            <label className="row"><input type="checkbox" checked={tr.solo} onChange={e => modifyTrack(i,row=>({...row,solo:e.target.checked}))} />Solo</label>
            <input aria-label={t("track_volume_db_e5e72f89")} type="number" step="1" value={tr.volume} onChange={e => modifyTrack(i,row=>({...row,volume:+e.target.value}))} />
            <IconButton label={t("render_track_474c3dc3")} disabled={!tr.clips.length} onClick={() => mix(i)}><Download /></IconButton>
            <IconButton label={t("delete_track_7dae94ed")} disabled={doc.tracks.length<=1} onClick={() => {
              edit({...doc,tracks:doc.tracks.filter((_,k)=>k!==i)}); setTarget(0); select(undefined)
            }}><Trash2 /></IconButton>
          </div>
          <div className="track-lane" style={{width,backgroundSize:(px*2)+'px 100%'}} onDragOver={e=>e.preventDefault()} onDrop={e=>{
            e.preventDefault()
            const picked = drag.current
            if (!picked) return
            drag.current = null
            const entry = doc.tracks[picked.track].clips[picked.index]
            const at = Math.max(0, Math.round((entry.start + (e.clientX-picked.x)/px)*100)/100)
            if (i===picked.track) modifyClip(i,picked.index,{start:at})
            else {
              edit({...doc,tracks:doc.tracks.map((row,k)=>({...row, clips:k===i?[...row.clips,{...entry,start:at}]:
                k===picked.track?row.clips.filter((_,j)=>j!==picked.index):row.clips}))})
              select([i,tr.clips.length])
            }
          }}>
            {tr.clips.map((entry,j) => <button key={j} className={'timeline-clip '+(selected?.[0]===i&&selected[1]===j?'on':'')} draggable
              style={{left:entry.start*px,width:Math.max(32,(end(entry)-entry.start)*px)}} title={entry.text}
              onDragStart={e => { drag.current={track:i,index:j,x:e.clientX}; e.dataTransfer.setData('text/plain',entry.audio_id) }}
              onClick={() => {select([i,j]);setScript(entry.text);setTarget(i)}}><AudioLines /><span className="ellipsis">{entry.text}</span></button>)}
          </div>
        </div>)}
      </div>
      <button className="outline" onClick={()=>edit({...doc,tracks:[...doc.tracks, track(t("new_track_e4c191d5"))]})}><Plus />{t("track_9b0f2031")}</button>
    </div>

    <div className="grid">
      <div className="card stack">
        <h2>{t("add_or_regenerate_a_line_b11e15a3")}</h2>
        <label>{t("destination_0f8c4b06")}<Select value={target} onChange={e=>setTarget(+e.target.value)}>
          {doc.tracks.map((tr,i)=><option value={i} key={i}>{tr.name}</option>)}
        </Select></label>
        <textarea aria-label={t("line_text_4e620182")} value={script} onChange={e=>setScript(e.target.value)} />
        <div className="row wrap">
          <button className="primary" disabled={busy||!script.trim()} onClick={()=>generate()}>{t("generate_line_79858907")}</button>
          {selected && <button className="outline" disabled={busy||!script.trim()} onClick={()=>generate(selected[1])}>{t("regenerate_selection_1c33eb0b")}</button>}
        </div>
        <div className="row">
          <Select className="flex" value={fileId} onChange={e=>chooseFile(e.target.value)} aria-label={t("existing_file_140a292c")}>
            <option value="">{t("select_audio_file_f0abf4c7")}</option>
            {files.map(file=><option key={file.id} value={file.id}>{file.text}</option>)}
          </Select>
          <IconButton label={t("add_file_to_track_0a3cbc2e")} disabled={!fileId} onClick={()=>{const file=files.find(f=>f.id===fileId);if(file)append(file,target)}}><Plus /></IconButton>
          <IconButton label={t("import_file_62cddf9a")} onClick={()=>fileInput.current?.click()}><Upload /></IconButton>
          <input ref={fileInput} hidden type="file" accept="audio/*,video/*,.flac,.m4a" onChange={e=>importFile(e.target.files?.[0])} />
        </div>
      </div>
      {clip && selected && <div className="card stack">
        <div className="row spread"><h2>{t("selected_clip_078633dc")}</h2>
          <IconButton label={t("play_original_43765755")} onClick={()=>listen({url:'/api/audio/'+clip.audio_id,title:clip.text,subtitle:doc.tracks[selected[0]].name,id:clip.audio_id,autoplay:true})}><Play /></IconButton>
          <IconButton label={t("delete_clip_e5eb2437")} onClick={()=>{
            modifyTrack(selected[0],row=>({...row,clips:row.clips.filter((_,j)=>j!==selected[1])}));select(undefined)
          }}><Trash2 /></IconButton>
        </div>
        <div className="pair">{([
          ['start','Posizione (s)','Position (s)'],['trim_start','Taglio iniziale (s)','Trim start (s)'],
          ['trim_end','Taglio finale (s)','Trim end (s)'],['volume','Volume (dB)','Volume (dB)'],
          ['fade_in','Fade-in (s)','Fade-in (s)'],['fade_out','Fade-out (s)','Fade-out (s)']
        ] as const).map(([field,it,en])=><label key={field}>{t(it,en)}<input type="number" step=".05"
          min={field==='volume'?-60:0} max={field==='volume'?24:undefined}
          value={clip[field] ?? clip.duration} onChange={e=>modifyClip(selected[0],selected[1],{[field]:+e.target.value})} /></label>)}</div>
      </div>}
    </div>
  </div>
}
