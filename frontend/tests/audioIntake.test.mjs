import assert from 'node:assert/strict'
import test from 'node:test'

import {
  buildTranscriptionFormData,
  extractErrorMessage,
  getAudioExtension,
  getSpeechRecognitionConstructor,
  getSpeechRecognitionLanguage,
  getTranscriptionScriptWarning,
  isValidRecordedBlob,
  selectSupportedAudioMimeType,
} from '../src/utils/audioIntake.js'

test('selectSupportedAudioMimeType prefers opus webm when supported', () => {
  const fakeRecorder = {
    isTypeSupported: (mime) =>
      mime === 'audio/webm;codecs=opus' || mime === 'audio/webm',
  }
  assert.equal(selectSupportedAudioMimeType(fakeRecorder), 'audio/webm;codecs=opus')
})

test('selectSupportedAudioMimeType returns empty string when none supported', () => {
  const fakeRecorder = { isTypeSupported: () => false }
  assert.equal(selectSupportedAudioMimeType(fakeRecorder), '')
})

test('getAudioExtension maps common browser audio MIME types', () => {
  assert.equal(getAudioExtension('audio/webm;codecs=opus'), 'webm')
  assert.equal(getAudioExtension('audio/ogg;codecs=opus'), 'ogg')
  assert.equal(getAudioExtension('audio/mp4'), 'mp4')
  assert.equal(getAudioExtension('audio/wav'), 'wav')
  assert.equal(getAudioExtension('audio/mpeg'), 'mp3')
})

test('isValidRecordedBlob rejects empty or tiny blobs and accepts valid blobs', () => {
  assert.equal(isValidRecordedBlob(null), false)
  assert.equal(isValidRecordedBlob(new Blob([], { type: 'audio/webm' })), false)
  assert.equal(isValidRecordedBlob(new Blob(['tiny'], { type: 'audio/webm' })), false)

  const validBlob = new Blob([new Uint8Array(1024)], { type: 'audio/webm' })
  assert.equal(isValidRecordedBlob(validBlob), true)
})

test('buildTranscriptionFormData passes each selected language unchanged', () => {
  const blob = new Blob([new Uint8Array(512)], { type: 'audio/ogg;codecs=opus' })

  for (const language of ['en', 'hi', 'pa']) {
    const formData = buildTranscriptionFormData(blob, ` ${language.toUpperCase()} `)
    assert.equal(formData.get('language'), language)
    const audioEntry = formData.get('audio')
    assert.equal(audioEntry.name, 'recording.ogg')
    assert.equal(audioEntry.size, 512)
  }
})

test('extractErrorMessage handles string, array, and non-JSON responses', async () => {
  const strResp = new Response(JSON.stringify({ detail: 'No speech could be recognized.' }), {
    status: 422,
  })
  assert.equal(await extractErrorMessage(strResp, 'Fallback'), 'No speech could be recognized.')

  const arrResp = new Response(
    JSON.stringify({ detail: [{ msg: 'Field required' }] }),
    { status: 422 }
  )
  assert.equal(await extractErrorMessage(arrResp, 'Fallback'), 'Field required')

  const badResp = new Response('Internal Server Error', { status: 500 })
  assert.equal(await extractErrorMessage(badResp, 'Fallback'), 'Fallback')
})

test('getSpeechRecognitionLanguage maps en, hi, pa to Chrome locales', () => {
  assert.equal(getSpeechRecognitionLanguage('en'), 'en-IN')
  assert.equal(getSpeechRecognitionLanguage('hi'), 'hi-IN')
  assert.equal(getSpeechRecognitionLanguage('pa'), 'pa-IN')
  assert.equal(getSpeechRecognitionLanguage('unknown'), 'en-IN')
})

test('getTranscriptionScriptWarning detects non-Devanagari Hindi and non-Gurmukhi Punjabi', () => {
  assert.match(
    getTranscriptionScriptWarning('Mujhe bukhar hai', 'hi'),
    /Devanagari/
  )
  assert.match(
    getTranscriptionScriptWarning('مجھے بخار ہے', 'hi'),
    /Devanagari/
  )
  assert.match(
    getTranscriptionScriptWarning('Mainu bukhar hai', 'pa'),
    /Gurmukhi/
  )
  assert.match(
    getTranscriptionScriptWarning('مجھے بخار ہے', 'pa'),
    /Gurmukhi/
  )
})

test('getTranscriptionScriptWarning accepts expected scripts and leaves English unchanged', () => {
  assert.equal(getTranscriptionScriptWarning('मुझे बुखार है', 'hi'), '')
  assert.equal(getTranscriptionScriptWarning('ਮੈਨੂੰ ਬੁਖਾਰ ਹੈ', 'pa'), '')
  assert.equal(getTranscriptionScriptWarning('I have a fever', 'en'), '')
})

test('getSpeechRecognitionConstructor detects standard and webkit constructors', () => {
  const FakeCtor = function FakeSpeech() {}
  assert.equal(getSpeechRecognitionConstructor({ webkitSpeechRecognition: FakeCtor }), FakeCtor)
  assert.equal(getSpeechRecognitionConstructor({ SpeechRecognition: FakeCtor }), FakeCtor)
  assert.equal(getSpeechRecognitionConstructor({}), null)
})
