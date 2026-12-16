import { useEffect, useRef, useState } from 'react'
import { ArrowRight, AudioLines, BookmarkPlus, CircleStop, Clock3, Download, FileText, Globe2, History, LoaderCircle, Play, RotateCw, SlidersHorizontal, Sparkles, Trash2, Upload, WandSparkles } from 'lucide-react'
import { api, pending, source, type Job, type Result, type Speech } from './api'
import { initial, useApp } from './main'
import { clock, IconButton, Ribbons, Select, useText } from './ui'
import { Pronunciation } from './Pronunciation'

const prompts = [
  ['Documentario', 'Documentary', 'A deep, resonant, cinematic male documentary narrator with a measured pace.'],
  ['Narratrice', 'Narrator', 'A gentle female storyteller with a warm, clear, reassuring tone.'],
  ['Fantasy', 'Fantasy', 'An elderly wizard with a low, raspy voice speaking slowly and mysteriously.'],
  ['Podcast', 'Podcast', 'A lively young podcast host with a bright, friendly conversational voice.'],
  ['Britannica', 'British', 'A sophisticated female speaker with a British accent and dry humour.']
]
const moods = [
  ['Calma', 'Calm'], ['Felice', 'Happy'], ['Mistero', 'Mysterious'], ['Sussurro', 'Whispered'],
  ['Narrativa', 'Narrative'], ['Triste', 'Sad'], ['Euforica', 'Euphoric'], ['Ironica', 'Sarcastic'],
  ['Paura', 'Scared'], ['Rabbia', 'Angry'], ['Cinema', 'Cinematic'], ['Dialogo', 'Conversational'], ['Documentario', 'Documentary']
]

export function Compose() {
  const { page, voices, design, setDesign, draft, setDraft, submitted, models, go, language, onError, listen } = useApp()
  const t = useText()
  const designing = page === 'design'
  const form = designing ? design : draft
  const update = (patch: Partial<Speech>) => (designing ? setDesign : setDraft)(old => ({ ...old, ...patch }))
  const voice = voices.find(v => v.id === form.voice_id)
  const model = models.find(m => m.id === form.model)
  const kokoro = form.model === 'kokoro'
  const input = useRef<HTMLInputElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const [busy, setBusy] = useState(false)
  const [batch, setBatch] = useState(false)
  const [more, expand] = useState(false)
  const [streaming, setStream] = useState<AudioContext>()
  const [dictionary, showDictionary] = useState(false)
  const words = form.text.trim() ? form.text.trim().split(/\s+/).length : 0
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.ctrlKey && e.key === 'Enter' && !document.querySelector('dialog')) button.current?.click() }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])
  useEffect(() => () => { if (streaming && streaming.state !== 'closed') streaming.close() }, [streaming])
  async function submit() {
    setBusy(true)
    const preview = !kokoro && !batch && form.stream && form.variants === 1
    let context: AudioContext | undefined
    try {
      if (preview) { listen(null); context = new AudioContext(); setStream(context); await context.resume() }
      for (const text of batch ? form.text.split(/\r?\n/).filter(s => s.trim()) : [form.text]) {
        const job = await api<Job>(designing ? '/voices/design' : '/tts', { ...form, text, stream: preview,
          enhanced: !!voice?.transcript && form.enhanced,
          pronunciation: !kokoro && form.language === 'it' && !!form.pronunciation })
        submitted(job)
        if (context) previewAudio(job.id, context).catch(e => onError(e.message)).finally(() => setStream(undefined))
      }
    } catch (e) { setStream(undefined); onError((e as Error).message) }
    finally { setBusy(false) }
  }
  const example = (form.language === 'auto' ? language : form.language) === 'it'
    ? 'All’alba, la città si sveglia piano. Dalle finestre aperte arrivano il profumo del caffè e il suono lontano del mare.'
    : 'At dawn, the city slowly wakes. Through the open windows comes the scent of coffee and the distant sound of the sea.'
  const style = <div className="stack field">
    <label>{designing ? t("describe_your_voice_ba820b3d") : t("style_and_delivery_efca4478")}
      <textarea rows={designing ? 4 : 2} value={form.style} onChange={e => update({ style: e.target.value })}
        placeholder={designing ? t("age_tone_accent_energy_rhythm_f4dbf981") : t("optional_instructions_for_the_model_8bf7105a")} />
    </label>
    <div className="row tight wrap chips">
      {(designing ? prompts : moods.slice(0, more ? undefined : 4)).map(([it, en, description]) =>
        <button type="button" key={it} className={form.style === (description || en) ? 'on' : ''}
          onClick={() => update({ style: form.style === (description || en) ? '' : description || en })}>{t(it, en)}</button>)}
      {!designing && <button type="button" onClick={() => expand(!more)}>{more ? t("less_973d73de") : '+9'}</button>}
    </div>
    {designing && <small>{t("presets_insert_instructions_in_english_edi_f1066782")}</small>}
  </div>
  return <div className="split">
    <div className="stack">
      <section className="card composer stack">
        {designing && <>{style}<hr /></>}
        <div className="row spread">
          <h2 className="row"><FileText className="muted" />{designing ? t("preview_text_4edd8a90") : t("script_28273197")}</h2>
          <div className="row tight">
            <button type="button" className="link" onClick={() => update({ text: form.text ? form.text + '\n' + example : example })}>
              <WandSparkles className="tiny" />{t("example_7044446f")}
            </button>
            <input hidden style={{display:'none'}} type="file" accept=".txt,.md,text/plain" ref={input} onChange={async e => {
              const file = e.target.files?.[0]; e.target.value = ''
              if (file) update({ text: await file.text() })
            }} />
            <IconButton label={t("open_text_file_15485881")} onClick={() => input.current?.click()}><Upload /></IconButton>
            <IconButton label={t("clear_text_a47b33c6")} disabled={!form.text} onClick={() => update({ text: '' })}><Trash2 /></IconButton>
          </div>
        </div>
        <textarea className={'script ' + (designing ? 'short' : '')} value={form.text}
          aria-label={t("script_28273197")} spellCheck={false}
          placeholder={t("type_or_paste_your_script_here_a4de2234")} onChange={e => update({ text: e.target.value })} />
        <div className="row spread wrap">
          <small className="row"><span>{Array.from(form.text).length} {t("characters_fe16a5b2")}</span>·<Clock3 />≈ {clock(Math.ceil(words / 2.55))}</small>
          <label className="row small" title={t("one_file_per_non_empty_line_a97dbbcb")}><input type="checkbox" checked={batch} onChange={e => setBatch(e.target.checked)} />{t("one_track_per_line_f38e7232")}</label>
        </div>
        <hr />
        <div className="row spread wrap">
          <Select className="language" icon={<Globe2 />} aria-label={t("script_language_6f0d1cc9")} value={form.language}
            onChange={e => update({language:e.target.value, ...(kokoro ? {voice_id:e.target.value === 'it' ? 'if_sara' : 'af_heart'} : {})})}>
            {!kokoro && <option value="auto">{t("auto_language_0457c726")}</option>}
            <option value="it">Italiano</option><option value="en">English</option>
          </Select>
          {streaming && <button className="outline" onClick={() => setStream(undefined)}><CircleStop />{t("stop_preview_ec11063a")}</button>}
          {model?.installed === false ? <button className="primary" onClick={() => go('models')}><Download />{t("install_model_a51d93c1")}</button> :
          <button ref={button} className="primary" disabled={!form.text.trim() || busy || !!streaming || (designing && !form.style.trim()) || (!kokoro && !!form.voice_id && !voice) || !model}
            onClick={submit} title="Ctrl + Enter">{busy ? <LoaderCircle className="spin" /> : designing ? <Sparkles /> : <AudioLines />}
            {designing ? t("generate_variants_3d133d9d") : t("generate_speech_b59ab133")}<kbd>Ctrl ↵</kbd></button>}
        </div>
      </section>
      <HistoryList recent />
    </div>
    <section className="card stack config">
      <h2 className="row"><SlidersHorizontal className="muted" />{t("configuration_a12dcbda")}</h2>
      <button className="engine" title={t("manage_models_0b9faac6")} onClick={() => go('models')}>
        <Ribbons /><small>{t("speech_engine_73d64b6b")}</small><strong>{model?.name || '…'}</strong>
        <span className="row tight"><i className={'dot ' + (!model?.installed ? 'off' : '')} />{model?.installed ? (kokoro ? 'CPU' : form.device.toUpperCase() + ' · ' + form.precision.toUpperCase()) : t("not_installed_c12b453e")}</span>
      </button>
      {!designing && models.length > 1 && <label>{t("model_9e4c404d")}<Select value={form.model} onChange={e => {
        const cpu = e.target.value === 'kokoro'
        update({ ...initial, text:form.text, model:e.target.value, ...(cpu ? {device:'cpu',precision:'fp32',language,voice_id:language === 'it' ? 'if_sara' : 'af_heart'} : {}) })
      }}>{models.filter(m => m.capabilities.includes('tts')).map(m => <option key={m.id} value={m.id}>{m.name}</option>)}</Select></label>}
      {!designing && <div className="stack field">
        <label>{t("voice_4ce4c29c")}
          <Select value={form.voice_id || ''} onChange={e => update({voice_id:e.target.value || null, enhanced:false})}>
            {kokoro ? (form.language === 'it' ? ['if_sara','im_nicola'] : ['af_heart','am_michael']).map(id => <option key={id} value={id}>{id.split('_')[1]}</option>)
              : <><option value="">{t("new_automatic_voice_ca1fb651")}</option>{voices.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}</>}
          </Select>
        </label>
        {!kokoro && (voice ? <button className="link" onClick={() => listen({...voice, id:undefined, title:voice.name, subtitle:voice.model, autoplay:true})}><Play className="tiny"/>{t("preview_reference_b8f4a522")}</button> :
          <div className="row tight"><button className="link" onClick={() => go('design')}>{t("design_voice_a17d4e5c")}</button>·<button className="link" onClick={() => go('clone')}>{t("clone_voice_e33227a4")}</button></div>)}
        {voice?.transcript && <label className="row" title={t("use_the_sample_transcript_too_80f26090")}><input type="checkbox" checked={form.enhanced} onChange={e => update({ enhanced:e.target.checked })} />Enhanced · {t("continuation_676c4a72")}</label>}
      </div>}
      {!designing && !kokoro && style}
      {!kokoro && <>
        <div className="stack field">
          <button className="outline align-top" onClick={()=>showDictionary(true)}>{t("italian_dictionary_8346d87a")}</button>
          {form.language==='it' && <label className="row"><input type="checkbox" checked={!!form.pronunciation}
            onChange={e=>update({pronunciation:e.target.checked})} />{t("apply_the_dictionary_to_generation_2c05dc89")}</label>}
        </div>
        {designing && <label>{t("variants_f74b40cb")}<input type="number" min={1} value={form.variants} onChange={e => update({variants:Math.max(1,Math.floor(+e.target.value))})} /></label>}
        <hr />
        <details><summary>{t("advanced_parameters_2d7e306f")}</summary>
          <div className="stack">
            <label>{t("device_18cf95ae")}<Select value={form.device} onChange={e => update({device:e.target.value,precision:e.target.value==='cpu'?'fp32':'bf16'})}><option value="cuda">NVIDIA CUDA</option><option value="cpu">CPU</option></Select></label>
            <label>{t("precision_d6f04bc6")}<Select disabled={form.device==='cpu'} value={form.precision} onChange={e => update({precision:e.target.value})}><option value="bf16">BF16</option><option value="fp16">FP16</option><option value="fp32">FP32</option></Select></label>
            <div className="pair">
              <label>Steps<input type="number" min="1" max="100" value={form.steps} onChange={e => update({steps:+e.target.value})} /></label>
              <label>CFG<input type="number" min="0" max="10" step=".1" value={form.cfg} onChange={e => update({cfg:+e.target.value})} /></label>
            </div>
            <label>Seed<input type="number" placeholder={t("random_0b17084c")} min="0" value={form.seed ?? ''} onChange={e => update({seed:e.target.value ? +e.target.value : null})} /></label>
            {!batch && form.variants === 1 && <label className="row"><input type="checkbox" checked={form.stream} onChange={e => update({stream:e.target.checked})} />{t("play_while_generating_81dfabbc")}</label>}
          </div>
        </details>
      </>}
      <small>{t("language_follows_the_text_write_in_the_tar_03088068")}</small>
    </section>
    {dictionary && <Pronunciation speech={form} close={()=>showDictionary(false)} />}
  </div>
}

async function previewAudio(id: string, context: AudioContext) {
  const res = await fetch('/api/jobs/' + id + '/stream')
  if (!res.ok || !res.body) throw new Error(res.statusText)
  const reader = res.body.getReader()
  let leftover = new Uint8Array(), time = 0
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    if (context.state === 'closed') { await reader.cancel(); return }
    const bytes = new Uint8Array(leftover.length + value.length)
    bytes.set(leftover)
    bytes.set(value, leftover.length)
    const length = Math.floor(bytes.length / 4)
    leftover = bytes.slice(length * 4)
    if (!length) continue
    const buffer = context.createBuffer(1, length, 48000)
    buffer.copyToChannel(new Float32Array(bytes.buffer, 0, length), 0)
    const node = context.createBufferSource()
    node.buffer = buffer
    node.connect(context.destination)
    time = Math.max(time, context.currentTime + 0.04)
    node.start(time)
    time += buffer.duration
  }
  await new Promise(resolve => setTimeout(resolve, (time - context.currentTime) * 1000))
}

export function ResultRow({ audio, save = false }: {audio: Result, save?: boolean}) {
  const {listen, exportFile, saveProfile} = useApp()
  const t = useText()
  return <div className="row result">
    <IconButton className="playSmall" label={t("play_78f483c0")} onClick={() => listen(source(audio))}><Play fill="currentColor" /></IconButton>
    <div className="flex">
      <b className="ellipsis" title={audio.text}>{audio.text}</b>
      <small className="ellipsis">{clock(Math.round(audio.duration))} · {audio.sample_rate / 1000} kHz
        {audio.seconds > 0 && ' · ' + audio.seconds.toFixed(2) + ' s · RTF ' + audio.rtf.toFixed(2)}{audio.seed != null && ' · Seed ' + audio.seed}</small>
    </div>
    {save && <button className="link" onClick={() => saveProfile(audio)}><BookmarkPlus />{t("save_voice_9997be94")}</button>}
    <IconButton label={t("export_e472f62b")} onClick={() => exportFile(source(audio))}><Download /></IconButton>
  </div>
}

export function HistoryList({ recent = false }: { recent?: boolean }) {
  const { jobs, go, setDraft, setDesign, onError, language, page } = useApp()
  const [search, setSearch] = useState('')
  const [limit, setLimit] = useState(24)
  const t = useText()
  const list = jobs.filter(j => recent ? (page === 'design' ? j.kind === 'design' : ['tts','design','mix','edit'].includes(j.kind)) : (j.text + ' ' + j.kind).toLowerCase().includes(search.toLowerCase()))
  function redo(job: Job) {
    const design = job.kind === 'design'
    const restored = Object.fromEntries(Object.entries(job.params).filter(([key]) => Object.hasOwn(initial, key)))
    ;(design ? setDesign : setDraft)({ ...initial, ...restored, stream:false })
    go(design ? 'design' : 'tts')
    document.querySelector('main')?.scrollTo(0,0)
  }
  return <section className="card history">
    {recent ? <div className="row spread"><h2 className="row"><History className="muted" />{t("recent_generations_29b292b4")}</h2>
      <button className="link" onClick={() => go('history')}>{t("see_all_79660946")}<ArrowRight className="tiny" /></button></div>
      : <input type="search" value={search} placeholder={t("search_text_or_task_3366b986")} onChange={e => setSearch(e.target.value)} />}
    {!list.length && <div className="empty row"><span className="cover"><AudioLines /></span><div><b>{t("no_generations_80669795")}</b><small>{t("your_results_will_appear_here_91b6d965")}</small></div></div>}
    {list.slice(0,recent ? 4 : limit).map(job => <article key={job.id}>
      <div className="row spread">
        <small className="row"><b>{job.kind.toUpperCase()}</b>· {new Date(job.created_at).toLocaleString(language, {dateStyle:'short',timeStyle:'short'})}</small>
        {pending(job) ? <button className="link" onClick={() => api('/jobs/'+job.id+'/cancel',{}).catch(e=>onError(e.message))}><CircleStop />{t("cancel_996ca55b")}</button>
          : ['tts','design'].includes(job.kind) && <IconButton label={t("restore_settings_to_regenerate_b5ea0b72")} onClick={() => redo(job)}><RotateCw className="tiny" /></IconButton>}
      </div>
      {!job.results.length && <b className="ellipsis">{job.text}</b>}
      {pending(job) && <div className="row"><progress value={job.progress || undefined} max={100} /><small>{job.status === 'queued' ? t("queued_37902308") : Math.floor(job.progress) + '%'}</small></div>}
      {job.status === 'cancelled' && <small>{t("cancelled_d507826d")}</small>}
      {job.error && <small className="break error">{job.error}</small>}
      {job.detail && <small className="break">{typeof job.detail === 'string' ? job.detail : JSON.stringify(job.detail)}</small>}
      {job.results.map(audio => <ResultRow key={audio.id} audio={audio} save={['design','tts'].includes(job.kind) && !job.params.voice_id && job.params.model !== 'kokoro'} />)}
    </article>)}
    {!recent && limit < list.length && <button className="outline" onClick={() => setLimit(limit + 24)}>{t("show_more_65f4b1f7")}</button>}
  </section>
}
