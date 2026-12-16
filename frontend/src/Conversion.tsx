import { useState } from 'react'
import { AudioLines, CircleStop, Play } from 'lucide-react'
import { api, pending, source, type Job } from './api'
import { useApp } from './main'
import { Select, useText } from './ui'

export function Conversion() {
  const { models, voices, jobs, status, submitted, onError, listen, go } = useApp()
  const t = useText()
  const [file, setFile] = useState<File>()
  const [target, setTarget] = useState<File>()
  const [voice, setVoice] = useState('')
  const [device, setDevice] = useState(status?.cuda === false ? 'cpu' : 'cuda')
  const [consent, setConsent] = useState(false)
  const [sending, setSending] = useState(false)
  const [key, setKey] = useState('')
  const model = models.find(row => row.id === 'openvoice')
  const job = jobs.find(row => row.id === key)
  const busy = sending || !!job && pending(job)
  const result = job?.results[0]

  async function convert() {
    if (!file || !consent || (!target && !voice)) return
    setSending(true)
    try {
      const body = new FormData()
      body.append('file', file)
      body.append('device', device)
      body.append('consent', 'true')
      if (voice) body.append('voice_id', voice)
      else if (target) body.append('reference', target)
      const created = await api<Job>('/voice-conversion', body)
      setKey(created.id)
      submitted(created)
    } catch (error) {
      onError((error as Error).message)
    } finally { setSending(false) }
  }

  return <section className="card stack">
    <div className="row"><AudioLines /><h2>{t("direct_timbre_conversion_83c3cbd2")}</h2></div>
    <p>{t("transform_a_speech_recording_with_openvoic_ba16da0d")}</p>
    {!model?.installed && <div><button className="outline" onClick={()=>go('models')}>{t("install_openvoice_v2_b3878d5b")}</button></div>}
    <div className="pair">
      <label>{t("source_recording_cfb8aaf9")}<input type="file" accept="audio/*,.flac,.m4a"
        onChange={event=>setFile(event.target.files?.[0])} /></label>
      <label>{t("target_voice_profile_9d1f6d98")}<Select value={voice} onChange={event=>setVoice(event.target.value)}>
        <option value="">{t("upload_a_reference_ea53166a")}</option>
        {voices.filter(row=>row.authorized).map(row=><option key={row.id} value={row.id}>{row.name}</option>)}
      </Select></label>
      {!voice && <label>{t("reference_recording_a39f1d45")}<input type="file" accept="audio/*,.flac,.m4a"
        onChange={event=>setTarget(event.target.files?.[0])} /></label>}
      <label>{t("device_18cf95ae")}<Select value={device} onChange={event=>setDevice(event.target.value)}>
        {status?.cuda !== false && <option value="cuda">NVIDIA CUDA</option>}
        <option value="cpu">CPU</option>
      </Select></label>
    </div>
    <label className="row"><input type="checkbox" checked={consent} onChange={event=>setConsent(event.target.checked)} />
      {t("i_have_permission_to_use_the_recording_and_41a44227")}</label>
    <div className="row wrap">
      <button className="primary" disabled={!model?.installed || !file || (!target&&!voice) || !consent || busy}
        onClick={()=>void convert()}>{t("convert_audio_485d0ac2")}</button>
      {job && pending(job) && <><progress className="flex" max={100} value={job.progress} />
        <button onClick={()=>api('/jobs/'+job.id+'/cancel',{}).catch(error=>onError(error.message))}><CircleStop />{t("cancel_996ca55b")}</button></>}
      {result && <button className="outline" onClick={()=>listen(source(result))}><Play />{t("play_result_f99a78af")}</button>}
    </div>
    {job?.error && <p className="error">{job.error}</p>}
  </section>
}
