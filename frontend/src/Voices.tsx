import { useEffect, useState } from 'react'
import { AudioLines, Copy, Download, FileUp, LoaderCircle, Pencil, Play, Plus, Search, Trash2 } from 'lucide-react'
import { api, download, pending, type Job, type Result, type Voice } from './api'
import { Trim } from './Effects'
import { useApp } from './main'
import { Recorder } from './Recorder'
import { Avatar, clock, IconButton, Modal, Select, useText } from './ui'

type Profile = { name: string; language: string; description: string; tags: string; transcript: string }
const blank: Profile = { name: '', language: 'auto', description: '', tags: '', transcript: '' }
const tagList = (raw: string) => [...new Set(raw.split(',').map(s => s.trim()).filter(Boolean))]
const voicePath = (voice: Voice) => '/voices/' + voice.id

function ProfileFields({ value, onChange, transcript }: { value: Profile; onChange: (value: Profile) => void; transcript?: boolean }) {
  const t = useText()
  const set = (key: keyof Profile, next: string) => onChange({ ...value, [key]: next })
  return <>
    <div className="pair">
      <label>{t("name_8e4debe3")}<input value={value.name} onChange={e => set('name', e.target.value)} required /></label>
      <label>{t("sample_language_dc2f2dce")}
        <Select value={value.language} onChange={e => set('language', e.target.value)}>
          <option value="auto">{t("automatic_dce6f0be")}</option><option value="it">Italiano</option><option value="en">English</option>
        </Select>
      </label>
    </div>
    <label>{t("description_8141b8a0")}<input value={value.description} onChange={e => set('description', e.target.value)} /></label>
    <label>{t("comma_separated_tags_5e0786c8")}<input value={value.tags} onChange={e => set('tags', e.target.value)} placeholder={t("narration_project_a_c4160ad1")} /></label>
    {transcript && <label>{t("sample_transcript_34deff1c")}
      <textarea value={value.transcript} onChange={e => set('transcript', e.target.value)} placeholder={t("optional_used_by_enhanced_mode_f1f6f5fc")} />
    </label>}
  </>
}

export function VoiceForm({ item }: {item: Voice | Result}) {
  const { saveProfile, refresh, notify, onError } = useApp()
  const t = useText()
  const voice = 'authorized' in item ? item : undefined
  const [value, setValue] = useState<Profile>(voice ? { ...voice, tags: voice.tags.join(', ') } : { ...blank, language: item.language || 'auto' })
  const [busy, setBusy] = useState(false)
  const close = () => { if (!busy) saveProfile(null) }
  async function save() {
    setBusy(true)
    try {
      const body = { ...value, tags: tagList(value.tags) }
      if (voice) await api(voicePath(voice), body, 'PATCH')
      else await api('/voices/design/save', { ...body, audio_id: item.id })
      await refresh()
      saveProfile(null)
      notify(t("profile_saved_c7d1d953"))
    } catch (e) { onError((e as Error).message) } finally { setBusy(false) }
  }
  return <Modal title={voice ? t("edit_profile_13428cda") : t("save_synthetic_voice_c4cf7e3e")} onClose={close}>
    <form className="stack" onSubmit={e => { e.preventDefault(); void save() }}>
      <ProfileFields value={value} onChange={setValue} transcript={!!voice} />
      <div className="row end"><button type="button" onClick={close}>{t("cancel_996ca55b")}</button>
        <button className="primary" disabled={busy || !value.name.trim()}>{t("save_b0e4dc33")}</button></div>
    </form>
  </Modal>
}

export function Clone() {
  const { listen, onError, notify, refresh, useVoice, submitted, jobs, models, go } = useApp()
  const t = useText()
  const [files, setFiles] = useState<File[]>([])
  const [profile, setProfile] = useState(blank)
  const [start, setStart] = useState(0)
  const [end, setEnd] = useState<number | null>(null)
  const [trim, setTrim] = useState(true)
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [asr, setAsr] = useState(false)
  const [asrId, setAsrId] = useState<string>()
  const [saved, setSaved] = useState<Voice>()
  const job = jobs.find(j => j.id === asrId)
  useEffect(() => {
    api<{asr:boolean}>('/tools').then(out => setAsr(out.asr)).catch(() => undefined)
  }, [jobs.filter(j => j.kind === 'language_download' && j.status === 'done').length])
  const valid = files.length > 0 && consent && !!profile.name.trim() && (end === null || end > start)
  async function transcribe() {
    if (!files[0] || !consent) return
    const form = new FormData()
    form.set('file', files[0])
    form.set('language', profile.language)
    try {
      const queued = await api<Job>('/transcribe', form)
      setAsrId(queued.id)
      submitted(queued)
    } catch (e) { onError((e as Error).message) }
  }
  async function save() {
    setBusy(true)
    try {
      const form = new FormData()
      for (const [k,v] of Object.entries(profile)) form.set(k, v)
      for (const file of files) form.append('files', file)
      form.set('consent', 'true')
      form.set('start', String(start))
      if (end !== null) form.set('end', String(end))
      form.set('trim', String(trim))
      const voice = await api<Voice>('/voices/clone', form)
      setSaved(voice)
      await refresh()
      notify(t("voice_profile_created_7ddb7771"))
    } catch (e) { onError((e as Error).message) } finally { setBusy(false) }
  }
  return <form className="split" onSubmit={e => { e.preventDefault(); if (valid && !busy) void save() }}>
    <div className="stack">
      <section className="card stack">
        <h2>{t("record_or_import_samples_15634a9c")}</h2>
        <p>{t("use_clean_recordings_from_one_speaker_with_9b998339")}</p>
        <Recorder files={files} multiple onChange={next => { setFiles(next); setAsrId(undefined); setSaved(undefined); setConsent(false) }} listen={listen} onError={onError} />
        {files.length > 0 && <><Trim start={start} end={end} onChange={(a,b) => { setStart(a); setEnd(b) }} />
          <label className="row"><input type="checkbox" checked={trim} onChange={e => setTrim(e.target.checked)} />{t("trim_leading_and_trailing_silence_33f9e182")}</label></>}
      </section>
      {saved && <section className="card stack">
        <h2>{saved.name}</h2>
        <p>{t("duration_58e4d24d")} {clock(saved.metadata.duration || 0)} · {t("estimated_noise_530f409b")} {saved.metadata.noise_db?.toFixed(1) ?? '—'} dBFS</p>
        <div className="row wrap"><button type="button" className="outline" onClick={() => listen({url:saved.url,title:saved.name,subtitle:'VoxCPM2',autoplay:true})}><Play />{t("play_78f483c0")}</button>
          <button type="button" className="primary" onClick={() => useVoice(saved)}><AudioLines />{t("use_in_synthesis_2fdf3829")}</button></div>
      </section>}
    </div>
    <section className="card stack align-top">
      <h2>{t("voice_profile_d975a6ae")}</h2>
      <ProfileFields value={profile} onChange={setProfile} transcript />
      {asr && <button className="outline" type="button" disabled={!consent || files.length !== 1 || !!job && pending(job)} onClick={() => void transcribe()}>
        {job && pending(job) ? <LoaderCircle className="spin" /> : <AudioLines />}{t("transcribe_original_file_bf56213c")}</button>}
      {job?.status === 'done' && typeof job.detail?.text === 'string' && <>
        <blockquote>{job.detail.text}</blockquote>
        <button className="outline" type="button" onClick={() => setProfile({...profile,transcript:job.detail.text})}>{t("copy_to_transcript_field_805de325")}</button>
      </>}
      <label className="row"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} />
        {t("i_confirm_i_have_consent_or_the_necessary__0c3e637f")}</label>
      <button className="primary" disabled={!valid || busy}>{busy ? <LoaderCircle className="spin" /> : <Plus />}{t("create_profile_b135f804")}</button>
      {models.find(m => m.id === 'voxcpm2')?.installed === false &&
        <button className="link" type="button" onClick={() => go('models')}>{t("install_voxcpm2_to_generate_speech_73cff355")}</button>}
    </section>
  </form>
}

export function Library() {
  const { voices, listen, onError, refresh, notify, saveProfile, useVoice, go } = useApp()
  const t = useText()
  const [search, setSearch] = useState('')
  const [type, setType] = useState('')
  const [tag, setTag] = useState('')
  const [sort, setSort] = useState('new')
  const [importing, showImport] = useState(false)
  const [consented, setConsented] = useState(false)
  const [pack, setPack] = useState<File>()
  const [busy, setBusy] = useState(false)
  const [remove, setRemove] = useState<Voice>()
  const visible = voices.filter(v => (!type || v.type === type) && (!tag || v.tags.includes(tag))
    && [v.name, v.description, ...v.tags].join(' ').toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a,b) => sort === 'name' ? a.name.localeCompare(b.name) : b.created_at.localeCompare(a.created_at))
  const tags = [...new Set(voices.flatMap(v => v.tags))].sort()
  async function change(action: () => Promise<unknown>, message: string) {
    setBusy(true)
    try { await action(); await refresh(); notify(message) }
    catch (e) { onError((e as Error).message) }
    finally { setBusy(false) }
  }
  return <div className="stack">
    <div className="card row wrap">
      <label className="row flex"><Search /><input type="search" aria-label={t("find_voices_c51b7374")} placeholder={t("search_by_name_or_tag_5d46f646")} value={search} onChange={e => setSearch(e.target.value)} /></label>
      <Select aria-label={t("type_7be39770")} value={type} onChange={e => setType(e.target.value)}><option value="">{t("all_types_9e63d218")}</option><option value="design">Voice Design</option><option value="clone">{t("clone_b8763490")}</option></Select>
      {tags.length > 0 && <Select aria-label="Tag" value={tag} onChange={e => setTag(e.target.value)}><option value="">{t("all_tags_0b79781d")}</option>{tags.map(s=><option key={s}>{s}</option>)}</Select>}
      <Select aria-label={t("sort_2b5ded74")} value={sort} onChange={e => setSort(e.target.value)}><option value="new">{t("newest_1da36c38")}</option><option value="name">A–Z</option></Select>
      <button className="outline" onClick={() => { setPack(undefined); setConsented(false); showImport(true) }}><FileUp />{t("import_83b52103")}</button>
      <button className="primary" onClick={() => go('clone')}><Plus />{t("new_profile_c4c2c204")}</button>
    </div>
    {visible.length === 0 && <section className="card"><p>{t("no_voices_match_these_filters_4478a78b")}</p></section>}
    <div className="grid">
      {visible.map(voice => <article key={voice.id} className="card stack">
        <div className="row"><Avatar name={voice.name} /><div className="flex"><h2 className="ellipsis">{voice.name}</h2>
          <small>{voice.type === 'design' ? 'Voice Design' : t("authorized_clone_03080ac8")} · {voice.language.toUpperCase()}</small></div>
          <IconButton label={t("play_78f483c0")} onClick={() => listen({url:voice.url,title:voice.name,subtitle:voice.model,autoplay:true})}><Play /></IconButton>
        </div>
        {voice.description && <p className="break">{voice.description}</p>}
        {voice.tags.length > 0 && <div className="row wrap">{voice.tags.map(s => <span className="badge" key={s}>{s}</span>)}</div>}
        <div className="row wrap">
          <button className="outline" onClick={() => useVoice(voice)}>{t("use_voice_206792e3")}</button>
          <IconButton label={t("edit_91faefe7")} onClick={() => saveProfile(voice)}><Pencil /></IconButton>
          <IconButton label={t("duplicate_d83e94a1")} disabled={busy} onClick={() => void change(() => api(voicePath(voice) + '/duplicate', {}), t("voice_duplicated_b42654c6"))}><Copy /></IconButton>
          <IconButton label={t("export_profile_24036b09")} onClick={async () => {
            try { download(await api<Blob>(voicePath(voice) + '/export'), 'voice-' + voice.id.slice(0,8) + '.zip') }
            catch (e) { onError((e as Error).message) }
          }}><Download /></IconButton>
          <IconButton label={t("delete_126a7a10")} className="danger" onClick={() => setRemove(voice)}><Trash2 /></IconButton>
        </div>
      </article>)}
    </div>
    {importing && <Modal title={t("import_voice_profile_f9d84243")} onClose={() => !busy && showImport(false)}>
      <input type="file" accept=".zip,application/zip" onChange={e => setPack(e.target.files?.[0])} />
      <label className="row"><input type="checkbox" checked={consented} onChange={e => setConsented(e.target.checked)} />{t("i_have_consent_or_the_necessary_rights_to__d60f8182")}</label>
      <button className="primary" disabled={busy || !pack || !consented} onClick={() => {
        if (!pack) return
        const data = new FormData()
        data.set('file', pack); data.set('consent', 'true')
        void change(async () => { await api('/voices/import', data); showImport(false) }, t("profile_imported_7bc16610"))
      }}>{t("import_83b52103")}</button>
    </Modal>}
    {remove && <Modal title={t("delete_profile_10518e57")} onClose={() => !busy && setRemove(undefined)}>
      <p>{remove.name}</p><div className="row end"><button onClick={() => setRemove(undefined)}>{t("cancel_996ca55b")}</button>
        <button className="danger outline" disabled={busy} onClick={() => void change(async () => {
          await api(voicePath(remove), undefined, 'DELETE'); setRemove(undefined)
        }, t("voice_deleted_458bd261"))}>{t("delete_126a7a10")}</button></div>
    </Modal>}
  </div>
}
