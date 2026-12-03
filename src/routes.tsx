import { RouteObject } from 'react-router-dom'
import HomePage from './components/HomePage'
import PortfolioDashboard from './components/PortfolioDashboard'
import Top15View from './components/Top15View'
import OperationsDashboard from './components/OperationsDashboard'
import AnalyzeStock from './components/AnalyzeStock'
import PortfolioResearchWidget from './components/PortfolioResearchWidget'
import LegacyView from './components/LegacyView'
import StockUniverse from './components/StockUniverse'
import StockVerification from './components/StockVerification'

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <HomePage />,
    children: [
      {
        path: '',
        element: <PortfolioDashboard />
      }
    ]
  },
  {
    path: '/portfolio',
    element: <PortfolioDashboard />
  },
  {
    path: '/top15',
    element: <Top15View />
  },
  {
    path: '/operations',
    element: <OperationsDashboard />
  },
  {
    path: '/performance',
    element: <OperationsDashboard />
  },
  {
    path: '/monitoring',
    element: <OperationsDashboard />
  },
  {
    path: '/analyze',
    element: <AnalyzeStock />
  },
  {
    path: '/analyze/:symbol',
    element: <AnalyzeStock />
  },
  {
    path: '/network',
    element: <OperationsDashboard />
  },
  {
    path: '/research',
    element: <PortfolioResearchWidget />
  },
  {
    path: '/verify',
    element: <StockVerification />
  },
  {
    path: '/legacy',
    element: <LegacyView />
  },
  {
    path: '/universe',
    element: <StockUniverse />
  }
]
