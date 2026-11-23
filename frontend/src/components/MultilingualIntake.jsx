import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import './MultilingualIntake.css'

const API_URL = 'http://127.0.0.1:8000'

const SYMPTOMS = [
  { code: 'HEADACHE', label: 'Headache', icon: '🤕' },
  { code: 'FEVER', label: 'Fever', icon: '🌡️' },
  { code: 'COUGH', label: 'Cough', icon: '😷' },
  { code: 'COLD', label: 'Cold', icon: '🤧' },
  { code: 'CHEST_PAIN', label: 'Chest pain', icon: '💔' },
  { code: 'STOMACH_PAIN', label: 'Stomach pain', icon: '🤢' },
  { code: 'NAUSEA', label: 'Nausea', icon: '🤮' },
  { code: 'FATIGUE', label: 'Fatigue', icon: '😴' },
  { code: 'DIZZINESS', label: 'Dizziness', icon: '💫' },
  { code: 'BREATHING_DIFFICULTY', label: 'Breathing difficulty', icon: '🫁' },
  { code: 'BACK_PAIN', label: 'Back pain', icon: '🦴' },
  { code: 'JOINT_PAIN', label: 'Joint pain', icon: '🦵' },
]

const EMPTY_SYMPTOM = {
  duration_value: '',
  duration_unit: 'days',
  notes: '',
}

function MultilingualIntake({ user, onBack, onLogout }) {
  const [appointments, setAppointments] = useState([])
  const [patients, setPatients] = useState([])
  const [selectedAppointment, setSelectedAppointment] = useState('')
  const [existingIntake, setExistingIntake] = useState(null)

  const [language, setLanguage] = useState('en')
  const [transcript, setTranscript] = useState('')
  const [additionalNotes, setAdditionalNotes] = useState('')
  const [selectedSymptoms, setSelectedSymptoms] = useState([])
  const [symptomDetails, setSymptomDetails] = useState({})

  const [confirmed, setConfirmed] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [recording, setRecording] = useState(false)
  const [transcribing, setTranscribing] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const mediaRecorderRef = useRef(null)
  const streamRef = useRef(null)
  const audioChunksRef = useRef([])
  const isMountedRef = useRef(true)

  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
    }
  }, [])

  const token = sessionStorage.getItem('access_token')
  const isDoctor = user?.role === 'Doctor'

  const headers = useMemo(
  () => ({
    Authorization: `Bearer ${token}`,
  }),
  [token]
)

  const selectedAppointmentData = appointments.find(
    (appointment) => String(appointment.id) === selectedAppointment
  )

  const selectedPatient = patients.find(
    (patient) =>
      patient.id === selectedAppointmentData?.patient_id
  )

  const loadData = useCallback(async () => {
  try {
    const [appointmentResponse, patientResponse] =
      await Promise.all([
        fetch(`${API_URL}/appointments/`, { headers }),
        fetch(`${API_URL}/patients/`, { headers }),
      ])

    if (!appointmentResponse.ok || !patientResponse.ok) {
      throw new Error('Unable to load appointment information.')
    }

    const [appointmentData, patientData] = await Promise.all([
      appointmentResponse.json(),
      patientResponse.json(),
    ])

    if (!isMountedRef.current) return
    setError('')
    setAppointments(appointmentData)
    setPatients(patientData)
  } catch (err) {
    if (isMountedRef.current) {
      setError(err.message)
    }
  } finally {
    if (isMountedRef.current) {
      setLoading(false)
    }
  }
}, [headers])

  useEffect(() => {
    let ignore = false
    async function load() {
      if (!ignore) {
        await loadData()
      }
    }
    load()
    return () => {
      ignore = true
    }
  }, [loadData])

  const loadExistingIntake = async (appointmentId) => {
    setExistingIntake(null)
    setError('')
    setMessage('')

    if (!appointmentId) return

    try {
      const response = await fetch(
        `${API_URL}/intake/appointments/${appointmentId}`,
        { headers }
      )

      if (response.status === 404) {
        if (isMountedRef.current) {
          setExistingIntake(null)
        }
        return
      }

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Could not retrieve intake.')
      }

      if (!isMountedRef.current) return
      setExistingIntake(data)
    } catch (err) {
      if (isMountedRef.current) {
        setError(err.message)
      }
    }
  }

  const handleAppointmentChange = (event) => {
    const appointmentId = event.target.value
    setSelectedAppointment(appointmentId)
    setTranscript('')
    setSelectedSymptoms([])
    setSymptomDetails({})
    setAdditionalNotes('')
    setConfirmed(false)
    setMessage('')
    loadExistingIntake(appointmentId)
  }

  const toggleSymptom = (symptom) => {
    setSelectedSymptoms((previous) => {
      if (previous.includes(symptom.code)) {
        return previous.filter((code) => code !== symptom.code)
      }

      return [...previous, symptom.code]
    })

    setSymptomDetails((previous) => ({
      ...previous,
      [symptom.code]: previous[symptom.code] || {
        ...EMPTY_SYMPTOM,
      },
    }))
  }

  const updateSymptomDetail = (code, field, value) => {
    setSymptomDetails((previous) => ({
      ...previous,
      [code]: {
        ...EMPTY_SYMPTOM,
        ...previous[code],
        [field]: value,
      },
    }))
  }

  const stopRecording = () => {
    if (
      mediaRecorderRef.current &&
      mediaRecorderRef.current.state !== 'inactive'
    ) {
      mediaRecorderRef.current.stop()
    }
  }

  const startRecording = async () => {
    setError('')
    setMessage('')

    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setError('Audio recording is not supported by this browser.')
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: true,
      })

      streamRef.current = stream
      audioChunksRef.current = []

      const recorder = new MediaRecorder(stream)
      mediaRecorderRef.current = recorder

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data)
        }
      }

      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop())
        streamRef.current = null

        const audioBlob = new Blob(audioChunksRef.current, {
          type: recorder.mimeType || 'audio/webm',
        })

        await transcribeAudio(audioBlob)
      }

      recorder.start()
      setRecording(true)
    } catch {
      setError(
        'Microphone access failed. Check browser permissions or enter symptoms manually.'
      )
    }
  }

  const handleStopRecording = () => {
    setRecording(false)
    stopRecording()
  }

  const transcribeAudio = async (audioBlob) => {
    setTranscribing(true)
    setError('')

    try {
      const extension = audioBlob.type.includes('mp4')
        ? 'mp4'
        : audioBlob.type.includes('ogg')
          ? 'ogg'
          : audioBlob.type.includes('wav')
            ? 'wav'
            : 'webm'

      const formData = new FormData()
      formData.append('audio', audioBlob, `recording.${extension}`)
      formData.append('language', language)

      const response = await fetch(`${API_URL}/intake/transcribe`, {
        method: 'POST',
        headers,
        body: formData,
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Transcription failed.')
      }

      if (!isMountedRef.current) return
      setTranscript((previous) =>
        previous ? `${previous} ${data.transcript}` : data.transcript
      )

      setConfirmed(false)
      setMessage('Transcription completed. Please review and edit it.')
    } catch (err) {
      if (isMountedRef.current) {
        setError(err.message)
      }
    } finally {
      if (isMountedRef.current) {
        setTranscribing(false)
      }
    }
  }

  const handleSave = async (event) => {
    event.preventDefault()
    setError('')
    setMessage('')

    if (!selectedAppointmentData) {
      setError('Select an appointment first.')
      return
    }

    if (!transcript.trim()) {
      setError('Enter or transcribe the patient complaint.')
      return
    }

    if (selectedSymptoms.length === 0) {
      setError('Select at least one symptom.')
      return
    }

    if (!confirmed) {
      setError('Please confirm that the patient reviewed the complaint.')
      return
    }

    const symptoms = selectedSymptoms.map((code) => {
      const symptom = SYMPTOMS.find((item) => item.code === code)
      const details = symptomDetails[code] || EMPTY_SYMPTOM

      return {
        symptom_code: symptom.code,
        symptom_label: symptom.label,
        duration_value: details.duration_value
          ? Number(details.duration_value)
          : null,
        duration_unit: details.duration_value
          ? details.duration_unit
          : null,
        notes: details.notes || null,
      }
    })

    const payload = {
      patient_id: selectedAppointmentData.patient_id,
      language,
      transcript: transcript.trim(),
      transcript_confirmed: true,
      additional_notes: additionalNotes.trim() || null,
      symptoms,
    }

    setSaving(true)

    try {
      const response = await fetch(
        `${API_URL}/intake/appointments/${selectedAppointment}`,
        {
          method: 'POST',
          headers: {
            ...headers,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify(payload),
        }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Could not save patient intake.')
      }

      if (!isMountedRef.current) return
      setExistingIntake(data)
      setMessage('Patient intake saved successfully.')
      setConfirmed(false)
    } catch (err) {
      if (isMountedRef.current) {
        setError(err.message)
      }
    } finally {
      if (isMountedRef.current) {
        setSaving(false)
      }
    }
  }

  useEffect(() => {
    return () => {
      if (
        mediaRecorderRef.current &&
        mediaRecorderRef.current.state !== 'inactive'
      ) {
        mediaRecorderRef.current.stop()
      }

      streamRef.current?.getTracks().forEach((track) => track.stop())
    }
  }, [])

  const availableAppointments = appointments.filter(
    (appointment) =>
      isDoctor || appointment.status === 'Scheduled'
  )

  if (loading) {
    return <div className="intake-page">Loading intake workspace...</div>
  }

  return (
    <div className="intake-page">
      <header className="intake-header">
        <div>
          <h1>Multilingual Patient Intake</h1>
          <p>
            Voice-assisted symptom collection and structured patient
            complaints
          </p>
        </div>

        <div className="intake-header-actions">
          {onBack && (
            <button type="button" onClick={onBack}>
              Back
            </button>
          )}

          {onLogout && (
            <button type="button" onClick={onLogout}>
              Sign Out
            </button>
          )}
        </div>
      </header>

      <main className="intake-content">
        {error && <div className="intake-error">{error}</div>}
        {message && <div className="intake-success">{message}</div>}

        <section className="intake-card">
          <h2>1. Select Appointment</h2>

          <label htmlFor="appointment-select">
            Appointment
          </label>

          <select
            id="appointment-select"
            value={selectedAppointment}
            onChange={handleAppointmentChange}
          >
            <option value="">Choose an appointment</option>

            {availableAppointments.map((appointment) => (
              <option key={appointment.id} value={appointment.id}>
                Appointment #{appointment.id} — Patient #
                {appointment.patient_id} — {appointment.status}
              </option>
            ))}
          </select>

          {selectedAppointmentData && (
            <div className="appointment-info">
              <p>
                <strong>Patient:</strong>{' '}
                {selectedPatient?.full_name ||
                  `Patient #${selectedAppointmentData.patient_id}`}
              </p>
              <p>
                <strong>Patient ID:</strong>{' '}
                {selectedAppointmentData.patient_id}
              </p>
              <p>
                <strong>Appointment ID:</strong>{' '}
                {selectedAppointmentData.id}
              </p>
              <p>
                <strong>Reason:</strong>{' '}
                {selectedAppointmentData.reason || 'Not specified'}
              </p>
            </div>
          )}
        </section>

        {selectedAppointment && existingIntake && (
          <section className="intake-card">
            <h2>Existing Patient Intake</h2>

            <p>
              <strong>Language:</strong> {existingIntake.language}
            </p>

            <p>
              <strong>Patient complaint:</strong>
            </p>

            <p className="existing-transcript">
              {existingIntake.transcript}
            </p>

            <h3>Recorded Symptoms</h3>

            <ul>
              {existingIntake.symptoms.map((symptom) => (
                <li key={symptom.id}>
                  {symptom.symptom_label}
                  {symptom.duration_value
                    ? ` — ${symptom.duration_value} ${symptom.duration_unit}`
                    : ''}
                  {symptom.notes ? ` (${symptom.notes})` : ''}
                </li>
              ))}
            </ul>
          </section>
        )}

        {selectedAppointment && !existingIntake && !isDoctor && (
          <form onSubmit={handleSave}>
            <section className="intake-card">
              <h2>2. Language and Voice Input</h2>

              <label htmlFor="intake-language">
                Patient's preferred language
              </label>

              <select
                id="intake-language"
                value={language}
                onChange={(event) => setLanguage(event.target.value)}
              >
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="pa">Punjabi</option>
              </select>

              <div className="recording-actions">
                {!recording ? (
                  <button
                    type="button"
                    onClick={startRecording}
                    disabled={transcribing}
                  >
                    Start Voice Recording
                  </button>
                ) : (
                  <button
                    type="button"
                    className="stop-recording"
                    onClick={handleStopRecording}
                  >
                    Stop Recording
                  </button>
                )}

                {recording && <span>Recording...</span>}
                {transcribing && <span>Transcribing audio...</span>}
              </div>

              <label htmlFor="patient-transcript">
                Patient's complaint (editable)
              </label>

              <textarea
                id="patient-transcript"
                rows="5"
                maxLength="10000"
                value={transcript}
                onChange={(event) => {
                  setTranscript(event.target.value)
                  setConfirmed(false)
                }}
                placeholder="Enter the patient's symptoms or use voice recording..."
                required
              />

              <p className="field-hint">
                The recognized text must be reviewed and corrected
                before saving.
              </p>
            </section>

            <section className="intake-card">
              <h2>3. Select Symptoms</h2>

              <p className="field-hint">
                Select all symptoms reported by the patient.
              </p>

              <div className="symptom-grid">
                {SYMPTOMS.map((symptom) => (
                  <button
                    type="button"
                    key={symptom.code}
                    className={
                      selectedSymptoms.includes(symptom.code)
                        ? 'symptom-option selected'
                        : 'symptom-option'
                    }
                    onClick={() => toggleSymptom(symptom)}
                    aria-pressed={selectedSymptoms.includes(symptom.code)}
                  >
                    <span>{symptom.icon}</span>
                    {symptom.label}
                  </button>
                ))}
              </div>

              {selectedSymptoms.map((code) => {
                const symptom = SYMPTOMS.find(
                  (item) => item.code === code
                )

                const details =
                  symptomDetails[code] || EMPTY_SYMPTOM

                return (
                  <div className="symptom-detail" key={code}>
                    <h3>{symptom.label}</h3>

                    <div className="symptom-detail-fields">
                      <div>
                        <label>Duration</label>
                        <input
                          type="number"
                          min="1"
                          value={details.duration_value}
                          onChange={(event) =>
                            updateSymptomDetail(
                              code,
                              'duration_value',
                              event.target.value
                            )
                          }
                          placeholder="e.g. 2"
                        />
                      </div>

                      <div>
                        <label>Unit</label>
                        <select
                          value={details.duration_unit}
                          onChange={(event) =>
                            updateSymptomDetail(
                              code,
                              'duration_unit',
                              event.target.value
                            )
                          }
                        >
                          <option value="hours">Hours</option>
                          <option value="days">Days</option>
                          <option value="weeks">Weeks</option>
                          <option value="months">Months</option>
                        </select>
                      </div>
                    </div>

                    <label>Additional details</label>
                    <input
                      type="text"
                      maxLength="2000"
                      value={details.notes}
                      onChange={(event) =>
                        updateSymptomDetail(
                          code,
                          'notes',
                          event.target.value
                        )
                      }
                      placeholder="Severity, location, or other details"
                    />
                  </div>
                )
              })}
            </section>

            <section className="intake-card">
              <h2>4. Additional Notes</h2>

              <textarea
                rows="3"
                maxLength="3000"
                value={additionalNotes}
                onChange={(event) =>
                  setAdditionalNotes(event.target.value)
                }
                placeholder="Other information reported by the patient..."
              />

              <label className="confirmation-label">
                <input
                  type="checkbox"
                  checked={confirmed}
                  onChange={(event) =>
                    setConfirmed(event.target.checked)
                  }
                />
                The patient has reviewed and confirmed the recorded
                complaint.
              </label>

              <button
                type="submit"
                className="save-intake-button"
                disabled={saving || recording || transcribing}
              >
                {saving ? 'Saving...' : 'Save Patient Intake'}
              </button>
            </section>
          </form>
        )}

        {!selectedAppointment && (
          <section className="intake-card">
            <p>
              Select an appointment to continue with patient intake.
            </p>
          </section>
        )}

        {selectedAppointment && isDoctor && !existingIntake && (
          <section className="intake-card">
            <p>No intake record exists for this appointment yet.</p>
          </section>
        )}
      </main>
    </div>
  )
}

export default MultilingualIntake