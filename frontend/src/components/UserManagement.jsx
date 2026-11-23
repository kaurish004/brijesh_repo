
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import './UserManagement.css'

const API_URL = 'http://127.0.0.1:8000'

function UserManagement({ onBack }) {
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [search, setSearch] = useState('')
  const [showForm, setShowForm] = useState(false)

  const [formData, setFormData] = useState({
    name: '',
    email: '',
    password: '',
    role: 'Receptionist',
  })

  const token = sessionStorage.getItem('access_token')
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

  const fetchUsers = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/auth/users`, {
        headers: authHeaders,
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Unable to load users.')
      }

      if (!isMountedRef.current) return
      setError('')
      setUsers(data)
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
        await fetchUsers()
      }
    }
    load()
    return () => {
      ignore = true
    }
  }, [fetchUsers])

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setSuccess('')
    setSaving(true)

    try {
      const response = await fetch(`${API_URL}/auth/users`, {
        method: 'POST',
        headers: {
          ...authHeaders,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(formData),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Unable to create user.')
      }

      if (!isMountedRef.current) return
      setSuccess('User account created successfully!')
      setFormData({
        name: '',
        email: '',
        password: '',
        role: 'Receptionist',
      })
      setShowForm(false)

      await fetchUsers()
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

  const filteredUsers = users.filter((user) => {
    const query = search.toLowerCase()

    return (
      user.name.toLowerCase().includes(query) ||
      user.email.toLowerCase().includes(query) ||
      user.role.toLowerCase().includes(query)
    )
  })

  return (
    <div className="user-page">
      <header className="user-header">
        <div>
          <button className="user-back" onClick={onBack}>
            ← Back to Dashboard
          </button>
          <h1>User Management</h1>
          <p>Manage authorized hospital staff accounts.</p>
        </div>

        <button
          className="user-add-button"
          onClick={() => {
            setError('')
            setSuccess('')
            setShowForm(!showForm)
          }}
        >
          + Add New User
        </button>
      </header>

      <section className="user-summary">
        <div>
          <span>Total Users</span>
          <h2>{users.length}</h2>
        </div>
        <div>
          <span>Doctors</span>
          <h2>{users.filter((u) => u.role === 'Doctor').length}</h2>
        </div>
        <div>
          <span>Receptionists</span>
          <h2>{users.filter((u) => u.role === 'Receptionist').length}</h2>
        </div>
      </section>

      {error && <div className="user-error">{error}</div>}
      {success && <div className="user-success">{success}</div>}

      {showForm && (
        <form className="user-form" onSubmit={handleSubmit}>
          <h2>Create Staff Account</h2>

          <label>Full Name</label>
          <input
            name="name"
            value={formData.name}
            onChange={handleChange}
            minLength={2}
            maxLength={150}
            required
          />

          <label>Email Address</label>
          <input
            type="email"
            name="email"
            value={formData.email}
            onChange={handleChange}
            required
          />

          <label>Password</label>
          <input
            type="password"
            name="password"
            value={formData.password}
            onChange={handleChange}
            minLength={8}
            maxLength={72}
            required
          />

          <label>Role</label>
          <select
            name="role"
            value={formData.role}
            onChange={handleChange}
          >
            <option value="Receptionist">Receptionist</option>
            <option value="Doctor">Doctor</option>
          </select>

          <p className="user-hint">
            Doctor accounts require an existing doctor profile
            with the same email address.
          </p>

          <div className="user-form-actions">
            <button type="submit" disabled={saving}>
              {saving ? 'Creating...' : 'Create Account'}
            </button>
            <button
              type="button"
              onClick={() => setShowForm(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      <section className="user-table-section">
        <div className="user-table-heading">
          <h2>Registered Staff</h2>
          <input
            placeholder="Search name, email or role..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {loading ? (
          <p className="user-message">Loading users...</p>
        ) : (
          <div className="user-table-wrapper">
            <table className="user-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {filteredUsers.length === 0 ? (
                  <tr>
                    <td colSpan="5" className="user-message">
                      No users found.
                    </td>
                  </tr>
                ) : (
                  filteredUsers.map((user) => (
                    <tr key={user.id}>
                      <td>#{user.id}</td>
                      <td>{user.name}</td>
                      <td>{user.email}</td>
                      <td>{user.role}</td>
                      <td>
                        <span className={
                          user.is_active ? 'user-active' : 'user-inactive'
                        }>
                          {user.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}

export default UserManagement
