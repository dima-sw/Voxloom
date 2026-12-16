import { useEffect, useRef, useState } from 'react'
import { CircleStop, Plus, Trash2 } from 'lucide-react'
import { api, pending, type Job, type Speech } from './api'
import { useApp } from './main'
import { IconButton, Modal, useText } from './ui'

interface Rule { word: string; replacement: string }
interface Dictionary { rules: Rule[]; espeak: boolean }
interface Preview { text: string; matches: (Rule & {count: number})[] }

export function Pronunciation({ speech, close }: {speech:Speech; close:()=>void}) {
  const {jobs, submitted, onError, notify} = useApp()
  const t = useText()
  const [rules, setRules] = useState<Rule[]>([])
  const [loaded, setLoaded] = useState(false)
  const [espeak, setEspeak] = useState(false)
  const [ipa, setIpa] = useState<{row:number; left:string; right:string}>()
  const [script, setScript] = useState(speech.text || 'È un panorama magnifico.')
  const [preview, setPreview] = useState<Preview>()
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState(false)
  const players = useRef<HTMLDivElement>(null)
  const job = jobs.find(row=>row.id === key)
  const entries = rules.filter(row=>row.word.trim() || row.replacement.trim())
  const working = busy || !!job && pending(job)
  const fail = (error: unknown) => onError((error as Error).message)

  useEffect(() => {
    api<Dictionary>('/pronunciation').then(data => {
      setRules(data.rules)
      setEspeak(data.espeak)
      setLoaded(true)
    }).catch(error=>onError(error.message))
  }, [onError])

  function change(index:number, field:keyof Rule, value:string) {
    setRules(rows=>rows.map((entry,i)=>i===index?{...entry,[field]:value}:entry))
    setPreview(undefined)
    setIpa(undefined)
  }

  async function save() {
    setBusy(true)
    try {
      const updated = await api<Dictionary>('/pronunciation',{rules:entries},'PUT')
      setRules(updated.rules)
      notify(t("dictionary_saved_aa120741"))
    } catch (error) { fail(error) } finally { setBusy(false) }
  }

  async function analyze(row:Rule, index:number) {
    try {
      const data = await api<{ipa:[string,string]}>('/pronunciation/phonetics',{words:[row]})
      setIpa({row:index,left:data.ipa[0],right:data.ipa[1]})
    } catch (error) { fail(error) }
  }

  async function review(compare:boolean) {
    setBusy(true)
    try {
      const data = await api<Preview>('/pronunciation/preview',{text:script,rules:entries})
      setPreview(data)
      if (compare && data.matches.length) {
        const queued = await api<Job>('/pronunciation/compare',{
          speech:{...speech,text:script,language:'it',model:'voxcpm2',stream:false},rules:entries
        })
        setKey(queued.id)
        submitted(queued)
      }
    } catch (error) { fail(error) } finally { setBusy(false) }
  }

  return <Modal title={t("italian_pronunciation_dictionary_49d512ee")} onClose={close} className="pronunciation-dialog">
    <p>{t("add_an_alternative_spelling_for_a_whole_wo_0b2ad799")}</p>
    <div className="stack field">
      {rules.map((entry,index)=><div className="stack field" key={index}>
        <div className="row">
          <label className="flex">{t("word_23d1b445")}<input value={entry.word} onChange={e=>change(index,'word',e.target.value)} /></label>
          <label className="flex">{t("alternative_spelling_8d25b39f")}<input value={entry.replacement} onChange={e=>change(index,'replacement',e.target.value)} /></label>
          <IconButton label={t("remove_rule_75b8fdcc")} onClick={()=>{
            setRules(rules.filter((_,i)=>i!==index)); setPreview(undefined); setIpa(undefined)
          }}><Trash2 /></IconButton>
        </div>
        {espeak && <div className="row wrap">
          <button className="link" disabled={!entry.word.trim()||!entry.replacement.trim()} onClick={()=>analyze(entry,index)}>eSpeak NG · IPA</button>
          {ipa?.row===index && <small>{ipa.left} → {ipa.right} · {t("independent_espeak_analysis_a4adf931")}</small>}
        </div>}
      </div>)}
      <div className="row wrap">
        <button className="outline" disabled={!loaded||rules.length>=250} onClick={()=>setRules([...rules,{word:'',replacement:''}])}><Plus />{t("add_rule_bcc81d53")}</button>
        <button className="outline" disabled={!loaded||busy} onClick={()=>void save()}>{t("save_dictionary_894d8869")}</button>
      </div>
    </div>
    <hr />
    <label>{t("test_sentence_5326097e")}<textarea value={script}
      onChange={e=>{setScript(e.target.value);setPreview(undefined)}} /></label>
    <div className="row wrap">
      <button className="outline" disabled={!script.trim()||!entries.length||working} onClick={()=>void review(false)}>{t("show_text_with_rules_ef66dfff")}</button>
      <button className="primary" disabled={!script.trim()||!entries.length||working} onClick={()=>void review(true)}>{t("generate_a_b_comparison_cc063649")}</button>
    </div>
    {preview && <div className="stack field">
      <small>{t("text_with_rules_db4c02b4")}</small><p className="break">{preview.text}</p>
      <small>{preview.matches.length ? preview.matches.map(row=>row.word+' ×'+row.count).join(' · ') :
        t("no_substitution_in_this_sentence_a311705c")}</small>
    </div>}
    {job && pending(job) && <div className="row">
      <progress className="flex" max={100} value={job.progress} />
      <IconButton label={t("cancel_996ca55b")} onClick={()=>api('/jobs/'+job.id+'/cancel',{}).catch(fail)}><CircleStop /></IconButton>
    </div>}
    {job?.error && <p className="error">{job.error}</p>}
    {!!job?.results.length && <div className="pair" ref={players}>
      {job.results.map(result=>{
        const title = result.pronunciation_variant === 'original' ? t("a_original_da8e4ee5") : t("b_with_dictionary_5748132d")
        return <label key={result.id}>{title}<audio aria-label={title} controls preload="metadata" src={result.url} onPlay={event=>{
          players.current?.querySelectorAll('audio').forEach(player=>{ if (player!==event.currentTarget) player.pause() })
        }} /></label>
      })}
    </div>}
    <small>{t("a_and_b_use_the_same_seed_and_settings_alt_b0c743df")}</small>
  </Modal>
}
