/**
 * Verdict Helper - Convert conviction scores to Buy/Sell/Hold verdicts
 */

export interface Verdict {
  label: string;
  color: string;
  bgColor: string;
  icon: string;
  description: string;
}

export function getVerdict(convictionScore: number): Verdict {
  if (convictionScore >= 75) {
    return {
      label: 'STRONG BUY',
      color: '#059669',
      bgColor: '#ecfdf5',
      icon: '↑↑',
      description: 'Very High Conviction - Strong Buy Signal'
    };
  }

  if (convictionScore >= 60) {
    return {
      label: 'BUY',
      color: '#16a34a',
      bgColor: '#f0fdf4',
      icon: '↑',
      description: 'High Conviction - Buy Signal'
    };
  }

  if (convictionScore >= 45) {
    return {
      label: 'HOLD',
      color: '#ea580c',
      bgColor: '#fff7ed',
      icon: '→',
      description: 'Moderate Conviction - Hold/Watch'
    };
  }

  return {
    label: 'SELL',
    color: '#dc2626',
    bgColor: '#fef2f2',
    icon: '↓',
    description: 'Low Conviction - Sell/Avoid'
  };
}

export function getVerdictColor(convictionScore: number): string {
  const verdict = getVerdict(convictionScore);
  return verdict.color;
}

export function getVerdictBgColor(convictionScore: number): string {
  const verdict = getVerdict(convictionScore);
  return verdict.bgColor;
}
