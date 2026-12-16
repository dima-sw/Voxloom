import { RotateCcw } from 'lucide-react'
import { useText } from './ui'

export const defaults = {
  speed: 1, pitch: 0, volume: 0, bass: 0, treble: 0, denoise: 0, compressor: 1,
  deesser: 0, limiter: -1, fade_in: 0, fade_out: 0, reverb: 0, trim_start: 0,
  trim_end: null as number | null, normalize: false, lufs: null as number | null
}
export type EffectsState = typeof defaults
type Control = Exclude<keyof EffectsState, 'trim_start' | 'trim_end' | 'normalize' | 'lufs'>

export function Trim({ start, end, onChange }: { start: number, end: number | null, onChange: (start: number, end: number | null) => void }) {
  const t = useText()
  return <div className="pair">
    <label>{t("start_s_f903ba4a")}
      <input type="number" min={0} step={0.01} value={start || ''} placeholder="0" onChange={e => onChange(+e.target.value, end)} />
    </label>
    <label>{t("end_s_e8ab12ec")}
      <input type="number" min={start + 0.01} step={0.01} value={end ?? ''} placeholder={t("end_of_track_24cbdc67")}
        onChange={e => onChange(start, e.target.value === '' ? null : +e.target.value)} />
    </label>
  </div>
}

export function Effects({ value, onChange }: { value: EffectsState, onChange: (value: EffectsState) => void }) {
  const t = useText()
  const update = (patch: Partial<EffectsState>) => onChange({ ...value, ...patch })
  const controls: [Control, string, number, number, number, string][] = [
    ['speed', t("speed_702935ea"), 0.5, 2, 0.01, '×'],
    ['pitch', t("pitch_103bc09f"), -12, 12, 0.1, 'st'],
    ['volume', t("gain_cc0451d4"), -60, 24, 0.1, 'dB'],
    ['denoise', t("noise_reduction_3b1be046"), 0, 30, 0.1, 'dB'],
    ['bass', t("bass_7f379f70"), -15, 15, 0.1, 'dB'],
    ['treble', t("treble_5c0aacbd"), -15, 15, 0.1, 'dB'],
    ['compressor', t("compressor_58cd0959"), 1, 12, 0.1, '∶1'],
    ['deesser', 'De-esser', 0, 1, 0.01, ''],
    ['reverb', t("reverb_2e402bc4"), 0, 1, 0.01, ''],
    ['limiter', 'Limiter', -18, 0, 0.1, 'dB'],
    ['fade_in', 'Fade-in', 0, 10, 0.01, 's'],
    ['fade_out', 'Fade-out', 0, 10, 0.01, 's']
  ]
  return <section className="stack">
    <div className="row spread">
      <h3>{t("dsp_effects_198dd325")}</h3>
      <button className="link" type="button" onClick={() => onChange(defaults)}><RotateCcw className="tiny" />{t("reset_e4aa5bd3")}</button>
    </div>
    <Trim start={value.trim_start} end={value.trim_end} onChange={(trim_start, trim_end) => update({ trim_start, trim_end })} />
    {controls.map(([key, label, min, max, step, unit]) => <label key={key}>
      <span className="row spread"><span>{label}</span><span className="mono muted">{value[key]} {unit}</span></span>
      <input type="range" min={min} max={max} step={step} value={value[key]} onChange={e => update({ [key]: +e.target.value })} />
    </label>)}
    <label className="row">
      <input type="checkbox" checked={value.normalize} onChange={e => update({ normalize: e.target.checked, lufs: null })} />
      {t("peak_normalization_24216059")}
    </label>
    <label className="row">
      <input type="checkbox" checked={value.lufs !== null} onChange={e => update({ lufs: e.target.checked ? -16 : null, normalize: false })} />
      {t("loudness_normalization_985cd601")}
    </label>
    {value.lufs !== null && <label>
      <span className="mono muted">{value.lufs} LUFS</span>
      <input type="range" min={-36} max={-8} step={0.1} value={value.lufs} onChange={e => update({ lufs: +e.target.value })} />
    </label>}
  </section>
}
