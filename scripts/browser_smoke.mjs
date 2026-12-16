import assert from 'node:assert/strict'
import { execFileSync, spawn } from 'node:child_process'
import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'

const id = Date.now()
const folder = path.resolve('.cache', 'ui-smoke', 'browser-' + id)
await mkdir(folder, { recursive: true })
const baseURL = 'http://127.0.0.1:8765'
const running = await fetch(baseURL, { signal: AbortSignal.timeout(1000) }).then(() => true, () => false)
if (running) throw new Error('Port 8765 is already in use. Stop the running studio before testing.')
const workspace = path.join(folder, 'data')
await mkdir(workspace)
await writeFile(path.join(workspace, 'model-directory.json'),JSON.stringify({root:path.resolve(process.env.LVS_TEST_MODELS || 'models')}))
const python = path.resolve('.venv', 'Scripts', 'python.exe')
const env = { ...process.env, LVS_DATA: workspace }
execFileSync(python, ['-m','backend.models','--model','kokoro','verify'], {env, stdio:'pipe'})
const advanced = process.argv.includes('--advanced')
const pronunciation = process.argv.includes('--pronunciation')
if (pronunciation) execFileSync(python, ['-m','backend.models','verify'], {env, stdio:'pipe'})
if (advanced) {
  for (const id of ['openvoice','diarization','bandit'])
    execFileSync(python, ['-m','backend.models','--model',id,'verify'], {env, stdio:'pipe'})
}
const server = spawn(python, ['-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8765','--no-access-log'],
  {env, windowsHide:true, stdio:'ignore'})
const browser = process.env.LVS_EDGE || path.join(process.env['ProgramFiles(x86)'], 'Microsoft', 'Edge', 'Application', 'msedge.exe')
const edge = spawn(browser, [
  '--headless=new', '--remote-debugging-port=0', '--disable-background-networking',
  '--disable-component-update', '--disable-extensions', '--no-first-run', '--no-default-browser-check', '--mute-audio',
  '--window-size=1440,1000', '--user-data-dir=' + path.join(folder, 'profile'), 'about:blank'
], { windowsHide: true, stdio: 'ignore' })

async function until(fn, description, ms = 10000) {
  const end = Date.now() + ms
  do {
    const value = await fn()
    if (value) return value
    await sleep(140)
  } while (Date.now() < end)
  throw new Error('Timed out: ' + description)
}

let socket, ready = false
try {
  await until(() => fetch(baseURL + '/api/health').then(r => r.ok, () => false), 'local backend')
  ready = true
  const port = await until(async () => {
    try { return (await readFile(path.join(folder, 'profile', 'DevToolsActivePort'), 'utf8')).split(/\r?\n/)[0] }
    catch (error) { if (error.code !== 'ENOENT') throw error }
  }, 'Edge DevTools')
  const page = await until(async () => {
    const targets = await fetch('http://127.0.0.1:' + port + '/json').then(r => r.json())
    return targets.find(target => target.type === 'page' && target.url === 'about:blank')
  }, 'Edge page target')
  socket = new WebSocket(page.webSocketDebuggerUrl)
  await new Promise((resolve,reject) => {
    socket.addEventListener('open', resolve, {once:true})
    socket.addEventListener('error', reject, {once:true})
  })

  let next = 0
  const queue = new Map(), exceptions = []
  socket.addEventListener('message', e => {
    const data = JSON.parse(e.data)
    if (data.id && queue.has(data.id)) {
      const {resolve,reject} = queue.get(data.id)
      queue.delete(data.id)
      if (data.error) reject(new Error(data.error.message))
      else resolve(data.result)
    }
    if (data.method === 'Runtime.exceptionThrown') {
      exceptions.push(data.params.exceptionDetails.exception?.description ?? data.params.exceptionDetails.text)
    }
    if (data.method === 'Log.entryAdded' && data.params.entry.source === 'security') exceptions.push(data.params.entry.text)
  })
  const call = (method, params = {}) => new Promise((resolve,reject) => {
    const message = ++next
    queue.set(message,{resolve,reject})
    socket.send(JSON.stringify({id:message,method,params}))
  })
  async function evaluate(expression) {
    const r = await call('Runtime.evaluate', {expression,awaitPromise:true,returnByValue:true,userGesture:true})
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || expression)
    return r.result.value
  }
  async function click(attr) {
    await evaluate(`(() => { const button = document.querySelector(${JSON.stringify(attr)}); if (!button || button.disabled) throw new Error('Missing button ' + ${JSON.stringify(attr)}); button.click() })()`)
  }
  async function heading(value) {
    try { await until(() => evaluate('document.querySelector("h1")?.textContent === ' + JSON.stringify(value)), value) }
    catch (e) {
      console.error(await evaluate('location.href + " " + document.body.innerText.slice(0, 400)'), exceptions)
      throw e
    }
  }
  async function nav(value) { await click('nav button[aria-label="' + value + '"]'); await heading(value) }
  async function change(selector, value) {
    await evaluate(`(() => { const el = document.querySelector(${JSON.stringify(selector)});
      const prototype = el.tagName === 'SELECT' ? HTMLSelectElement.prototype :
        el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(prototype, 'value').set.call(el, ${JSON.stringify(value)});
      el.dispatchEvent(new Event('input',{bubbles:true})); el.dispatchEvent(new Event('change',{bubbles:true})); })()`)
  }
  async function screenshot(name) {
    const capture = await call('Page.captureScreenshot',{format:'png'})
    await writeFile(path.join(folder,name+'.png'),Buffer.from(capture.data,'base64'))
  }

  await call('Runtime.enable')
  await call('Page.enable')
  await call('Log.enable')
  await call('Page.setDownloadBehavior', {behavior:'allow',downloadPath:folder})
  await call('Page.navigate',{url:'http://127.0.0.1:8765/'})
  await heading('Text to speech')
  await change('.composer .language select', 'it')
  await click('header button[title="Passa all’italiano"]')
  await heading('Sintesi vocale')
  assert.equal(await evaluate('document.querySelector(".composer .language select").value'), 'it')
  await call('Page.reload')
  await heading('Sintesi vocale')
  await until(() => evaluate('Array.from(document.querySelectorAll("select option")).some(o=>o.value==="kokoro")'), 'Model catalog')
  await screenshot('sintesi')
  await change('.config select:has(option[value="kokoro"])', 'kokoro')
  await change('textarea.script', 'La luce del mattino attraversa le finestre. Oggi proviamo la nostra voce italiana nello studio.')
  await until(() => evaluate('!document.querySelector(".composer button[title=\\"Ctrl + Enter\\"]")?.disabled'), 'Generate enabled')
  await click('.composer button[title="Ctrl + Enter"]')
  const row = await until(async () => {
    const jobs = await fetch('http://127.0.0.1:8765/api/jobs').then(r => r.json())
    const job = jobs.find(j => j.kind === 'tts' && j.params.model === 'kokoro')
    if (job?.status === 'error') throw new Error(job.error)
    return job?.status === 'done' ? job.results[0] : null
  }, 'real Kokoro inference', 90000)
  assert(row.duration > 1)
  await until(() => evaluate('!document.querySelector(".player .export").disabled'), 'Waveform ready')
  await click('.player .play')
  await until(() => evaluate('document.querySelector(".player .play").getAttribute("aria-label").startsWith("Pausa")'), 'Audio playing')
  await click('.player .play')
  await screenshot('waveform')
  await click('.player .export')
  await change('dialog select:has(option[value="mp3"])','mp3')
  await click('dialog button.primary')
  const download = await until(async () => (await readdir(folder)).find(file => file.endsWith('.mp3')), 'MP3 export')
  const output = await readFile(path.join(folder,download))
  assert(output.length > 1024)
  assert(output.subarray(0,3).toString() === 'ID3' || output[0] === 255)
  await nav('Clona voce')
  await evaluate(`(async () => {
    const blob = await fetch(${JSON.stringify(row.url)}).then(r => r.blob())
    const drop = new DataTransfer()
    drop.items.add(new File([blob], 'Campione di prova.wav', {type:'audio/wav'}))
    const input = document.querySelector('input[type=file]')
    input.files = drop.files
    input.dispatchEvent(new Event('change',{bubbles:true}))
  })()`)
  await change('.content form input[required]', 'Voce di verifica interfaccia')
  await click('.content form .align-top input[type=checkbox]')
  await click('.content form .align-top .primary')
  await until(() => evaluate('document.querySelector(".content form button[type=button].primary")?.textContent.includes("Usa in sintesi")'), 'Clone profile saved')
  await screenshot('clonazione')
  await nav('Le mie voci')
  assert(await evaluate('document.querySelector(".content article h2")?.textContent === "Voce di verifica interfaccia"'))
  await nav('Studio')
  await click('.content button.primary')
  await until(() => evaluate('!!document.querySelector(".timeline")'), 'Studio project created')
  await until(() => evaluate(`Array.from(document.querySelectorAll('select[aria-label="File esistente"] option')).some(o => o.value === "${row.id}")`), 'Studio asset list')
  await change('select[aria-label="File esistente"]',row.id)
  await click('button[aria-label="Aggiungi file alla traccia"]')
  await until(() => evaluate('!!document.querySelector(".timeline-clip")'), 'Audio clip on timeline')
  await screenshot('studio')
  await click('.content button.primary')
  const mixed = await until(async () => {
    const jobs = await fetch(baseURL + '/api/jobs').then(r => r.json())
    const job = jobs.find(j => j.kind === 'mix')
    if (job?.status === 'error') throw new Error(job.error)
    return job?.status === 'done' && job.results[0]
  }, 'studio mix')
  assert(Math.abs(mixed.duration - row.duration) < .02)
  const extra = []
  if (advanced) {
    async function attachSource() {
      await evaluate(`(async () => {
        const wav = await fetch(${JSON.stringify(row.url)}).then(r => r.blob())
        const files = new DataTransfer()
        files.items.add(new File([wav],'Sorgente sintetica.wav',{type:'audio/wav'}))
        const input = document.querySelector('.content input[type=file]')
        input.files = files.files
        input.dispatchEvent(new Event('change',{bubbles:true}))
      })()`)
    }
    async function done(kind) {
      return until(async () => {
        const jobs = await fetch(baseURL + '/api/jobs').then(r=>r.json())
        const job = jobs.find(row=>row.kind===kind)
        if (job?.status === 'error') throw new Error(job.error)
        return job?.status === 'done' && job
      }, kind, 90000)
    }
    async function namedButton(text) {
      await until(() => evaluate(`Array.from(document.querySelectorAll('.content button')).some(el=>el.textContent.trim()===${JSON.stringify(text)} && !el.disabled)`), text)
      await evaluate(`(() => {
        const button = Array.from(document.querySelectorAll('.content button')).find(el=>el.textContent.trim()===${JSON.stringify(text)})
        if (!button || button.disabled) throw new Error('Missing button ' + ${JSON.stringify(text)})
        button.click()
      })()`)
    }
    await nav('Cambia voce')
    const profiles = await fetch(baseURL+'/api/voices').then(r=>r.json())
    await attachSource()
    await change('.content select:first-of-type',profiles[0].id)
    await click('.content input[type=checkbox]')
    await namedButton('Converti audio')
    const conversion = await done('voice_conversion')
    assert(Math.abs(conversion.results[0].duration-row.duration) < .02)
    await until(()=>evaluate('document.querySelector(".content").innerText.includes("Ascolta il risultato")'),'Converted audio visible')
    await screenshot('conversione')
    await nav('Doppiaggio')
    await until(()=>evaluate('document.querySelector(".content").innerText.includes("Solo diarizzazione")'),'Diarization panel')
    await attachSource()
    await namedButton('Solo diarizzazione')
    const diarization = await done('diarization')
    assert.equal(diarization.detail.speaker_count,1)
    await namedButton('Solo separazione')
    const separated = await done('separation')
    assert.deepEqual(Object.keys(separated.detail.stems).sort(),['music','sfx','speech'])
    await until(()=>evaluate('document.querySelector(".content").innerText.includes("Tracce separate")'),'Separated tracks visible')
    await screenshot('separazione')
    extra.push('GPU voice conversion and three-stem separation','CPU diarization')
  }
  await nav('Audiolibri')
  await nav('Doppiaggio')
  await nav('Editor audio')
  await nav('Progetti')
  await nav('Benchmark Lab')
  await nav('Monitor GPU')
  await nav('Modelli AI')
  await screenshot('modelli')
  await click('header button[title="Switch to English"]')
  await heading('AI models')
  await nav('Text to speech')
  if (pronunciation) {
    const clickText = async (container, label) => {
      await until(() => evaluate(`Array.from(document.querySelectorAll(${JSON.stringify(container+' button')})).some(button =>
        !button.disabled && button.textContent.trim()===${JSON.stringify(label)})`), label, 15000)
      await evaluate(`Array.from(document.querySelectorAll(${JSON.stringify(container+' button')})).find(button =>
        !button.disabled && button.textContent.trim()===${JSON.stringify(label)}).click()`)
    }
    await change('.config select:has(option[value="voxcpm2"])', 'voxcpm2')
    await clickText('.config','Italian dictionary')
    await clickText('dialog','Add rule')
    await change('dialog input:first-of-type','magnifico')
    await change('dialog input:nth-of-type(1):is(label:nth-of-type(2) input)','magnìfico')
    await change('dialog textarea','È un panorama magnifico.')
    await clickText('dialog','eSpeak NG · IPA')
    await until(()=>evaluate('document.querySelector("dialog").innerText.includes("ɲ")'),'Italian IPA')
    await clickText('dialog','Save dictionary')
    await until(()=>fetch(baseURL+'/api/pronunciation').then(response=>response.json())
      .then(data=>data.rules[0]?.replacement==='magnìfico'),'Dictionary persisted')
    await clickText('dialog','Generate A/B comparison')
    const comparison = await until(async () => {
      const jobs = await fetch(baseURL + '/api/jobs').then(response=>response.json())
      const job = jobs.find(row=>row.kind==='pronunciation_compare')
      if (job?.status==='error') throw new Error(job.error)
      return job?.status==='done' && job
    },'pronunciation comparison',90000)
    assert.equal(comparison.results[0].seed,comparison.results[1].seed)
    assert.equal(comparison.results[0].text,comparison.results[1].text)
    assert.equal(comparison.results[1].spoken_text,'È un panorama magnìfico.')
    await until(()=>evaluate('document.querySelectorAll("dialog audio").length===2'),'Two playable A/B results')
    for (const result of comparison.results) {
      const wav = await fetch(baseURL+result.url)
      assert(wav.ok && (await wav.arrayBuffer()).byteLength>1024)
    }
    await screenshot('pronuncia-ab')
    extra.push('Saved pronunciation dictionary, eSpeak analysis and real VoxCPM2 A/B')
  }
  assert.deepEqual(exceptions, [])
  console.log(JSON.stringify({folder, passed:['Edge and local assets','Kokoro synthesis','Waveform and playback','MP3 download','Clone form and library','Studio project and rendered mix','Production pages','English UI',...extra], duration:row.duration, export_bytes:output.length},null,2))
} finally {
  socket?.close()
  edge.kill()
  if (ready) await fetch(baseURL + '/api/models/unload', {
    method:'POST', headers:{ 'Content-Type':'application/json' }, body:JSON.stringify({model:'kokoro'})
  }).then(async r => {
    if (!r.ok) return
    const job = await r.json()
    await until(() => fetch(baseURL + '/api/jobs/' + job.id).then(x => x.json()).then(j => j.status === 'done'), 'unload', 3000)
  }).catch(() => undefined)
  if (server.exitCode === null) {
    try { execFileSync('taskkill.exe', ['/PID', String(server.pid), '/T', '/F'], {windowsHide:true,stdio:'ignore'}) }
    catch { server.kill() }
  }
}
