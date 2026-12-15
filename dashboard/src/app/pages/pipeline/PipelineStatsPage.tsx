import { useEffect, useState } from 'react';
import { BarChart3 } from 'lucide-react';
import { getStats, type StatsResponse } from '../../../services/eventsApi';

function BreakdownList({ title, counts }: { title: string; counts: Record<string, number> }) {
  const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  const max = entries.length > 0 ? entries[0][1] : 1;

  return (
    <div className="glass rounded-xl p-4 border border-slate-200 dark:border-white/5">
      <div className="flex items-center gap-2 mb-3">
        <BarChart3 className="w-4 h-4 text-cyan-400" />
        <span className="text-sm font-mono text-cyan-400">{title}</span>
      </div>
      <div className="space-y-2">
        {entries.map(([key, count]) => (
          <div key={key}>
            <div className="flex items-center justify-between text-xs mb-1">
              <span className="text-slate-800 dark:text-gray-300">{key}</span>
              <span className="text-gray-500 font-mono">{count}</span>
            </div>
            <div className="h-1.5 rounded-full bg-white/5 overflow-hidden">
              <div className="h-full bg-cyan-500/60 rounded-full" style={{ width: `${(count / max) * 100}%` }} />
            </div>
          </div>
        ))}
        {entries.length === 0 && <div className="text-sm text-gray-500">No events in this range.</div>}
      </div>
    </div>
  );
}

export function PipelineStatsPage() {
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getStats()
      .then(setStats)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load stats'));
  }, []);

  const totalEvents = stats ? Object.values(stats.byType).reduce((a, b) => a + b, 0) : 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Pipeline Stats</h1>
        <p className="text-sm text-gray-500 font-mono">GET /api/stats — counts by type and by camera</p>
      </div>

      {error && <div className="text-sm text-red-400 font-mono">{error}</div>}

      <div className="glass rounded-xl p-4 border border-slate-200 dark:border-white/5 inline-block">
        <div className="text-2xl font-bold text-cyan-400">{totalEvents}</div>
        <div className="text-xs text-gray-500 font-mono">Total events</div>
      </div>

      {stats && (
        <div className="grid lg:grid-cols-2 gap-4">
          <BreakdownList title="BY TYPE" counts={stats.byType} />
          <BreakdownList title="BY CAMERA" counts={stats.byCamera} />
        </div>
      )}
    </div>
  );
}
