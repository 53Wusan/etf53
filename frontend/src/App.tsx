import { lazy, Suspense, useEffect, useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { ApiError, api, staticDesk } from './api'
import Layout from './components/Layout'
import LoginPage from './pages/LoginPage'

const PairedDesk = lazy(() => import('./pages/PairedDesk'))
const PortfolioPage = lazy(() => import('./pages/PortfolioPage'))
const TradesPage = lazy(() => import('./pages/TradesPage'))
const ResearchPage = lazy(() => import('./pages/ResearchPage'))
const MethodPage = lazy(() => import('./pages/MethodPage'))
const ExecutionPage = lazy(() => import('./pages/ExecutionPage'))
const ShadowPage = lazy(() => import('./pages/ShadowPage'))

export default function App() {
  const location = useLocation()
  if (!staticDesk && location.pathname === '/login') return <Routes><Route path="/login" element={<LoginPage />} /></Routes>
  if (staticDesk) return <Layout><Suspense fallback={<p role="status">核对收盘数据中…</p>}><Routes>
    <Route path="/market" element={<ExecutionPage key="market" />} />
    <Route path="/portfolio" element={<Navigate to="/account" replace />} />
    <Route path="*" element={<PairedDesk />} />
  </Routes></Suspense></Layout>
  return <AuthenticatedApp />
}

function AuthenticatedApp() {
  const [authenticated, setAuthenticated] = useState<boolean | null>(null)
  useEffect(() => {
    api('/auth/me').then(() => setAuthenticated(true)).catch((error) => setAuthenticated(!(error instanceof ApiError && error.status === 401)))
  }, [])
  if (authenticated === null) return <div className="app-loading"><span className="brand-mark large">L</span><p>正在打开策略台…</p></div>
  if (!authenticated) return <Navigate to="/login" replace />
  return <Layout><Suspense fallback={<div className="empty">正在加载页面…</div>}><Routes><Route path="/" element={<ExecutionPage />} />{staticDesk && <Route path="/market" element={<ExecutionPage key="market" />} />}<Route path="/research" element={<ResearchPage />} /><Route path="/method" element={<MethodPage />} /><Route path="/account" element={<ShadowPage />} /><Route path="/portfolio" element={staticDesk ? <Navigate to="/account" replace /> : <PortfolioPage />} /><Route path="/trades" element={staticDesk ? <Navigate to="/account" replace /> : <TradesPage />} /><Route path="/sentiment" element={<Navigate to="/#index-history" replace />} /><Route path="*" element={<Navigate to="/" replace />} /></Routes></Suspense></Layout>
}
