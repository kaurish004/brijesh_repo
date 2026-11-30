const PREFERRED_AUDIO_MIME_TYPES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/ogg;codecs=opus',
  'audio/ogg',
  'audio/mp4',
]

export const MIN_VALID_AUDIO_BYTES = 256

/**
 * Pick the best supported MediaRecorder MIME type for speech capture.
 */
export function selectSupportedAudioMimeType(mediaRecorderClass) {
  if (!mediaRecorderClass || typeof mediaRecorderClass.isTypeSupported !== 'function') {
    return ''
  }

  for (const mimeType of PREFERRED_AUDIO_MIME_TYPES) {
    if (mediaRecorderClass.isTypeSupported(mimeType)) {
      return mimeType
    }
  }

  return ''
}

/**
 * Map a recorded audio MIME type to a backend-supported file extension.
 */
export function getAudioExtension(mimeType) {
  const normalized = String(mimeType || '').toLowerCase()

  if (normalized.includes('mp4')) return 'mp4'
  if (normalized.includes('ogg')) return 'ogg'
  if (normalized.includes('wav')) return 'wav'
  if (normalized.includes('mpeg') || normalized.includes('mp3')) return 'mp3'
  return 'webm'
}

/**
 * Validate that a recorded audio Blob has enough data to contain speech.
 */
export function isValidRecordedBlob(audioBlob) {
  return Boolean(audioBlob && typeof audioBlob.size === 'number' && audioBlob.size >= MIN_VALID_AUDIO_BYTES)
}

/**
 * Build multipart FormData matching POST /intake/transcribe parameters.
 */
export function buildTranscriptionFormData(audioBlob, language) {
  const extension = getAudioExtension(audioBlob?.type)
  const formData = new FormData()
  formData.append('audio', audioBlob, `recording.${extension}`)
  formData.append('language', String(language || 'en').trim().toLowerCase())
  return formData
}

/**
 * Extract a readable error message from a failed Fetch response.
 */
export async function extractErrorMessage(response, fallback) {
  try {
    const data = await response.json()
    if (typeof data?.detail === 'string' && data.detail.trim()) {
      return data.detail
    }
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      return data.detail.map((item) => item.msg || String(item)).join('; ')
    }
  } catch {
    // Response body was not valid JSON; use fallback message.
  }
  return fallback
}

const SPEECH_RECOGNITION_LOCALES = {
  en: 'en-IN',
  hi: 'hi-IN',
  pa: 'pa-IN',
}

/**
 * Map intake language code to a Chrome Web Speech API locale.
 */
export function getSpeechRecognitionLanguage(language) {
  const normalized = String(language || 'en').trim().toLowerCase()
  return SPEECH_RECOGNITION_LOCALES[normalized] || 'en-IN'
}

const TRANSCRIPTION_SCRIPT_RANGES = {
  hi: { name: 'Devanagari', start: 0x0900, end: 0x097f },
  pa: { name: 'Gurmukhi', start: 0x0a00, end: 0x0a7f },
}

/**
 * Warn when Hindi or Punjabi text is mostly outside its expected writing system.
 */
export function getTranscriptionScriptWarning(transcript, language) {
  const script = TRANSCRIPTION_SCRIPT_RANGES[
    String(language || 'en').trim().toLowerCase()
  ]
  if (!script) return ''

  const letters = Array.from(String(transcript || '')).filter((character) =>
    /\p{L}/u.test(character)
  )
  const expectedScriptLetters = letters.filter((character) => {
    const codePoint = character.codePointAt(0)
    return codePoint >= script.start && codePoint <= script.end
  }).length

  if (letters.length > 0 && expectedScriptLetters / letters.length >= 0.6) {
    return ''
  }

  return `The transcript may not be in ${script.name} script. Review and correct it before saving.`
}

/**
 * Return the browser's SpeechRecognition constructor if available (Chrome/Edge).
 */
export function getSpeechRecognitionConstructor(win = typeof window !== 'undefined' ? window : null) {
  if (!win) return null
  return win.SpeechRecognition || win.webkitSpeechRecognition || null
}
