import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router';
import { History, Search, ChevronRight, Loader2 } from 'lucide-react';
import { listEvents, listCameras, type EventSummary, type Camera } from '../../../services/eventsApi';

export function EventHistoryPage() {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [cameraId, setCameraId] = useState('');
  const [type, setType] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');

  const [items, setItems] = useState<EventSummary[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listCameras().then(setCameras).catch(() => setCameras([]));
  }, []);

  const runSearch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listEvents({
        cameraId: cameraId || undefined,
        type: type || undefined,
        from: from ? new Date(from).toISOString() : undefined,
        to: to ? new Date(to).toISOString() : undefined,
      });
      setItems(res.items);
      setNextCursor(res.nextCursor);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load events');
    } finally {
      setLoading(false);
    }
  }, [cameraId, type, from, to]);

  useEffect(() => {
    runSearch();
  }, [runSearch]);

  const loadMore = async () => {
    if (!nextCursor) return;
    setLoading(true);
    try {
      const res = await listEvents({
        cameraId: cameraId || undefined,
        type: type || undefined,
        from: from ? new Date(from).toISOString() : undefined,
        to: to ? new Date(to).toISOString() : undefined,
        cursor: nextCursor,
      });
      setItems((prev) => [...prev, ...res.items]);
      setNextCursor(res.nextCursor);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load more events');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Event History</h1>
        <p className="text-sm text-gray-500 font-mono">GET /api/events with filters, newest first</p>
      </div>

      <div className="glass rounded-xl p-4 border border-slate-200 dark:border-white/5 grid sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div>
          <label className="block text-[10px] font-mono text-gray-500 mb-1 tracking-wider">CAMERA</label>
          <select
            value={cameraId}
            onChange={(e) => setCameraId(e.target.value)}
            className="w-full bg-white/5 border border-slate-200 dark:border-white/10 rounded-lg px-3 py-2 text-sm text-slate-800 dark:text-white focus:outline-none focus:border-cyan-500/40"
          >
            <option value="">All cameras</option>
            {cameras.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name || c.id}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-[10px] font-mono text-gray-500 mb-1 tracking-wider">TYPE</label>
          <input
            type="text"
            value={type}
            onChange={(e) => setType(e.target.value)}
            placeholder="e.g. Gun"
            className="w-full bg-white/5 border border-slate-200 dark:border-white/10 rounded-lg px-3 py-2 text-sm text-slate-800 dark:text-white placeholder-gray-600 focus:outline-none focus:border-cyan-500/40"
          />
        </div>
        <div>
          <label className="block text-[10px] font-mono text-gray-500 mb-1 tracking-wider">FROM</label>
          <input
            type="datetime-local"
            value={from}
            onChange={(e) => setFrom(e.target.value)}
            className="w-full bg-white/5 border border-slate-200 dark:border-white/10 rounded-lg px-3 py-2 text-sm text-slate-800 dark:text-white focus:outline-none focus:border-cyan-500/40"
          />
        </div>
        <div>
          <label className="block text-[10px] font-mono text-gray-500 mb-1 tracking-wider">TO</label>
          <input
            type="datetime-local"
            value={to}
            onChange={(e) => setTo(e.target.value)}
            className="w-full bg-white/5 border border-slate-200 dark:border-white/10 rounded-lg px-3 py-2 text-sm text-slate-800 dark:text-white focus:outline-none focus:border-cyan-500/40"
          />
        </div>
        <div className="flex items-end">
          <button onClick={runSearch} className="btn-primary text-xs py-2 px-4 w-full flex items-center justify-center gap-2">
            <Search className="w-4 h-4" /> Search
          </button>
        </div>
      </div>

      {error && <div className="text-sm text-red-400 font-mono">{error}</div>}

      <div className="glass rounded-xl border border-slate-200 dark:border-white/5 overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 dark:border-white/5 text-left text-[10px] font-mono text-gray-500 tracking-wider">
              <th className="px-4 py-3">TYPE</th>
              <th className="px-4 py-3">CAMERA</th>
              <th className="px-4 py-3">CONFIDENCE</th>
              <th className="px-4 py-3">DETECTED AT</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody>
            {items.map((e) => (
              <tr key={e.id} className="border-b border-slate-200 dark:border-white/5 last:border-0 hover:bg-white/5">
                <td className="px-4 py-3 font-semibold text-slate-800 dark:text-white">{e.type}</td>
                <td className="px-4 py-3 text-gray-500 font-mono">{e.cameraId}</td>
                <td className="px-4 py-3 text-gray-500 font-mono">{(e.confidence * 100).toFixed(0)}%</td>
                <td className="px-4 py-3 text-gray-500 font-mono">{new Date(e.detectedAt).toLocaleString()}</td>
                <td className="px-4 py-3 text-right">
                  <Link to={`/app/pipeline/events/${e.id}`} className="text-cyan-400 hover:text-cyan-300 inline-flex items-center gap-1 text-xs">
                    Detail <ChevronRight className="w-3 h-3" />
                  </Link>
                </td>
              </tr>
            ))}
            {items.length === 0 && !loading && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-gray-500">
                  <History className="w-8 h-8 mx-auto mb-2 opacity-50" />
                  No events match these filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="flex justify-center">
        {nextCursor && (
          <button onClick={loadMore} disabled={loading} className="btn-outline text-sm py-2 px-6 flex items-center gap-2">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
            Load more
          </button>
        )}
      </div>
    </div>
  );
}
