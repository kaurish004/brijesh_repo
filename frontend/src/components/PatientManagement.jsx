
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import './PatientManagement.css'

const API_URL = 'http://127.0.0.1:8000'

function PatientManagement({ onBack }) {
  const [patients, setPatients] = useState([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [editingPatient, setEditingPatient] = useState(null)

  const [formData, setFormData] = useState({
    full_name: '',
    age: '',
    gender: '',
    phone: '',
  })

  const token = sessionStorage.getItem('access_token')
  const user = JSON.parse(sessionStorage.getItem('user') || '{}')
  const isMountedRef = useRef(true)

  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
    }
  }, [])

  const authHeaders = useMemo(
    () => ({
      Authorization: `Bearer ${token}`,
    }),
    [token]
  )

  const fetchPatients = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/patients/`, {
        headers: authHeaders,
      })

      if (!response.ok) {
        throw new Error('Unable to fetch patients.')
      }

      const data = await response.json()

      if (!isMountedRef.current) return
      setError('')
      setPatients(data)
    } catch (err) {
      if (isMountedRef.current) {
        setError(err.message)
      }
    } finally {
      if (isMountedRef.current) {
        setLoading(false)
      }
    }
  }, [authHeaders])

  useEffect(() => {
    let ignore = false
    async function load() {
      if (!ignore) {
        await fetchPatients()
      }
    }
    load()
    return () => {
      ignore = true
    }
  }, [fetchPatients])

  const handleInputChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    })
  }

  const openAddForm = () => {
    setEditingPatient(null)
    setFormData({
      full_name: '',
      age: '',
      gender: '',
      phone: '',
    })
    setShowForm(true)
  }

  const openEditForm = (patient) => {
    setEditingPatient(patient)
    setFormData({
      full_name: patient.full_name,
      age: String(patient.age),
      gender: patient.gender,
      phone: patient.phone,
    })
    setShowForm(true)
  }

  const handleSubmit = async (e) => {
    e.preventDefault()

    const payload = {
      ...formData,
      age: Number(formData.age),
    }

    try {
      const url = editingPatient
        ? `${API_URL}/patients/${editingPatient.id}`
        : `${API_URL}/patients/`

      const response = await fetch(url, {
        method: editingPatient ? 'PUT' : 'POST',
        headers: {
          ...authHeaders,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      })

      if (!response.ok) {
        const data = await response.json()
        throw new Error(data.detail || 'Unable to save patient.')
      }

      if (!isMountedRef.current) return
      setShowForm(false)
      await fetchPatients()
    } catch (err) {
      if (isMountedRef.current) {
        setError(err.message)
      }
    }
  }

  const handleDelete = async (patientId) => {
    if (!window.confirm('Are you sure you want to delete this patient?')) {
      return
    }

    try {
      const response = await fetch(
        `${API_URL}/patients/${patientId}`,
        {
          method: 'DELETE',
          headers: authHeaders,
        }
      )

      if (!response.ok) {
        const data = await response.json()
        throw new Error(data.detail || 'Unable to delete patient.')
      }

      if (!isMountedRef.current) return
      await fetchPatients()
    } catch (err) {
      if (isMountedRef.current) {
        setError(err.message)
      }
    }
  }

  const filteredPatients = patients.filter((patient) => {
    const query = search.toLowerCase()

    return (
      patient.full_name.toLowerCase().includes(query) ||
      patient.phone.includes(query) ||
      String(patient.id).includes(query)
    )
  })

  return (
    <div className="patient-page">
      <div className="patient-header">
        <div>
          <button className="back-button" onClick={onBack}>
            ← Back to Dashboard
          </button>
          <h1>Patient Management</h1>
          <p>Register, search and manage hospital patients.</p>
        </div>

        <button className="add-patient-btn" onClick={openAddForm}>
          + Add New Patient
        </button>
      </div>

      <div className="patient-summary">
        <div className="patient-summary-card">
          <span>Total Patients</span>
          <h2>{patients.length}</h2>
        </div>
        <div className="patient-summary-card">
          <span>Search Results</span>
          <h2>{filteredPatients.length}</h2>
        </div>
      </div>

      <div className="patient-table-card">
        <div className="patient-table-header">
          <h2>All Patients</h2>
          <input
            type="text"
            placeholder="Search by name, phone or ID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {error && <p className="patient-error">{error}</p>}

        {loading ? (
          <p className="patient-message">Loading patients...</p>
        ) : (
          <div className="patient-table-wrapper">
            <table className="patient-table">
              <thead>
                <tr>
                  <th>Patient ID</th>
                  <th>Full Name</th>
                  <th>Age</th>
                  <th>Gender</th>
                  <th>Phone</th>
                  <th>Actions</th>
                </tr>
              </thead>

              <tbody>
                {filteredPatients.map((patient) => (
                  <tr key={patient.id}>
                    <td>#{patient.id}</td>
                    <td>{patient.full_name}</td>
                    <td>{patient.age}</td>
                    <td>{patient.gender}</td>
                    <td>{patient.phone}</td>
                    <td>
                      <div className="patient-actions">
                        <button
                          className="edit-patient-btn"
                          onClick={() => openEditForm(patient)}
                        >
                          Edit
                        </button>

                        {user.role === 'Admin' && (
                          <button
                            className="delete-patient-btn"
                            onClick={() => handleDelete(patient.id)}
                          >
                            Delete
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}

                {filteredPatients.length === 0 && (
                  <tr>
                    <td colSpan="6" className="patient-empty">
                      No patients found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showForm && (
        <div className="patient-modal-overlay">
          <div className="patient-modal">
            <div className="patient-modal-header">
              <h2>
                {editingPatient ? 'Edit Patient' : 'Register New Patient'}
              </h2>
              <button onClick={() => setShowForm(false)}>×</button>
            </div>

            <form onSubmit={handleSubmit}>
              <label>Full Name</label>
              <input
                name="full_name"
                value={formData.full_name}
                onChange={handleInputChange}
                required
              />

              <label>Age</label>
              <input
                type="number"
                name="age"
                min="0"
                max="120"
                value={formData.age}
                onChange={handleInputChange}
                required
              />

              <label>Gender</label>
              <select
                name="gender"
                value={formData.gender}
                onChange={handleInputChange}
                required
              >
                <option value="">Select Gender</option>
                <option value="Male">Male</option>
                <option value="Female">Female</option>
                <option value="Other">Other</option>
              </select>

              <label>Phone Number</label>
              <input
                type="tel"
                name="phone"
                value={formData.phone}
                onChange={handleInputChange}
                required
              />

              <div className="patient-form-actions">
                <button
                  type="button"
                  className="cancel-patient-btn"
                  onClick={() => setShowForm(false)}
                >
                  Cancel
                </button>

                <button type="submit" className="save-patient-btn">
                  {editingPatient ? 'Update Patient' : 'Register Patient'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}

export default PatientManagement
