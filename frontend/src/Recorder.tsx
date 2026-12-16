import { useEffect, useRef, useState } from 'react'
import { FileAudio2, Mic, Play, Square, UploadCloud, X } from 'lucide-react'
import { clock, fileSize, IconButton, useText } from './ui'
import type { Source } from './Player'

const formats = 'audio/*,video/*,.flac,.wav,.ogg,.m4a,.mp3,.mov,.mp4,.mkv,.webm'

function InputFile({ file, listen, remove }: { file: File, listen: (source: Source | null) => void, remove: () => void }) {
  const t = useText()
  const [url, setUrl] = useState('')
  useEffect(() => {
    const path = URL.createObjectURL(file)
    setUrl(path)
    return () => URL.revokeObjectURL(path)
  }, [file])
  return <div className="row">
    <FileAudio2 className="muted" />
    <div className="flex">
      <b className="ellipsis" title={file.name}>{file.name}</b>
      <small>{fileSize(file.size)}</small>
    </div>
    <IconButton label={t("listen_to_file_89b20987")} onClick={() => listen({ url, title: file.name, subtitle: t("original_d8a30f33"), autoplay: true })}><Play /></IconButton>
    <IconButton label={t("remove_37f6f33e")} className="danger" onClick={remove}><X /></IconButton>
  </div>
}

interface RecorderProps {
  files: File[]
  multiple?: boolean
  onChange: (files: File[]) => void
  onError: (message: string) => void
  listen: (source: Source | null) => void
}

export function Recorder({ files, multiple, onChange, onError, listen }: RecorderProps) {
  const input = useRef<HTMLInputElement>(null)
  const recorder = useRef<MediaRecorder | null>(null)
  const [elapsed, setElapsed] = useState<number | null>(null)
  const [pending, setPending] = useState(false)
  const [drag, setDrag] = useState(false)
  const t = useText()
  const active = elapsed !== null
  const mounted = useRef(true)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      recorder.current?.stream.getTracks().forEach(track => track.stop())
    }
  }, [])
  useEffect(() => {
    if (!active) return
    const start = Date.now()
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - start) / 1000)), 250)
    return () => clearInterval(timer)
  }, [active])
  const append = (incoming: File[]) => {
    if (!incoming.length) return
    listen(null)
    onChange(multiple ? [...files, ...incoming] : [incoming[0]])
  }
  async function record() {
    if (active) {
      recorder.current?.stop()
      return
    }
    let stream: MediaStream | undefined
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) throw new Error(t("microphone_unavailable_cef4a478"))
      listen(null)
      setPending(true)
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, autoGainControl: false } })
      if (!mounted.current) return stream.getTracks().forEach(track => track.stop())
      const mic = new MediaRecorder(stream)
      recorder.current = mic
      const chunks: Blob[] = []
      mic.ondataavailable = e => { if (e.data.size) chunks.push(e.data) }
      mic.onstop = () => {
        mic.stream.getTracks().forEach(track => track.stop())
        recorder.current = null
        if (!mounted.current) return
        setElapsed(null)
        const extension = mic.mimeType.includes('mp4') ? 'm4a' : 'webm'
        if (!chunks.length) return onError(t("empty_recording_957384ab"))
        append([new File(chunks, 'Mic-' + Date.now() + '.' + extension, {type: mic.mimeType})])
      }
      mic.onerror = () => onError(t("recording_failed_4c43fa77"))
      mic.start()
      setElapsed(0)
    } catch (e) {
      stream?.getTracks().forEach(track => track.stop())
      onError((e as Error).message)
    } finally { setPending(false) }
  }
  return <div className="stack">
    <input type="file" accept={formats} multiple={multiple} ref={input} hidden style={{ display: 'none' }}
      onChange={e => { append(Array.from(e.target.files || [])); e.target.value = '' }} />
    <button className={'drop ' + (drag ? 'on' : '')} type="button" disabled={active || pending}
      onClick={() => input.current?.click()} onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
      onDrop={e => { e.preventDefault(); setDrag(false); if (!active && !pending) append(Array.from(e.dataTransfer.files)) }}>
      <UploadCloud className="big accent" />
      {t("drop_or_choose_a_file_b4989bcb")}
      <small>WAV · MP3 · FLAC · M4A · {t("local_video_5e080b26")}</small>
    </button>
    <button className={'outline ' + (active ? 'danger' : '')} type="button" onClick={record} disabled={pending}>
      {active ? <><Square fill="currentColor" /> {t("stop_57a4bce9")} · {clock(elapsed)}</> : <><Mic />{t("record_from_microphone_cb99e0b4")}</>}
    </button>
    {files.map((file, i) => <InputFile key={file.name + i} file={file} listen={listen}
      remove={() => { listen(null); onChange(files.filter((_, n) => n !== i)) }} />)}
  </div>
}
