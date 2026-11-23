
import { useState } from 'react'
import './App.css'

import AdminDashboard from './components/AdminDashboard'
import PatientManagement from './components/PatientManagement'
import UserManagement from './components/UserManagement'
import DoctorManagement from './components/DoctorManagement'
import MultilingualIntake from './components/MultilingualIntake'
import DoctorDashboard from './components/DoctorDashboard'
import ClinicalSummary from './components/ClinicalSummary'

const API_URL = 'http://127.0.0.1:8000'

function App() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [currentPage, setCurrentPage] = useState('dashboard')
  const [selectedRecord, setSelectedRecord] = useState(null)
  const [selectedPatient, setSelectedPatient] = useState(null)

  const [user, setUser] = useState(() => {
    const savedUser = sessionStorage.getItem('user')
    return savedUser ? JSON.parse(savedUser) : null
  })

  const handleLogin = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)

    try {
      const loginResponse = await fetch(`${API_URL}/auth/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ email, password }),
      })

      const loginData = await loginResponse.json()

      if (!loginResponse.ok) {
        throw new Error(loginData.detail || 'Invalid email or password')
      }

      const profileResponse = await fetch(`${API_URL}/auth/me`, {
        headers: {
          Authorization: `Bearer ${loginData.access_token}`,
        },
      })

      const profileData = await profileResponse.json()

      if (!profileResponse.ok) {
        throw new Error(profileData.detail || 'Could not load user profile')
      }

      sessionStorage.setItem('access_token', loginData.access_token)
      sessionStorage.setItem('user', JSON.stringify(profileData))

      setUser(profileData)
      setCurrentPage('dashboard')
      setSelectedRecord(null)
      setSelectedPatient(null)
    } catch (err) {
      setError(err.message || 'Something went wrong')
    } finally {
      setLoading(false)
    }
  }

  const handleLogout = () => {
    sessionStorage.removeItem('access_token')
    sessionStorage.removeItem('user')

    setUser(null)
    setPassword('')
    setError('')
    setCurrentPage('dashboard')
    setSelectedRecord(null)
    setSelectedPatient(null)
  }

  const openClinicalSummary = (record, patient) => {
    setSelectedRecord(record)
    setSelectedPatient(patient)
    setCurrentPage('clinical-summary')
  }

  if (user) {
    if (user.role === 'Admin') {
      if (currentPage === 'patients') {
        return (
          <PatientManagement
            onBack={() => setCurrentPage('dashboard')}
          />
        )
      }

      if (currentPage === 'users') {
        return (
          <UserManagement
            onBack={() => setCurrentPage('dashboard')}
          />
        )
      }

      if (currentPage === 'doctors') {
        return (
          <DoctorManagement
            onBack={() => setCurrentPage('dashboard')}
          />
        )
      }
      if (currentPage === 'intake') {
        return (
          <MultilingualIntake
            user={user}
            onBack={() => setCurrentPage('dashboard')}
            onLogout={handleLogout}
          />
        )
      }

      return (
        <AdminDashboard
          user={user}
          onLogout={handleLogout}
          onNavigate={setCurrentPage}
        />
      )
    }

    if (user.role === 'Receptionist') {
      return (
        <MultilingualIntake
          user={user}
          onLogout={handleLogout}
        />
      )
    }

    if (user.role === 'Doctor') {
      if (currentPage === 'clinical-summary' && selectedRecord) {
        return (
          <ClinicalSummary
            record={selectedRecord}
            patient={selectedPatient}
            user={user}
            onBack={() => setCurrentPage('dashboard')}
          />
        )
      }

      if (currentPage === 'intake') {
        return (
          <MultilingualIntake
            user={user}
            onBack={() => setCurrentPage('dashboard')}
            onLogout={handleLogout}
          />
        )
      }

      return (
        <DoctorDashboard
          user={user}
          onLogout={handleLogout}
          onOpenRecord={openClinicalSummary}
        />
      )
    }

    return (
      <div className="login-page">
        <div className="login-card">
          <h2>Welcome, {user.name}</h2>
          <p>Your {user.role} dashboard is coming soon.</p>

          <button className="login-button" onClick={handleLogout}>
            Sign Out
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="login-page">
      <div className="login-container">
        <div className="login-left">
          <div className="brand">
            <div className="brand-icon">+</div>
            <div>
              <h2>Smart OPD</h2>
              <p>Hospital Management System</p>
            </div>
          </div>

          <div className="welcome-section">
            <span className="welcome-tag">SMART HEALTHCARE</span>

            <h1>
              Better Healthcare.
              <br />
              <span>Smarter Management.</span>
            </h1>

            <p>
              Manage patients, appointments, clinical records
              and hospital operations from one intelligent platform.
            </p>
          </div>

          <div className="feature-list">
            <div className="feature">
              <span>✓</span> Smart Patient Management
            </div>

            <div className="feature">
              <span>✓</span> Efficient OPD Scheduling
            </div>

            <div className="feature">
              <span>✓</span> AI-Assisted Clinical Support
            </div>
          </div>

          <div className="left-footer">
            © 2026 Smart OPD. All rights reserved.
          </div>
        </div>

        <div className="login-right">
          <div className="login-card">
            <div className="mobile-brand">
              <div className="brand-icon">+</div>
              <h2>Smart OPD</h2>
            </div>

            <div className="login-heading">
              <span>WELCOME BACK</span>
              <h1>Sign in to your account</h1>
              <p>Enter your credentials to access your dashboard.</p>
            </div>

            <form onSubmit={handleLogin}>
              <div className="form-group">
                <label htmlFor="email">Email Address</label>

                <input
                  type="email"
                  id="email"
                  placeholder="Enter your email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="password">Password</label>

                <input
                  type="password"
                  id="password"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>

              {error && <p className="error-message">{error}</p>}

              <button
                type="submit"
                className="login-button"
                disabled={loading}
              >
                {loading ? 'Signing in...' : 'Sign In →'}
              </button>
            </form>

            <div className="login-footer">
              <p>Secure access for authorized hospital staff.</p>
              <span>Admin · Receptionist · Doctor</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

export default App
