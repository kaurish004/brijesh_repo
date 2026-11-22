
import { useCallback, useEffect, useMemo, useState } from 'react'
import './ClinicalSummary.css'

const API_URL = 'http://127.0.0.1:8000'
const SUMMARY_URL = `${API_URL}/api/v1/clinical-summaries`

const sections = [
  { key: 'subjective', label: 'Subjective' },
  { key: 'objective', label: 'Objective' },
  { key: 'assessment', label: 'Assessment' },
  { key: 'plan', label: 'Plan' },
]

async function readResponse(response) {
  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(data.detail || 'Request failed.')
  }

  return data
}

function ClinicalSummary({ record, patient, user, onBack }) {
  const [summary, setSummary] = useState(null)
  const [annotations, setAnnotations] = useState([])

  const [form, setForm] = useState({
    subjective: '',
    objective: '',
    assessment: '',
    plan: '',
  })

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [editing, setEditing] = useState(false)

  const [annotationSection, setAnnotationSection] = useState('subjective')
  const [annotationComment, setAnnotationComment] = useState('')
  const [showAnnotationForm, setShowAnnotationForm] = useState(false)

  const token = sessionStorage.getItem('access_token')

  const authHeaders = useMemo(
    () => ({
      Authorization: `Bearer ${token}`,
    }),
    [token]
  )

  const loadAnnotations = useCallback(async (summaryId) => {
    const response = await fetch(
      `${SUMMARY_URL}/${summaryId}/annotations`,
      { headers: authHeaders }
    )

    const data = await readResponse(response)

    setAnnotations(Array.isArray(data) ? data : [])
  }, [authHeaders])

  useEffect(() => {
    let cancelled = false

    const fetchSummary = async () => {
      try {
        const response = await fetch(
          `${SUMMARY_URL}/patient/${record.patient_id}`,
          { headers: authHeaders }
        )

        const data = await readResponse(response)
        const summaries = Array.isArray(data) ? data : []

        const existingSummary = summaries.find(
          (item) => item.clinical_record_id === record.id
        )

        if (cancelled) return

        setSummary(existingSummary || null)

        if (existingSummary) {
          setForm({
            subjective: existingSummary.subjective || '',
            objective: existingSummary.objective || '',
            assessment: existingSummary.assessment || '',
            plan: existingSummary.plan || '',
          })

          const annotationResponse = await fetch(
            `${SUMMARY_URL}/${existingSummary.id}/annotations`,
            { headers: authHeaders }
          )

          const annotationData = await readResponse(annotationResponse)

          if (!cancelled) {
            setAnnotations(
              Array.isArray(annotationData) ? annotationData : []
            )
          }
        } else {
          setForm({
            subjective: '',
            objective: '',
            assessment: '',
            plan: '',
          })

          setAnnotations([])
        }

        if (!cancelled) {
          setError('')
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || 'Could not load clinical summary.')
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void fetchSummary()

    return () => {
      cancelled = true
    }
  }, [record.id, record.patient_id, authHeaders])

  const handleGenerate = async () => {
    setGenerating(true)
    setError('')
    setSuccess('')

    try {
      const response = await fetch(`${SUMMARY_URL}/generate`, {
        method: 'POST',
        headers: {
          ...authHeaders,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          clinical_record_id: record.id,
        }),
      })

      const data = await readResponse(response)

      setSummary(data)

      setForm({
        subjective: data.subjective || '',
        objective: data.objective || '',
        assessment: data.assessment || '',
        plan: data.plan || '',
      })

      await loadAnnotations(data.id)

      setSuccess('Clinical summary generated successfully.')
    } catch (err) {
      setError(err.message || 'Could not generate summary.')
    } finally {
      setGenerating(false)
    }
  }

  const handleFieldChange = (e) => {
    const { name, value } = e.target

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  const handleSave = async () => {
    if (!summary) return

    setSaving(true)
    setError('')
    setSuccess('')

    try {
      const response = await fetch(
        `${SUMMARY_URL}/${summary.id}`,
        {
          method: 'PUT',
          headers: {
            ...authHeaders,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify(form),
        }
      )

      const data = await readResponse(response)

      setSummary(data)

      setForm({
        subjective: data.subjective || '',
        objective: data.objective || '',
        assessment: data.assessment || '',
        plan: data.plan || '',
      })

      setEditing(false)
      setSuccess('Clinical summary saved successfully.')
    } catch (err) {
      setError(err.message || 'Could not save clinical summary.')
    } finally {
      setSaving(false)
    }
  }

  const handleAddAnnotation = async (e) => {
    e.preventDefault()

    if (!summary || !annotationComment.trim()) return

    setSaving(true)
    setError('')
    setSuccess('')

    try {
      const response = await fetch(
        `${SUMMARY_URL}/${summary.id}/annotations`,
        {
          method: 'POST',
          headers: {
            ...authHeaders,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            section: annotationSection,
            comment: annotationComment.trim(),
          }),
        }
      )

      await readResponse(response)

      setAnnotationComment('')
      setShowAnnotationForm(false)

      await loadAnnotations(summary.id)

      setSuccess('Annotation added successfully.')
    } catch (err) {
      setError(err.message || 'Could not add annotation.')
    } finally {
      setSaving(false)
    }
  }

  const handleApprove = async () => {
    if (!summary) return

    const confirmed = window.confirm(
      'Are you sure you want to approve this clinical summary? An approved summary cannot be edited.'
    )

    if (!confirmed) return

    setSaving(true)
    setError('')
    setSuccess('')

    try {
      const response = await fetch(
        `${SUMMARY_URL}/${summary.id}/approve`,
        {
          method: 'POST',
          headers: authHeaders,
        }
      )

      const data = await readResponse(response)

      setSummary(data)
      setEditing(false)

      setSuccess('Clinical summary approved successfully.')
    } catch (err) {
      setError(err.message || 'Could not approve clinical summary.')
    } finally {
      setSaving(false)
    }
  }

  const isApproved = summary?.status === 'Approved'

  const groupedAnnotations = (section) =>
    annotations.filter((item) => item.section === section)

  if (loading) {
    return (
      <div className="summary-loading">
        Loading clinical summary...
      </div>
    )
  }

  return (
    <div className="summary-page">
      <header className="summary-header">
        <div>
          <button className="summary-back-button" onClick={onBack}>
            ← Back to Dashboard
          </button>
          <h1>Clinical Summary</h1>
        </div>

        <div className="summary-header-user">
          {user.name}
        </div>
      </header>

      <main className="summary-content">
        <section className="summary-patient-card">
          <div>
            <span className="summary-label">PATIENT</span>
            <h2>
              {patient?.full_name || `Patient #${record.patient_id}`}
            </h2>
            <p>
              Patient ID: {record.patient_id}
              {patient?.age != null && ` | Age: ${patient.age}`}
              {patient?.gender && ` | Gender: ${patient.gender}`}
            </p>
          </div>

          <div className="summary-record-info">
            <span className="summary-label">CLINICAL RECORD</span>
            <strong>#{record.id}</strong>
            <span>
              {record.created_at
                ? new Date(record.created_at).toLocaleDateString()
                : 'Date unavailable'}
            </span>
          </div>
        </section>

        <section className="summary-source-card">
          <h3>Original Clinical Record</h3>

          <div className="summary-source-grid">
            <div>
              <span>Symptoms</span>
              <p>{record.symptoms || 'Not provided'}</p>
            </div>

            <div>
              <span>Diagnosis</span>
              <p>{record.diagnosis || 'Not recorded'}</p>
            </div>

            <div>
              <span>Clinical Notes</span>
              <p>{record.clinical_notes || 'Not provided'}</p>
            </div>

            <div>
              <span>Treatment Plan</span>
              <p>{record.treatment_plan || 'Not provided'}</p>
            </div>
          </div>
        </section>

        {error && (
          <div className="summary-alert summary-alert-error">
            {error}
          </div>
        )}

        {success && (
          <div className="summary-alert summary-alert-success">
            {success}
          </div>
        )}

        {!summary ? (
          <section className="summary-generate-card">
            <div className="summary-generate-icon">✦</div>
            <h2>No Clinical Summary Yet</h2>
            <p>
              Generate a structured SOAP draft using the available
              clinical record, diagnosis and treatment information.
            </p>

            <button
              className="summary-primary-button"
              onClick={handleGenerate}
              disabled={generating}
            >
              {generating
                ? 'Generating Summary...'
                : 'Generate Clinical Summary'}
            </button>

            <p className="summary-disclaimer">
              This version uses source-based SOAP assembly.
              It does not use an external AI model.
            </p>
          </section>
        ) : (
          <>
            <section className="summary-document">
              <div className="summary-document-heading">
                <div>
                  <span className="summary-label">SOAP DOCUMENT</span>
                  <h2>Clinical Summary #{summary.id}</h2>
                  <p>
                    Generated: {summary.created_at
                      ? new Date(summary.created_at).toLocaleString()
                      : 'Date unavailable'}
                  </p>
                </div>

                <span
                  className={`summary-status ${
                    isApproved ? 'approved' : 'draft'
                  }`}
                >
                  {summary.status}
                </span>
              </div>

              <div className="summary-model-info">
                Generation method: {summary.generated_by_model || 'Not specified'}
              </div>

              <div className="summary-soap-sections">
                {sections.map((section) => (
                  <div className="summary-soap-section" key={section.key}>
                    <div className="summary-soap-heading">
                      <h3>{section.label}</h3>

                      {!isApproved && (
                        <button
                          className="summary-annotation-link"
                          onClick={() => {
                            setAnnotationSection(section.key)
                            setShowAnnotationForm(true)
                          }}
                        >
                          + Add Annotation
                        </button>
                      )}
                    </div>

                    {editing && !isApproved ? (
                      <textarea
                        name={section.key}
                        value={form[section.key]}
                        onChange={handleFieldChange}
                        rows={5}
                        maxLength={5000}
                        placeholder={`Enter ${section.label.toLowerCase()}...`}
                      />
                    ) : (
                      <div className="summary-soap-text">
                        {summary[section.key] || 'No information available.'}
                      </div>
                    )}

                    {groupedAnnotations(section.key).length > 0 && (
                      <div className="summary-annotations">
                        <h4>Annotations</h4>

                        {groupedAnnotations(section.key).map((item) => (
                          <div
                            className="summary-annotation-item"
                            key={item.id}
                          >
                            <p>{item.comment}</p>
                            <span>
                              {item.created_at
                                ? new Date(item.created_at).toLocaleString()
                                : 'Date unavailable'}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              {summary.approved_at && (
                <div className="summary-approval-info">
                  Approved on {new Date(summary.approved_at).toLocaleString()}
                </div>
              )}

              {!isApproved && (
                <div className="summary-actions">
                  {editing ? (
                    <>
                      <button
                        className="summary-secondary-button"
                        onClick={() => {
                          setEditing(false)
                          setForm({
                            subjective: summary.subjective || '',
                            objective: summary.objective || '',
                            assessment: summary.assessment || '',
                            plan: summary.plan || '',
                          })
                        }}
                        disabled={saving}
                      >
                        Cancel
                      </button>

                      <button
                        className="summary-primary-button"
                        onClick={handleSave}
                        disabled={saving}
                      >
                        {saving ? 'Saving...' : 'Save Changes'}
                      </button>
                    </>
                  ) : (
                    <>
                      <button
                        className="summary-secondary-button"
                        onClick={() => setEditing(true)}
                      >
                        Edit Draft
                      </button>

                      <button
                        className="summary-primary-button"
                        onClick={handleApprove}
                        disabled={saving}
                      >
                        {saving ? 'Processing...' : 'Approve Summary'}
                      </button>
                    </>
                  )}
                </div>
              )}
            </section>

            {showAnnotationForm && !isApproved && (
              <section className="summary-annotation-form-card">
                <h3>Add Clinical Annotation</h3>

                <form onSubmit={handleAddAnnotation}>
                  <label htmlFor="annotation-section">
                    SOAP Section
                  </label>

                  <select
                    id="annotation-section"
                    value={annotationSection}
                    onChange={(e) =>
                      setAnnotationSection(e.target.value)
                    }
                  >
                    {sections.map((section) => (
                      <option key={section.key} value={section.key}>
                        {section.label}
                      </option>
                    ))}
                  </select>

                  <label htmlFor="annotation-comment">
                    Comment
                  </label>

                  <textarea
                    id="annotation-comment"
                    value={annotationComment}
                    onChange={(e) =>
                      setAnnotationComment(e.target.value)
                    }
                    rows={4}
                    maxLength={3000}
                    placeholder="Write your clinical annotation..."
                    required
                  />

                  <div className="summary-actions">
                    <button
                      type="button"
                      className="summary-secondary-button"
                      onClick={() => setShowAnnotationForm(false)}
                    >
                      Cancel
                    </button>

                    <button
                      type="submit"
                      className="summary-primary-button"
                      disabled={saving || !annotationComment.trim()}
                    >
                      {saving ? 'Adding...' : 'Add Annotation'}
                    </button>
                  </div>
                </form>
              </section>
            )}
          </>
        )}
      </main>
    </div>
  )
}

export default ClinicalSummary
