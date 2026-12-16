/**
 * Contrarian Entry Opportunity Component
 *
 * Displays 🎯 BUYING OPPORTUNITY flag when:
 * - Conviction ≥ 70%
 * - Trend = downtrend
 * - Philosophy: Strong fundamentals override temporary technicals
 *
 * Usage:
 * <ContraryianEntryFlag stock={stock} conviction={conviction} trend={trend} />
 */

import React from 'react';
import { Tooltip } from '@mui/material';
import { styled } from '@mui/material/styles';

const ContraryianBadge = styled('div')(({ theme }) => ({
  display: 'inline-flex',
  alignItems: 'center',
  gap: '6px',
  padding: '6px 12px',
  backgroundColor: '#1a472a',  // Dark green
  color: '#4ade80',             // Green text
  borderRadius: '6px',
  border: '1.5px solid #4ade80',
  fontWeight: '600',
  fontSize: '13px',
  animation: 'pulse 2s infinite',

  '@keyframes pulse': {
    '0%, 100%': {
      opacity: 1,
    },
    '50%': {
      opacity: 0.7,
    },
  }
}));

const OpportunityIcon = styled('span')({
  fontSize: '16px',
  fontWeight: 'bold',
});

const ContraryianEntryFlag = ({
  stock = {},
  conviction = 0,
  trend = '',
  showTooltip = true
}) => {
  // Auto-detect contrarian entry
  const isContraryian = conviction >= 70 && trend === 'downtrend';

  if (!isContraryian) {
    return null;
  }

  const tooltipText = `
    🎯 CONTRARIAN BUYING OPPORTUNITY

    ${stock.symbol || 'Stock'} has ${conviction.toFixed(1)}% conviction
    despite ${trend} price action.

    Philosophy: Strong fundamentals + analyst bullishness
    override temporary technical weakness.

    Action: Buy quality stock at lower price.
    Hold: 3-5 years through quarterly rebalancing.
  `;

  return (
    <Tooltip
      title={tooltipText}
      placement="top"
      arrow
      enterDelay={200}
    >
      <ContraryianBadge>
        <OpportunityIcon>🎯</OpportunityIcon>
        <span>BUYING OPPORTUNITY</span>
      </ContraryianBadge>
    </Tooltip>
  );
};

export default ContraryianEntryFlag;

/**
 * Integration Example:
 *
 * In your StockCard or Watchlist component:
 *
 * <div className="stock-header">
 *   <h3>{stock.symbol}</h3>
 *   <div className="conviction-section">
 *     <ConvictionBadge conviction={conviction} />
 *     <ContraryianEntryFlag
 *       stock={stock}
 *       conviction={conviction}
 *       trend={trend}
 *     />
 *   </div>
 * </div>
 */

/**
 * CSS Alternative (if not using Material-UI):
 *
 * .contrarian-badge {
 *   display: inline-flex;
 *   align-items: center;
 *   gap: 6px;
 *   padding: 6px 12px;
 *   background-color: #1a472a;
 *   color: #4ade80;
 *   border-radius: 6px;
 *   border: 1.5px solid #4ade80;
 *   font-weight: 600;
 *   font-size: 13px;
 *   animation: pulse 2s infinite;
 * }
 *
 * @keyframes pulse {
 *   0%, 100% { opacity: 1; }
 *   50% { opacity: 0.7; }
 * }
 *
 * .contrarian-icon {
 *   font-size: 16px;
 *   font-weight: bold;
 * }
 */
