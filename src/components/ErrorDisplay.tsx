interface Props {
  error: string;
  details?: string;
  onRetry?: () => void;
}

export default function ErrorDisplay({ error, details, onRetry }: Props) {
  return (
    <div className="p-8">
      <div className="bg-red-50 border-l-4 border-red-500 p-6 rounded">
        <div className="flex justify-between items-start">
          <div>
            <h2 className="text-2xl font-bold text-red-800 mb-2">❌ Error</h2>
            <p className="text-red-700 font-medium mb-2">{error}</p>
            {details && (
              <p className="text-red-600 text-sm mb-4">{details}</p>
            )}
            <div className="text-xs text-red-600 space-y-1">
              <p>• Make sure backend is running on port 8000</p>
              <p>• Check: <code className="bg-red-100 px-2 py-1 rounded">curl /api/health</code></p>
              <p>• Confirm Amazon Bedrock is configured in the backend environment</p>
            </div>
          </div>
          {onRetry && (
            <button
              onClick={onRetry}
              className="ml-4 px-4 py-2 bg-red-600 text-white rounded hover:bg-red-700 font-medium"
            >
              Retry
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
