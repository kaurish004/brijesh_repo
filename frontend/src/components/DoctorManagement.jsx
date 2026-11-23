import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import './DoctorManagement.css'

const API_URL = 'http://127.0.0.1:8000'

const emptyForm = {
  full_name: '',
  specialization: '',
  qualification: '',
  experience: '',
  phone: '',
  email: '',
}

function DoctorManagement({ onBack }) {
  const [doctors, setDoctors] = useState([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [editingDoctor, setEditingDoctor] = useState(null)
  const [form, setForm] = useState(emptyForm)
  const isMountedRef = useRef(true)

  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
    }
  }, [])

  const token = sessionStorage.getItem('access_token')

  const authHeaders = useMemo(
    () => ({
      Authorization: `Bearer ${token}`,
    }),
    [token]
  )

  const fetchDoctors = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/doctors/`, {
        headers: authHeaders,
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Could not load doctors.')
      }

      if (!isMountedRef.current) return
      setError('')
      setDoctors(data)
    } catch (err) {
      if (isMountedRef.current) {
        setError(err.message || 'Something went wrong.')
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
        await fetchDoctors()
      }
    }
    load()
    return () => {
      ignore = true
    }
  }, [fetchDoctors])

  const filteredDoctors = useMemo(() => {
    const query = search.toLowerCase().trim()

    return doctors.filter((doctor) =>
      [
        doctor.full_name,
        doctor.specialization,
        doctor.email,
        doctor.phone,
      ].some((value) =>
        String(value || '').toLowerCase().includes(query)
      )
    )
  }, [doctors, search])

  const openAddForm = () => {
    setEditingDoctor(null)
    setForm(emptyForm)
    setError('')
    setSuccess('')
    setShowForm(true)
  }

  const openEditForm = (doctor) => {
    setEditingDoctor(doctor)
    setForm({
      full_name: doctor.full_name || '',
      specialization: doctor.specialization || '',
      qualification: doctor.qualification || '',
      experience: String(doctor.experience ?? ''),
      phone: doctor.phone || '',
      email: doctor.email || '',
    })
    setError('')
    setSuccess('')
    setShowForm(true)
  }

  const closeForm = () => {
    setShowForm(false)
    setEditingDoctor(null)
    setForm(emptyForm)
  }

  const handleChange = (e) => {
    const { name, value } = e.target
    setForm((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError('')
    setSuccess('')

    const payload = {
      ...form,
      experience: Number(form.experience),
    }

    try {
      const url = editingDoctor
        ? `${API_URL}/doctors/${editingDoctor.id}`
        : `${API_URL}/doctors/`

      const response = await fetch(url, {
        method: editingDoctor ? 'PUT' : 'POST',
        headers: {
          ...authHeaders,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Could not save doctor.')
      }

      if (!isMountedRef.current) return
      closeForm()
      setSuccess(
        editingDoctor
          ? 'Doctor updated successfully.'
          : 'Doctor added successfully.'
      )

      await fetchDoctors()
    } catch (err) {
      if (isMountedRef.current) {
        setError(err.message || 'Something went wrong.')
      }
    } finally {
      if (isMountedRef.current) {
        setSaving(false)
      }
    }
  }

  const handleDelete = async (doctor) => {
    const confirmed = window.confirm(
      `Are you sure you want to delete Dr. ${doctor.full_name}?`
    )

    if (!confirmed) return

    setError('')
    setSuccess('')

    try {
      const response = await fetch(
        `${API_URL}/doctors/${doctor.id}`,
        {
          method: 'DELETE',
          headers: authHeaders,
        }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Could not delete doctor.')
      }

      if (!isMountedRef.current) return
      setSuccess('Doctor deleted successfully.')
      await fetchDoctors()
    } catch (err) {
      if (isMountedRef.current) {
        setError(err.message || 'Could not delete doctor.')
      }
    }
  }

  return (
    <div className="doctor-page">
      <header className="doctor-header">
        <div>
          <button className="doctor-back" onClick={onBack}>
            ← Back to Dashboard
          </button>
          <h1>Doctor Management</h1>
          <p>Manage your hospital's doctor directory.</p>
        </div>

        <button className="doctor-add-button" onClick={openAddForm}>
          + Add Doctor
        </button>
      </header>

      <div className="doctor-stats">
        <div className="doctor-stat-card">
          <span>Total Doctors</span>
          <strong>{doctors.length}</strong>
        </div>

        <div className="doctor-stat-card">
          <span>Search Results</span>
          <strong>{filteredDoctors.length}</strong>
        </div>
      </div>

      {error && (
        <div className="doctor-alert doctor-alert-error">
          {error}
        </div>
      )}

      {success && (
        <div className="doctor-alert doctor-alert-success">
          {success}
        </div>
      )}

      <section className="doctor-list-section">
        <div className="doctor-list-heading">
          <div>
            <h2>Doctor Directory</h2>
            <p>View and manage registered doctors.</p>
          </div>

          <input
            className="doctor-search"
            type="search"
            placeholder="Search name, email or specialization..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {loading ? (
          <div className="doctor-empty">Loading doctors...</div>
        ) : filteredDoctors.length === 0 ? (
          <div className="doctor-empty">
            {search
              ? 'No doctors match your search.'
              : 'No doctors registered yet. Add your first doctor.'}
          </div>
        ) : (
          <div className="doctor-table-wrapper">
            <table className="doctor-table">
              <thead>
                <tr>
                  <th>Doctor</th>
                  <th>Specialization</th>
                  <th>Qualification</th>
                  <th>Experience</th>
                  <th>Phone</th>
                  <th>Email</th>
                  <th>Actions</th>
                </tr>
              </thead>

              <tbody>
                {filteredDoctors.map((doctor) => (
                  <tr key={doctor.id}>
                    <td>
                      <strong>{doctor.full_name}</strong>
                      <small>ID: {doctor.id}</small>
                    </td>
                    <td>{doctor.specialization}</td>
                    <td>{doctor.qualification}</td>
                    <td>{doctor.experience} years</td>
                    <td>{doctor.phone}</td>
                    <td>{doctor.email}</td>
                    <td>
                      <div className="doctor-actions">
                        <button
                          className="doctor-edit-button"
                          onClick={() => openEditForm(doctor)}
                        >
                          Edit
                        </button>

                        <button
                          className="doctor-delete-button"
                          onClick={() => handleDelete(doctor)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {showForm && (
        <div className="doctor-modal-overlay">
          <div className="doctor-modal">
            <div className="doctor-modal-heading">
              <div>
                <h2>
                  {editingDoctor ? 'Edit Doctor' : 'Add New Doctor'}
                </h2>
                <p>Enter the doctor's professional information.</p>
              </div>

              <button
                className="doctor-close-button"
                onClick={closeForm}
                disabled={saving}
              >
                ×
              </button>
            </div>

            <form onSubmit={handleSubmit}>
              <div className="doctor-form-grid">
                <label>
                  Full Name
                  <input
                    name="full_name"
                    value={form.full_name}
                    onChange={handleChange}
                    minLength={2}
                    maxLength={150}
                    required
                  />
                </label>

                <label>
                  Specialization
                  <input
                    name="specialization"
                    value={form.specialization}
                    onChange={handleChange}
                    required
                  />
                </label>

                <label>
                  Qualification
                  <input
                    name="qualification"
                    value={form.qualification}
                    onChange={handleChange}
                    required
                  />
                </label>

                <label>
                  Experience (years)
                  <input
                    name="experience"
                    type="number"
                    min="0"
                    max="70"
                    value={form.experience}
                    onChange={handleChange}
                    required
                  />
                </label>

                <label>
                  Phone Number
                  <input
                    name="phone"
                    type="tel"
                    value={form.phone}
                    onChange={handleChange}
                    required
                  />
                </label>

                <label>
                  Email Address
                  <input
                    name="email"
                    type="email"
                    value={form.email}
                    onChange={handleChange}
                    required
                  />
                </label>
              </div>

              <div className="doctor-form-actions">
                <button
                  type="button"
                  className="doctor-cancel-button"
                  onClick={closeForm}
                  disabled={saving}
                >
                  Cancel
                </button>

                <button
                  type="submit"
                  className="doctor-save-button"
                  disabled={saving}
                >
                  {saving
                    ? 'Saving...'
                    : editingDoctor
                      ? 'Update Doctor'
                      : 'Save Doctor'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}

export default DoctorManagement
