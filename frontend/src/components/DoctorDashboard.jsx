
import { useEffect, useMemo, useState } from 'react'
import './DoctorDashboard.css'

const API_URL = 'http://127.0.0.1:8000'

async function readResponse(response) {
  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(data.detail || 'Something went wrong.')
  }

  return data
}

function DoctorDashboard({ user, onLogout, onOpenRecord }) {
  const [records, setRecords] = useState([])
  const [patients, setPatients] = useState([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const token = sessionStorage.getItem('access_token')

  const authHeaders = useMemo(
    () => ({
      Authorization: `Bearer ${token}`,
    }),
    [token]
  )

  useEffect(() => {
    let cancelled = false

    const fetchDashboardData = async () => {
      setLoading(true)
      setError('')

      try {
        const [recordsResponse, patientsResponse] = await Promise.all([
          fetch(`${API_URL}/clinical-records/`, {
            headers: authHeaders,
          }),
          fetch(`${API_URL}/patients/`, {
            headers: authHeaders,
          }),
        ])

        const [recordsData, patientsData] = await Promise.all([
          readResponse(recordsResponse),
          readResponse(patientsResponse),
        ])

        if (!cancelled) {
          setRecords(Array.isArray(recordsData) ? recordsData : [])
          setPatients(Array.isArray(patientsData) ? patientsData : [])
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || 'Could not load dashboard.')
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    fetchDashboardData()

    return () => {
      cancelled = true
    }
  }, [authHeaders])

  const patientMap = useMemo(() => {
    return Object.fromEntries(
      patients.map((patient) => [patient.id, patient])
    )
  }, [patients])

  const filteredRecords = useMemo(() => {
    const query = search.trim().toLowerCase()

    if (!query) return records

    return records.filter((record) => {
      const patient = patientMap[record.patient_id]

      return [
        patient?.full_name,
        record.symptoms,
        record.diagnosis,
        record.clinical_notes,
        record.treatment_plan,
      ].some((value) =>
        String(value || '').toLowerCase().includes(query)
      )
    })
  }, [records, patientMap, search])

  return (
    <div className="doctor-dashboard">
      <header className="doctor-dashboard-header">
        <div className="doctor-dashboard-brand">
          <div className="doctor-brand-icon">+</div>
          <div>
            <h2>Smart OPD</h2>
            <p>Doctor Workspace</p>
          </div>
        </div>

        <div className="doctor-header-user">
          <div className="doctor-user-info">
            <strong>{user.name}</strong>
            <span>Doctor</span>
          </div>

          <button className="doctor-logout" onClick={onLogout}>
            Sign Out
          </button>
        </div>
      </header>

      <main className="doctor-dashboard-content">
        <section className="doctor-welcome">
          <div>
            <span className="doctor-eyebrow">CLINICAL WORKSPACE</span>
            <h1>Welcome, Dr. {user.name}</h1>
            <p>
              Review your clinical records and prepare structured
              clinical summaries for your patients.
            </p>
          </div>
        </section>

        <section className="doctor-stats">
          <div className="doctor-stat-card">
            <span>Total Clinical Records</span>
            <strong>{records.length}</strong>
          </div>

          <div className="doctor-stat-card">
            <span>Accessible Patients</span>
            <strong>{patients.length}</strong>
          </div>

          <div className="doctor-stat-card">
            <span>Records to Review</span>
            <strong>{records.length}</strong>
          </div>
        </section>

        <section className="doctor-records-section">
          <div className="doctor-section-heading">
            <div>
              <h2>Clinical Records</h2>
              <p>
                Select a record to generate or review its clinical summary.
              </p>
            </div>
          </div>

          <div className="doctor-search">
            <input
              type="search"
              placeholder="Search by patient, symptoms or diagnosis..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          {error && (
            <div className="doctor-error">
              {error}
            </div>
          )}

          {loading ? (
            <div className="doctor-empty">Loading clinical records...</div>
          ) : filteredRecords.length === 0 ? (
            <div className="doctor-empty">
              <h3>No clinical records found</h3>
              <p>
                {records.length === 0
                  ? 'Clinical records assigned to you will appear here.'
                  : 'Try changing your search.'}
              </p>
            </div>
          ) : (
            <div className="doctor-record-list">
              {filteredRecords.map((record) => {
                const patient = patientMap[record.patient_id]

                return (
                  <article
                    className="doctor-record-card"
                    key={record.id}
                  >
                    <div className="doctor-record-main">
                      <div className="doctor-patient-avatar">
                        {(patient?.full_name || 'P')
                          .charAt(0)
                          .toUpperCase()}
                      </div>

                      <div className="doctor-record-details">
                        <h3>
                          {patient?.full_name ||
                            `Patient #${record.patient_id}`}
                        </h3>

                        <span className="doctor-record-id">
                          Record #{record.id}
                        </span>

                        <p>
                          <strong>Symptoms:</strong>{' '}
                          {record.symptoms || 'Not provided'}
                        </p>

                        <p>
                          <strong>Diagnosis:</strong>{' '}
                          {record.diagnosis || 'Not recorded'}
                        </p>

                        <span className="doctor-record-date">
                          {record.created_at
                            ? new Date(record.created_at).toLocaleString()
                            : 'Date unavailable'}
                        </span>
                      </div>
                    </div>

                    <button
                      className="doctor-review-button"
                      onClick={() =>
                        onOpenRecord(record, patient || null)
                      }
                    >
                      Review Summary
                    </button>
                  </article>
                )
              })}
            </div>
          )}
        </section>
      </main>
    </div>
  )
}

export default DoctorDashboard
