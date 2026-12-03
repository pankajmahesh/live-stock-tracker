'use client';

interface Props {
  data: any;
}

export default function StatisticsPanel({ data }: Props) {
  const confidence = data?.target?.confidence || 0;
  const gainPct = data?.returns?.gainPct || 0;
  const distancePct = data?.target?.distancePct || 0;

  const sentiment = data?.sentiment?.overallSignal;
  const isBearish = sentiment?.includes('bearish');

  return (
    <div className="bg-white">
      <div className="mb-8">
        <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide mb-4">
          Statistics
        </h3>

        {/* Pattern Count */}
        <div className="mb-6">
          <p className="text-3xl font-bold text-gray-900">{data?.patterns?.length || 0}</p>
          <p className="text-sm text-gray-600">Total Patterns</p>
        </div>

        {/* Annualized ROI */}
        <div className="mb-6">
          <p className="text-3xl font-bold text-gray-900">
            {data?.returns?.annualizedRoi?.toFixed(2)}%
          </p>
          <p className="text-sm text-gray-600">Annualized ROI</p>
        </div>

        {/* Correct Predictions */}
        <div className="mb-6">
          <p className="text-3xl font-bold text-gray-900">
            {data?.returns?.correctPredictionsPct?.toFixed(2)}%
          </p>
          <p className="text-sm text-gray-600">Correct Predictions</p>
        </div>

        {/* Confidence */}
        <div className="mb-6">
          <p className="text-3xl font-bold text-gray-900">{confidence.toFixed(2)}%</p>
          <p className="text-sm text-gray-600">Confidence to Target</p>
        </div>

        {/* Distance to Target */}
        <div className="mb-6">
          <p className="text-3xl font-bold text-gray-900">${distancePct.toFixed(2)}</p>
          <p className="text-sm text-gray-600">Distance to Target</p>
        </div>
      </div>

      {/* Sentiment Badge */}
      <div className={`px-4 py-3 rounded-lg text-center font-medium ${
        isBearish
          ? 'bg-red-50 text-red-700 border border-red-200'
          : 'bg-green-50 text-green-700 border border-green-200'
      }`}>
        {isBearish ? '📉 Bearish' : '📈 Bullish'}
      </div>
    </div>
  );
}
