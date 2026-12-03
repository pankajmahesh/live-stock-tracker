import { BrowserRouter as Router, Routes, Route, Link, useLocation } from 'react-router-dom'
import { routes } from './routes'
import PortfolioDashboard from './components/PortfolioDashboard'
import Top15View from './components/Top15View'
import LegacyView from './components/LegacyView'
import './App.css'

// Tabs that stay mounted while the user is on other pages. Unmounting them would
// drop their in-flight enrich progress and status message. Hidden with CSS instead.
const KEPT_ALIVE_TABS: { path: string; element: JSX.Element }[] = [
  { path: '/top15', element: <Top15View /> },
  { path: '/legacy', element: <LegacyView /> },
]

function KeptAliveTabs() {
  const location = useLocation()
  return (
    <>
      {KEPT_ALIVE_TABS.map(tab => (
        <div key={tab.path} style={{ display: location.pathname === tab.path ? 'block' : 'none' }}>
          {tab.element}
        </div>
      ))}
    </>
  )
}

function Navigation() {
  const location = useLocation()

  const navItems = [
    { path: '/', label: 'Home', icon: '🏠' },
    { path: '/top15', label: 'Top 15', icon: '⭐' },
    { path: '/legacy', label: 'Legacy', icon: '📜' },
    { path: '/universe', label: 'Stock Universe', icon: '📊' },
    { path: '/operations', label: 'Operations', icon: '⚙️' }
  ]

  return (
    <nav style={{
      backgroundColor: '#ffffff',
      color: '#000000',
      padding: '1rem',
      borderBottom: '1px solid #d1d5db',
      marginBottom: '1rem',
      position: 'sticky',
      top: 0,
      zIndex: 100
    }}>
      <div style={{
        maxWidth: '1400px',
        margin: '0 auto',
        display: 'flex',
        gap: '1rem',
        alignItems: 'center',
        overflowX: 'auto',
        paddingBottom: '0.5rem'
      }}>
        <h1 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 'bold', minWidth: 'fit-content', color: '#000000' }}>
          💼 Portfolio
        </h1>

        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          {navItems.map(item => (
            <Link
              key={item.path}
              to={item.path}
              style={{
                padding: '0.5rem 1rem',
                backgroundColor: location.pathname === item.path ? '#f3f4f6' : '#ffffff',
                color: '#000000',
                textDecoration: 'none',
                borderRadius: '0.375rem',
                fontSize: '0.875rem',
                fontWeight: location.pathname === item.path ? 'bold' : 'normal',
                border: location.pathname === item.path ? '2px solid #6b7280' : '1px solid #d1d5db',
                transition: 'all 0.2s',
                whiteSpace: 'nowrap'
              }}
              onMouseOver={(e) => {
                e.currentTarget.style.backgroundColor = '#f9fafb';
                e.currentTarget.style.borderColor = '#9ca3af';
              }}
              onMouseOut={(e) => {
                e.currentTarget.style.backgroundColor = location.pathname === item.path ? '#f3f4f6' : '#ffffff';
                e.currentTarget.style.borderColor = location.pathname === item.path ? '#6b7280' : '#d1d5db';
              }}
            >
              {item.icon} {item.label}
            </Link>
          ))}
        </div>
      </div>
    </nav>
  )
}

function App() {
  return (
    <Router>
      <div style={{ minHeight: '100vh', backgroundColor: '#ffffff' }}>
        <Navigation />

        <main style={{
          maxWidth: '1400px',
          margin: '0 auto',
          padding: '0 1rem'
        }}>
          <KeptAliveTabs />
          <Routes>
            {/* Default route */}
            <Route path="/" element={<PortfolioDashboard />} />

            {/* All other routes; kept-alive tabs render through KeptAliveTabs above */}
            {routes.slice(1).map((route, idx) => (
              <Route
                key={idx}
                path={route.path}
                element={KEPT_ALIVE_TABS.some(t => t.path === route.path) ? <></> : route.element}
              />
            ))}
          </Routes>
        </main>
      </div>
    </Router>
  )
}

export default App
