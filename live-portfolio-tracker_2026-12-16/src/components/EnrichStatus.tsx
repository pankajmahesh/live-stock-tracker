interface EnrichStatusProps {
  message: string;
  failedCount: number;
  enriching: boolean;
  onRetry: () => void;
}

// Status banner shared by Top 15 and Legacy. Stays visible until the next enrich run.
export default function EnrichStatus({ message, failedCount, enriching, onRetry }: EnrichStatusProps) {
  if (!message) return null;

  return (
    <div className={`mb-4 px-4 py-2 rounded text-sm flex items-center justify-between gap-4 ${
      message.includes('✅')
        ? 'bg-green-100 text-green-700 border border-green-300'
        : 'bg-orange-100 text-orange-700 border border-orange-300'
    }`}>
      <span>{message}</span>
      {failedCount > 0 && !enriching && (
        <button
          onClick={onRetry}
          className="shrink-0 px-3 py-1 rounded bg-orange-600 text-white text-xs font-bold hover:bg-orange-700"
        >
          Retry {failedCount} failed
        </button>
      )}
    </div>
  );
}
