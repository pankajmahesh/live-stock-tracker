'use client';

import { useState, useEffect } from 'react';

interface Props {
  symbol: string;
  data: any;
}

export default function TradingIdeas({ symbol, data }: Props) {
  const [news, setNews] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchNews = async () => {
      setLoading(true);
      try {
        const res = await fetch(`http://localhost:8000/api/news/${symbol}`);
        const json = await res.json();
        setNews(json?.articles || []);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    };

    fetchNews();
  }, [symbol]);

  const analysis = `${data?.name} is showing ${data?.sentiment?.overallSignal || 'neutral'} signals.
    ${data?.patterns?.length || 0} technical patterns detected.
    Target price: $${data?.target?.target || 'N/A'} with ${data?.target?.confidence || 0}% confidence.`;

  return (
    <div className="grid grid-cols-2 gap-8">
      {/* Trading Idea */}
      <div className="bg-white border border-gray-200 rounded-lg p-6">
        <h3 className="font-semibold text-gray-900 mb-4">Trading Idea</h3>
        <p className="text-sm text-gray-700 leading-relaxed">{analysis}</p>
      </div>

      {/* News Feed */}
      <div className="bg-white border border-gray-200 rounded-lg p-6">
        <h3 className="font-semibold text-gray-900 mb-4">Latest News</h3>
        {loading ? (
          <p className="text-gray-600 text-sm">Loading news...</p>
        ) : news.length > 0 ? (
          <div className="space-y-3 max-h-48 overflow-y-auto">
            {news.slice(0, 5).map((article, i) => (
              <div key={i} className="pb-3 border-b border-gray-100 last:border-0">
                <p className="text-sm font-medium text-gray-900 line-clamp-2">{article.title}</p>
                <p className="text-xs text-gray-500 mt-1">{article.source}</p>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-gray-600 text-sm">No news available</p>
        )}
      </div>
    </div>
  );
}
