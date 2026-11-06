import { BrowserRouter, Navigate, Route, Routes, useNavigate } from 'react-router-dom'

import { ProtectedRoute } from '@/components/ProtectedRoute'
import { supabase } from '@/lib/supabase'
import { LoginPage } from '@/pages/LoginPage'
import { SignupPage } from '@/pages/SignupPage'

function WorkspacePage() {
  const navigate = useNavigate()

  async function handleSignOut() {
    const { error } = await supabase.auth.signOut()
    if (!error) {
      navigate('/login', { replace: true })
    }
  }

  return (
    <main className="workspace-page">
      <header className="workspace-header">
        <div>
          <p className="auth-kicker">Driftwood Capital</p>
          <h1>Document Copilot</h1>
        </div>
        <button className="sign-out" type="button" onClick={handleSignOut}>
          Sign out
        </button>
      </header>
      <section className="workspace-empty" aria-labelledby="workspace-title">
        <span className="workspace-line" aria-hidden="true" />
        <p className="auth-kicker">Your research desk</p>
        <h2 id="workspace-title">Ready for your next question.</h2>
        <p>
          Your authenticated workspace is ready. Document search and cited
          answers will appear here next.
        </p>
      </section>
    </main>
  )
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route
          path="/*"
          element={
            <ProtectedRoute>
              <Routes>
                <Route path="/" element={<WorkspacePage />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </ProtectedRoute>
          }
        />
      </Routes>
    </BrowserRouter>
  )
}

export default App
