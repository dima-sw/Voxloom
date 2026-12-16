import { useEffect, useState } from 'react'
import { Captions, Clapperboard, Download, LoaderCircle, Search, X } from 'lucide-react'
import { api, download, source, type Common, type Job } from './api'
import { clock, Select, useText } from './ui'
import './production.css'

interface Span { start: number; end: number; speaker?: number | null }
interface Segment extends Span { text: string; translation: string; voice_id?: string | null }
interface Analysis { text: string; language: string; target_language: string; segments: Segment[]; diarization?: Diarization; stems?:Record<string,string> }
interface Diarization { segments: Span[]; speaker_count: number; duration: number }

export function Dubbing({ jobs, voices, listen, onError, speechReady, openModels, cuda }: Common & {
  speechReady:boolean; openModels:() => void; cuda:boolean
}) {
  const t = useText()
  const [file, setFile] = useState<File>()
  const [lang, setLang] = useState('auto')
  const [lines, revise] = useState<Segment[]>()
  const [analysisId, setAnalysis] = useState('')
  const [renderId, setRender] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [video, setVideo] = useState(true)
  type Tools = {asr:boolean;translation:boolean;diarization:boolean;separation:boolean}
  const [tools, setTools] = useState<Tools>()
  const [identify, setIdentify] = useState(true)
  const [speakers, setSpeakers] = useState('')
  const [isolate, setIsolate] = useState(false)
  const [music, setMusic] = useState(true)
  const [effects, setEffects] = useState(true)
  const [musicGain, setMusicGain] = useState(-3)
  const [effectsGain, setEffectsGain] = useState(-3)
  const downloadStatus = jobs.find(job => ['language_download','download','verify','import','delete'].includes(job.kind))?.status
  useEffect(() => {
    api<Tools>('/tools').then(setTools).catch(e => onError(e.message))
  }, [downloadStatus, onError])
  const canAnalyze = !!tools?.asr && tools.translation
  const analysis = jobs.find(job => job.id === analysisId)
  const render = jobs.find(job => job.id === renderId)
  const report = analysis?.status === 'done' && analysis.kind === 'dubbing_analysis' ? analysis.detail as Analysis : undefined
  const turns = analysis?.status === 'done' && analysis.kind === 'diarization' ? analysis.detail as Diarization : report?.diarization
  const stems: Record<string,string> = analysis?.status === 'done' && analysis.kind === 'separation' ? analysis.detail.stems : report?.stems ?? {}
  const working = submitting || Boolean((analysisId && !analysis) || (renderId && !render) ||
    [analysis,render].some(job=>job?.status === 'queued'||job?.status==='running'))
  const segments = lines ?? report?.segments ?? []
  async function submitAnalysis(operation: 'analysis'|'speakers'|'separation' = 'analysis') {
    if (!file) return
    setSubmitting(true)
    try {
      const data = new FormData()
      data.append('file',file)
      if (speakers) data.append('speakers', speakers)
      data.append('device',cuda?'cuda':'cpu')
      if (operation === 'analysis') {
        data.append('language',lang)
        data.append('detect_speakers', String(identify && !!tools?.diarization))
        data.append('isolate', String(isolate && !!tools?.separation))
      }
      const endpoints = {analysis:'/dubbing/analyze', speakers:'/diarization', separation:'/separation'}
      const job = await api<Job>(endpoints[operation],data)
      setAnalysis(job.id)
      revise(undefined)
      setRender('')
    } catch (e) { onError((e as Error).message) } finally { setSubmitting(false) }
  }
  async function exportDub() {
    setSubmitting(true)
    try {
      const job = await api<Job>('/dubbing',{analysis_id:analysisId, video,
        music_gain: music && stems.music ? musicGain : null,
        sfx_gain: effects && stems.sfx ? effectsGain : null,
        lines:segments.map(s=>({start:s.start,end:s.end,text:s.translation.trim(),voice_id:s.voice_id??null}))})
      setRender(job.id)
    } catch (e) { onError((e as Error).message) } finally { setSubmitting(false) }
  }
  return <div className="stack">
    <div className="card stack">
      <div className="row"><Clapperboard /><h2>{t("analyze_the_source_file_75119abf")}</h2></div>
      <p>{t("translate_locally_between_italian_and_engl_9b9b7e74")}</p>
      <div className="pair">
        <label>{t("audio_or_video_file_aa1893fe")}<input type="file" accept="audio/*,video/*,.mkv,.m4a,.flac,.mov"
          onChange={e=>{const f=e.target.files?.[0];setFile(f);setVideo(Boolean(f?.type.startsWith('video/')||/\.(mkv|mov|mp4|avi|webm)$/i.test(f?.name||'')))}} /></label>
        <label>{t("speech_language_06929f07")}<Select value={lang} onChange={e=>setLang(e.target.value)}>
          <option value="auto">{t("detect_from_speech_76f0fe04")}</option><option value="it">Italiano</option><option value="en">English</option>
        </Select></label>
      </div>
      {tools?.diarization && <div className="row wrap">
        <label className="row"><input type="checkbox" checked={identify} onChange={e=>setIdentify(e.target.checked)} />
          {t("detect_speakers_during_analysis_8d8bc32c")}</label>
        <label className="row">{t("expected_speakers_afe11b87")}<input type="number" min="1" step="1" value={speakers}
          placeholder={t("auto_92908933")} onChange={e=>setSpeakers(e.target.value)} /></label>
      </div>}
      {tools?.separation && <label className="row"><input type="checkbox" checked={isolate} onChange={e=>setIsolate(e.target.checked)} />
        {t("separate_dialogue_music_and_effects_before_4bc889a6")}</label>}
      <div className="row wrap">
        <button className="primary" disabled={!file || working || !canAnalyze} onClick={()=>submitAnalysis()}><Search />{t("transcribe_and_translate_d2c26925")}</button>
        {tools?.diarization && <button className="outline" disabled={!file||working} onClick={()=>submitAnalysis('speakers')}>{t("diarization_only_329e20d3")}</button>}
        {tools?.separation && <button className="outline" disabled={!file||working} onClick={()=>submitAnalysis('separation')}>{t("separation_only_665926da")}</button>}
        {tools && !tools.separation && <button className="outline" onClick={openModels}>{t("install_bandit_v2_59b50d1d")}</button>}
        {tools && !tools.diarization && <button className="outline" onClick={openModels}>{t("install_diarization_192443ce")}</button>}
        {tools && !canAnalyze && <button className="outline" onClick={openModels}>{t("install_language_models_4a7578c2")}</button>}
        {working && <><LoaderCircle className="spin" /><progress className="flex" max={100} value={(renderId ? render : analysis)?.progress ?? 0} />
          <button onClick={()=>api('/jobs/'+(renderId||analysisId)+'/cancel',{}).catch(e=>onError(e.message))}><X />{t("cancel_996ca55b")}</button></>}
      </div>
      {analysis?.error && <p className="error">{analysis.error}</p>}
      {render?.error && <p className="error">{render.error}</p>}
    </div>
    {!!Object.keys(stems).length && <div className="card stack">
      <h2>{t("separated_tracks_cd4ccb1f")}</h2>
      <div className="row wrap">{Object.entries(stems).map(([stem,id])=>{
        const label = stem==='speech' ? t("dialogue_0b837c0b") : stem==='music' ? t("music_0450a772") : t("effects_and_ambiance_139774ed")
        return <span className="row" key={stem}>
          <button className="outline" onClick={()=>listen({url:'/api/audio/'+id,id,title:label,subtitle:'BandIt v2',autoplay:true})}>{label}</button>
          <a className="button link" href={'/api/audio/'+id} download={stem+'.wav'}><Download />WAV</a>
        </span>
      })}</div>
      {report && <div className="pair">
        <div className="stack"><label className="row"><input type="checkbox" checked={music} onChange={e=>setMusic(e.target.checked)}/>{t("keep_music_c22d0aa2")}</label>
          {music && <label>{t("music_level_5973508b")} · {musicGain} dB<input type="range" min="-45" max="6" value={musicGain} onChange={e=>setMusicGain(Number(e.target.value))}/></label>}</div>
        <div className="stack"><label className="row"><input type="checkbox" checked={effects} onChange={e=>setEffects(e.target.checked)}/>{t("keep_ambiance_2198d1f9")}</label>
          {effects && <label>{t("ambiance_level_1c462c6f")} · {effectsGain} dB<input type="range" min="-45" max="6" value={effectsGain} onChange={e=>setEffectsGain(Number(e.target.value))}/></label>}</div>
      </div>}
    </div>}
    {turns && <div className="card stack">
      <div className="row spread"><h2>{t("speaker_turns_0f88b134")} · {turns.speaker_count}</h2>
        <button className="outline" onClick={()=>download(new Blob([JSON.stringify(turns,null,2)],{type:'application/json'}),'diarization.json')}><Download />JSON</button></div>
      <div className="row wrap">{turns.segments.map((seg,i)=><span className="badge" key={i}>
        {t("speaker_30d60b73")} {seg.speaker} · {seg.start.toFixed(2)}–{seg.end.toFixed(2)} s
      </span>)}</div>
    </div>}
    {report && <div className="card stack">
      <div className="row spread"><h2><Captions /> {t("review_translated_text_b00d77c4")}</h2><span className="badge">{report.language.toUpperCase()} → {report.target_language.toUpperCase()}</span></div>
      {[...new Set(segments.flatMap(seg=>seg.speaker ? [seg.speaker] : []))].map(speaker=><label key={speaker}>
        {t("assign_a_voice_to_all_turns_from_speaker_fc8ce94c")} {speaker}
        <Select value={segments.find(seg=>seg.speaker===speaker)?.voice_id??''}
          onChange={e=>revise(segments.map(seg=>seg.speaker===speaker?{...seg,voice_id:e.target.value||null}:seg))}>
          <option value="">{t("synthetic_voice_55c6a45d")}</option>{voices.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}
        </Select>
      </label>)}
      {segments.map((seg,i)=><div className="dub-line" key={i}>
        <small>{clock(seg.start)} → {clock(seg.end)}{seg.speaker ? ' · '+t("speaker_30d60b73")+' '+seg.speaker : ''}<br />{seg.text}</small>
        <textarea aria-label={t("translation_0afb7fce")+' '+(i+1)} value={seg.translation}
          onChange={e=>revise(segments.map((s,k)=>k===i?{...s,translation:e.target.value}:s))} />
        <Select aria-label={t("voice_4ce4c29c")+' '+(i+1)} value={seg.voice_id??''}
          onChange={e=>revise(segments.map((s,k)=>k===i?{...s,voice_id:e.target.value||null}:s))}>
          <option value="">{t("synthetic_voice_55c6a45d")}</option>{voices.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}
        </Select>
      </div>)}
      <label className="row"><input type="checkbox" checked={video} onChange={e=>setVideo(e.target.checked)} />{t("export_mp4_video_dc6fbe6a")}</label>
      <small>{t("timing_uses_segment_timestamps_and_speed_a_0f5420ed")}</small>
      <div className="row wrap">
        <button className="primary" disabled={!speechReady || working || !segments.length || segments.some(s=>!s.translation.trim())} onClick={exportDub}><Download />{t("generate_dub_17234153")}</button>
        {!speechReady && <button className="outline" onClick={openModels}>{t("install_voxcpm2_5f2053c0")}</button>}
        {render?.results[0] && <button className="outline" onClick={()=>listen(source(render.results[0]))}>{t("listen_to_mix_32fca288")}</button>}
        {render?.detail?.video_url && <a className="button outline" href={render.detail.video_url} download><Download />MP4</a>}
      </div>
      {render && render.detail?.overruns > 0 && <small>{t("lines_that_exceed_their_time_window_22891727")} · {render.detail.overruns}</small>}
    </div>}
  </div>
}
