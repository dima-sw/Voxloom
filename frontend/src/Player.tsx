import { useEffect, useRef, useState } from 'react'
import { AudioLines, Download, Pause, Play, RotateCcw, RotateCw, Volume2, VolumeX } from 'lucide-react'
import WaveSurfer from 'wavesurfer.js'
import { clock, IconButton, useStored, useText } from './ui'

export interface Source {
  url: string
  title: string
  subtitle: string
  id?: string
  autoplay?: boolean
}

export function Player({ source, onExport, onError }: {
  source: Source | null
  onExport: () => void
  onError: (message: string) => void
}) {
  const box = useRef<HTMLDivElement>(null)
  const wave = useRef<WaveSurfer | null>(null)
  const [playing, setPlaying] = useState(false)
  const [volume, setVolume] = useStored('volume', 0.8)
  const [time, setTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const t = useText()
  const fail = useRef(onError)
  fail.current = onError
  const toggle = () => wave.current?.playPause().catch(e => fail.current(e.message))
  useEffect(() => {
    setTime(0)
    setDuration(0)
    setPlaying(false)
    if (!source || !box.current) return
    const engine = WaveSurfer.create({
      container: box.current, height: 48, waveColor: '#777981', progressColor: '#ff946f',
      cursorColor: '#ffb18e', barWidth: 2, barRadius: 2, barGap: 1.5, dragToSeek: true,
    })
    wave.current = engine
    engine.on('play', () => setPlaying(true))
    engine.on('pause', () => setPlaying(false))
    engine.on('timeupdate', setTime)
    engine.on('ready', seconds => {
      setDuration(seconds)
      if (source.autoplay) engine.play().catch(e => {
        if (e.name !== 'NotAllowedError' && e.name !== 'AbortError') fail.current(e.message)
      })
    })
    engine.load(source.url).catch(e => {
      if (e.name !== 'AbortError' && engine === wave.current) fail.current(e.message)
    })
    return () => { wave.current = null; engine.destroy() }
  }, [source])
  useEffect(() => { wave.current?.setVolume(volume) }, [volume, source])
  useEffect(() => {
    function keyboard(e: KeyboardEvent) {
      if (e.code === 'Space' && e.ctrlKey && !e.repeat && duration) {
        e.preventDefault()
        toggle()
      }
    }
    window.addEventListener('keydown', keyboard)
    return () => window.removeEventListener('keydown', keyboard)
  }, [duration])
  const skip = (n: number) => wave.current?.skip(n)
  return <footer className="player row">
    <div className="track row">
      <span className={'cover ' + (source ? 'selected' : '')}><AudioLines /></span>
      <div className="flex">
        <b className="ellipsis" title={source?.title}>{source?.title || t("player_95029455")}</b>
        <small className="ellipsis">{source?.subtitle || t("no_track_selected_14db64d7")}</small>
      </div>
    </div>
    <div className="row transport">
      <IconButton label={t("back_5_seconds_0e2deea3")} onClick={() => skip(-5)} disabled={!duration}><RotateCcw /></IconButton>
      <IconButton className="play" label={(playing ? t("pause_c6d4c569") : t("play_21897365")) + ' (Ctrl + Space)'} onClick={toggle} disabled={!duration}>
        {playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
      </IconButton>
      <IconButton label={t("forward_5_seconds_c83c9201")} onClick={() => skip(5)} disabled={!duration}><RotateCw /></IconButton>
    </div>
    <span className="mono">{clock(time)}</span>
    <div className={'wave flex ' + (duration ? '' : 'flat')} ref={box} />
    <span className="mono muted">{clock(duration)}</span>
    <div className="row volume">
      <IconButton label={volume ? t("mute_59819c0c") : t("unmute_29855822")} onClick={() => setVolume(volume ? 0 : 0.8)}>
        {volume ? <Volume2 /> : <VolumeX />}
      </IconButton>
      <input type="range" min="0" max="1" step="0.01" value={volume} aria-label="Volume" onChange={e => setVolume(+e.target.value)} />
    </div>
    <button className="outline export" disabled={!source?.id || !duration} onClick={onExport} aria-label={t("export_e472f62b")}>
      <Download /><span>{t("export_e472f62b")}</span>
    </button>
  </footer>
}
