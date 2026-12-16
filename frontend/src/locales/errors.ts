const english: Record<string, string> = {
  "Solo richieste locali": "Only local requests are allowed",
  "Elemento non trovato": "Item not found",
  "Disattivare la modalità offline per scaricare": "Turn off offline mode to download",
  "Download bloccato dalla modalità offline": "Offline mode blocked the download",
  "Confermare i diritti di utilizzo della voce": "Confirm that you have permission to use this voice",
  "Confermare l’autorizzazione per sorgente e riferimento": "Confirm that you have permission to use the source and reference",
  "Selezionare un profilo o caricare un riferimento": "Select a profile or upload a reference",
  "Profilo senza consenso": "Voice profile has no consent record",
  "Consenso mancante": "Consent is required",
  "Il dizionario è disponibile per VoxCPM2 con lingua Italiano": "The dictionary is available for Italian in VoxCPM2",
  "Scegliere Italiano e VoxCPM2": "Select Italian and VoxCPM2",
  "Scegliere VoxCPM2 per la progettazione di una voce": "Select VoxCPM2 for voice design",
  "Descrivere una nuova voce senza selezionare un profilo": "Describe a new voice without selecting an existing profile",
  "Il dizionario non cambia il testo di prova": "The dictionary does not change the test sentence",
  "Installare i modelli di lingua in Modelli AI": "Install the language models in AI Models",
  "Installare i modelli di diarizzazione in Modelli AI": "Install the diarization models in AI Models",
  "Installare BandIt v2 in Modelli AI": "Install BandIt v2 in AI Models",
  "Installare OpenVoice V2 in Modelli AI": "Install OpenVoice V2 in AI Models",
  "Installare Whisper Base in Modelli AI": "Install Whisper Base in AI Models",
  "Installare o verificare VoxCPM2 in Modelli AI.": "Install or verify VoxCPM2 in AI Models.",
  "Installare o verificare Kokoro in Modelli AI.": "Install or verify Kokoro in AI Models.",
  "Ambiente Kokoro mancante. Eseguire Install.cmd.": "Kokoro runtime is missing. Run Install.cmd -Kokoro.",
  "Archivio voce non valido": "Invalid voice archive",
  "Audio vuoto o non valido": "Audio is empty or invalid",
  "Traccia assente": "Track not found",
  "Video non disponibile": "Video is unavailable",
  "Anteprima non attiva": "Preview is inactive",
  "Anteprima già aperta": "A preview is already open",
  "Prima completare l’analisi per il doppiaggio": "Complete the dubbing analysis first",
  "Prima separare musica ed effetti dal file sorgente": "Separate music and effects from the source first",
  "Il termine deve seguire l’inizio": "End time must follow the start time",
  "Il modello viene caricato durante il lavoro": "This model loads when a job runs",
  "eSpeak NG locale non disponibile": "Local eSpeak NG is unavailable",
}

export function localizeError(message: string, language?: string): string {
  let selected = language
  if (!selected) {
    try { selected = JSON.parse(localStorage.getItem('lv:lang') || '"en"') }
    catch { selected = 'en' }
  }
  return selected === 'it' ? message : english[message] ?? message
}
