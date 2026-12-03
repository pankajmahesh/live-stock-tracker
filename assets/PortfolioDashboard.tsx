'use client';

import React, { useState, useEffect } from 'react';
import HomePage from './HomePage';
import PerStockDetail from './PerStockDetail';
import Top15View from './Top15View';
import LegacyView from './LegacyView';

export default function PortfolioDashboard() {
  const [activeTab, setActiveTab] = useState('home');
  const [symbol, setSymbol] = useState('NAUKRI');

  return (
    <div className="min-h-screen bg-white">
      {/* Tabs */}
      <div className="sticky top-0 bg-white border-b border-gray-200 px-8 py-4">
        <div className="flex gap-8">
          <button
            onClick={() => setActiveTab('home')}
            className={`font-medium py-2 border-b-2 transition-colors ${
              activeTab === 'home'
                ? 'text-blue-600 border-blue-600'
                : 'text-gray-600 border-transparent hover:text-gray-900'
            }`}
          >
            Dashboard
          </button>
          <button
            onClick={() => setActiveTab('stock')}
            className={`font-medium py-2 border-b-2 transition-colors ${
              activeTab === 'stock'
                ? 'text-blue-600 border-blue-600'
                : 'text-gray-600 border-transparent hover:text-gray-900'
            }`}
          >
            Stock Detail
          </button>
          <button
            onClick={() => setActiveTab('top15')}
            className={`font-medium py-2 border-b-2 transition-colors ${
              activeTab === 'top15'
                ? 'text-blue-600 border-blue-600'
                : 'text-gray-600 border-transparent hover:text-gray-900'
            }`}
          >
            Top 15 Conviction
          </button>
          <button
            onClick={() => setActiveTab('legacy')}
            className={`font-medium py-2 border-b-2 transition-colors ${
              activeTab === 'legacy'
                ? 'text-blue-600 border-blue-600'
                : 'text-gray-600 border-transparent hover:text-gray-900'
            }`}
          >
            Nuwama Legacy
          </button>
        </div>
      </div>

      {/* Content */}
      {activeTab === 'home' && <HomePage />}
      {activeTab === 'stock' && <div className="p-8"><PerStockDetail symbol={symbol} onSymbolChange={setSymbol} /></div>}
      {activeTab === 'top15' && <div className="p-8"><Top15View /></div>}
      {activeTab === 'legacy' && <div className="p-8"><LegacyView /></div>}
    </div>
  );
}
