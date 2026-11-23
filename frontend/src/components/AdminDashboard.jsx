
import { useCallback, useEffect, useRef, useState } from 'react'
import './AdminDashboard.css'

const API_URL = 'http://127.0.0.1:8000'

function AdminDashboard({ user, onLogout, onNavigate }) {
  const [stats, setStats] = useState({
    patients: 0,
    doctors: 0,
    appointments: 0,
  })

  const [appointments, setAppointments] = useState([])
  const [dataLoading, setDataLoading] = useState(true)
  const [dataError, setDataError] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const isMountedRef = useRef(true)

  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
    }
  }, [])

  // Fetch dashboard data
  const fetchDashboardData = useCallback(async () => {
    try {
      const token = sessionStorage.getItem('access_token')

      if (!token) {
        throw new Error(
          'Authentication token not found. Please log in again.'
        )
      }

      const headers = {
        Authorization: `Bearer ${token}`,
      }

      const [
        patientsResponse,
        doctorsResponse,
        appointmentsResponse,
      ] = await Promise.all([
        fetch(`${API_URL}/patients/`, { headers }),
        fetch(`${API_URL}/doctors/`, { headers }),
        fetch(`${API_URL}/appointments/`, { headers }),
      ])

      if (
        !patientsResponse.ok ||
        !doctorsResponse.ok ||
        !appointmentsResponse.ok
      ) {
        throw new Error('Could not load dashboard data.')
      }

      const [patients, doctors, appointmentData] = await Promise.all([
        patientsResponse.json(),
        doctorsResponse.json(),
        appointmentsResponse.json(),
      ])

      if (!isMountedRef.current) return

      setDataError('')

      setStats({
        patients: patients.length,
        doctors: doctors.length,
        appointments: appointmentData.length,
      })

      const enrichedAppointments = appointmentData.map((appointment) => {
        const patient = patients.find(
          (item) => item.id === appointment.patient_id
        )

        const doctor = doctors.find(
          (item) => item.id === appointment.doctor_id
        )

        return {
          ...appointment,
          patientName: patient?.full_name || 'Unknown Patient',
          doctorName: doctor?.full_name || 'Unknown Doctor',
        }
      })

      enrichedAppointments.sort(
        (a, b) =>
          new Date(b.appointment_date) -
          new Date(a.appointment_date)
      )

      setAppointments(enrichedAppointments.slice(0, 5))
    } catch (error) {
      if (isMountedRef.current) {
        setDataError(error.message)
      }
    } finally {
      if (isMountedRef.current) {
        setDataLoading(false)
        setRefreshing(false)
      }
    }
  }, [])

  // Initial dashboard loading
  useEffect(() => {
    let ignore = false
    async function load() {
      if (!ignore) {
        await fetchDashboardData()
      }
    }
    load()
    return () => {
      ignore = true
    }
  }, [fetchDashboardData])

  // Refresh dashboard manually
  const handleRefresh = () => {
    setRefreshing(true)
    fetchDashboardData()
  }

  // Format appointment date
  const formatDate = (date) => {
    if (!date) return '—'

    return new Date(date).toLocaleString('en-IN', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  }

  return (
    <div className="dashboard-layout">
      {/* Sidebar */}
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="sidebar-logo">+</div>
          <div>
            <h2>Smart OPD</h2>
            <p>Hospital Management</p>
          </div>
        </div>

        <p className="menu-heading">MAIN MENU</p>

        <nav className="sidebar-menu">
          <button
            className="menu-item active"
            onClick={() => onNavigate('dashboard')}
          >
            ▦ Dashboard
          </button>

          <button
            className="menu-item"
            onClick={() => onNavigate('patients')}
          >
            ♙ Patients
          </button>

          <button
            className="menu-item"
            onClick={() => onNavigate('doctors')}
          >
            ⚕ Doctors
          </button>

          <button
            className="menu-item"
            onClick={() => onNavigate('intake')}
          >
            🎙 Multilingual Intake
          </button>

          <button
            className="menu-item"
            onClick={() => alert('Appointment management coming next')}
          >
            ▣ Appointments
          </button>

          <button
            className="menu-item"
            onClick={() => alert('OPD Queue coming next')}
          >
            ☷ OPD Queue
          </button>

          <p className="menu-heading">CLINICAL</p>

          <button
            className="menu-item"
            onClick={() => alert('Clinical Records coming next')}
          >
            ▤ Clinical Records
          </button>

          <button
            className="menu-item"
            onClick={() => alert('Medical History coming next')}
          >
            ♡ Medical History
          </button>

          <p className="menu-heading">ADMINISTRATION</p>

          <button
            className="menu-item"
            onClick={() => onNavigate('users')}
          >
            ♧ User Management
          </button>

          <button
            className="menu-item"
            onClick={() => alert('Settings coming next')}
          >
            ⚙ Settings
          </button>
        </nav>

        <button className="logout-button" onClick={onLogout}>
          ↪ Sign Out
        </button>
      </aside>

      {/* Main Content */}
      <main className="dashboard-main">
        {/* Header */}
        <header className="dashboard-header">
          <div>
            <h1>Dashboard Overview</h1>
            <p>Welcome back! Here's your hospital overview.</p>
          </div>

          <div className="admin-profile">
            <div className="profile-avatar">
              {user?.name?.charAt(0)?.toUpperCase() || 'A'}
            </div>

            <div>
              <strong>{user?.name || 'Administrator'}</strong>
              <p>Administrator</p>
            </div>
          </div>
        </header>

        {/* Welcome Banner */}
        <section className="dashboard-welcome">
          <div>
            <span>SMART OPD MANAGEMENT</span>
            <h2>Welcome to Smart OPD</h2>
            <p>Manage your hospital operations from one place.</p>
          </div>

          <div className="welcome-symbol">✚</div>
        </section>

        {/* Statistics */}
        <section className="stats-grid">
          <div className="stat-card">
            <div className="stat-icon patients-icon">♙</div>
            <p>Total Patients</p>
            <h2>{dataLoading ? '...' : stats.patients}</h2>
            <span>Registered patients</span>
          </div>

          <div className="stat-card">
            <div className="stat-icon doctors-icon">⚕</div>
            <p>Total Doctors</p>
            <h2>{dataLoading ? '...' : stats.doctors}</h2>
            <span>Registered doctors</span>
          </div>

          <div className="stat-card">
            <div className="stat-icon appointments-icon">▣</div>
            <p>Total Appointments</p>
            <h2>{dataLoading ? '...' : stats.appointments}</h2>
            <span>All appointments</span>
          </div>

          <div className="stat-card">
            <div className="stat-icon queue-icon">☷</div>
            <p>Patients in Queue</p>
            <h2>—</h2>
            <span>Queue integration pending</span>
          </div>
        </section>

        {dataError && (
          <p className="error-message">{dataError}</p>
        )}

        {/* Quick Actions */}
        <section className="dashboard-section">
          <div className="section-heading">
            <div>
              <h2>Quick Actions</h2>
              <p>Frequently used hospital operations</p>
            </div>

            <button
              type="button"
              className={`refresh-button ${refreshing ? 'is-refreshing' : ''}`}
              onClick={handleRefresh}
              disabled={refreshing}
            >
              <span className="refresh-icon">↻</span>
              {refreshing ? 'Refreshing...' : 'Refresh Dashboard'}
            </button>
          </div>

          <div className="quick-actions">
            <button onClick={() => onNavigate('patients')}>
              <span>♙</span>
              Register Patient
            </button>

            <button onClick={() => onNavigate('doctors')}>
              <span>⚕</span>
              Manage Doctors
            </button>

            <button onClick={() => onNavigate('intake')}>
              <span>🎙</span>
              Multilingual Intake
            </button>

            <button onClick={() => onNavigate('users')}>
              <span>♧</span>
              Manage Users
            </button>
          </div>
        </section>

        {/* Recent Appointments */}
        <section className="dashboard-section">
          <div className="section-heading">
            <div>
              <h2>Recent Appointments</h2>
              <p>Latest five hospital appointment records</p>
            </div>
          </div>

          <div className="appointments-table-wrapper">
            <table className="appointments-table">
              <thead>
                <tr>
                  <th>Appointment ID</th>
                  <th>Patient</th>
                  <th>Doctor</th>
                  <th>Date &amp; Time</th>
                  <th>Status</th>
                </tr>
              </thead>

              <tbody>
                {dataLoading ? (
                  <tr>
                    <td colSpan="5" className="table-message">
                      Loading appointments...
                    </td>
                  </tr>
                ) : appointments.length === 0 ? (
                  <tr>
                    <td colSpan="5" className="table-message">
                      No appointments found.
                    </td>
                  </tr>
                ) : (
                  appointments.map((appointment) => (
                    <tr key={appointment.id}>
                      <td>#{appointment.id}</td>
                      <td>{appointment.patientName}</td>
                      <td>{appointment.doctorName}</td>
                      <td>{formatDate(appointment.appointment_date)}</td>
                      <td>
                        <span
                          className={`appointment-status ${
                            appointment.status?.toLowerCase()
                          }`}
                        >
                          {appointment.status || 'Unknown'}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <footer className="dashboard-footer">
          Smart OPD Platform © 2026
        </footer>
      </main>
    </div>
  )
}

export default AdminDashboard
