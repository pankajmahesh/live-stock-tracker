import { useState, useEffect } from 'react';
import SystemControlCenter from './SystemControlCenter';
import StockCoverageReport from './StockCoverageReport';
import HarnessPanel from './HarnessPanel';

export default function OperationsDashboard() {
  const [activeTab, setActiveTab] = useState<'system' | 'coverage' | 'harness'>('system');

  const tabs = [
    { id: 'system', label: 'System', icon: '🎛️', component: <SystemControlCenter /> },
    { id: 'coverage', label: 'Coverage', icon: '📊', component: <StockCoverageReport /> },
    { id: 'harness', label: 'Harness', icon: '🧪', component: <HarnessPanel /> }
  ];

  return (
    <div className="space-y-4">
      {/* Tab Navigation */}
      <div style={{
        display: 'flex',
        gap: '8px',
        backgroundColor: '#ffffff',
        padding: '8px',
        borderRadius: '8px',
        borderBottom: '1px solid #d1d5db'
      }}>
        {tabs.map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id as any)}
            style={{
              flex: 1,
              padding: '12px 16px',
              backgroundColor: activeTab === tab.id ? '#f3f4f6' : '#ffffff',
              color: '#000000',
              border: activeTab === tab.id ? '2px solid #6b7280' : '1px solid #d1d5db',
              borderRadius: '6px',
              fontWeight: activeTab === tab.id ? 'bold' : 'normal',
              cursor: 'pointer',
              fontSize: '14px',
              transition: 'all 0.2s'
            }}
            onMouseOver={(e) => {
              if (activeTab !== tab.id) {
                e.currentTarget.style.backgroundColor = 'rgb(243, 244, 246)';
              }
            }}
            onMouseOut={(e) => {
              if (activeTab !== tab.id) {
                e.currentTarget.style.backgroundColor = 'transparent';
              }
            }}
          >
            {tab.icon} {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      <div style={{ paddingTop: '16px' }}>
        {activeTab === 'system' && (
          <div>
            <h1 style={{ fontSize: '24px', fontWeight: 'bold', marginBottom: '16px', margin: '0 0 16px 0' }}>
              🎛️ System Control Center
            </h1>
            <SystemControlCenter />
          </div>
        )}
        {activeTab === 'harness' && (
          <div>
            <h1 style={{ fontSize: '24px', fontWeight: 'bold', marginBottom: '16px', margin: '0 0 16px 0' }}>
              🧪 Harness
            </h1>
            <HarnessPanel />
          </div>
        )}
        {activeTab === 'coverage' && (
          <div>
            <h1 style={{ fontSize: '24px', fontWeight: 'bold', marginBottom: '16px', margin: '0 0 16px 0' }}>
              📊 Stock Coverage Report
            </h1>
            <StockCoverageReport />
          </div>
        )}
      </div>
    </div>
  );
}
