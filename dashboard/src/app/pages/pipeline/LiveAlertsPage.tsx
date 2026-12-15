import { Link } from 'react-router';
import { Radio, Wifi, WifiOff, Loader2 } from 'lucide-react';
import { useAlertsFeed } from '../../hooks/useAlertsFeed';

const statusConfig = {
  connected: { label: 'LIVE', icon: Wifi, color: 'text-emerald-400', dot: 'bg-emerald-400' },
  connecting: { label: 'CONNECTING', icon: Loader2, color: 'text-amber-400', dot: 'bg-amber-400' },
  disconnected: { label: 'RECONNECTING', icon: WifiOff, color: 'text-red-400', dot: 'bg-red-400' },
} as const;

export function LiveAlertsPage() {
  const { alerts, status } = useAlertsFeed(50);
  const cfg = statusConfig[status];
  const StatusIcon = cfg.icon;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Live Alerts</h1>
          <p className="text-sm text-gray-500 font-mono">Real-time feed over /topic/alerts (STOMP/WebSocket)</p>
        </div>
        <div className={`flex items-center gap-2 glass rounded-lg px-3 py-1.5 border border-slate-200 dark:border-white/5`}>
          <span className={`w-2 h-2 rounded-full ${cfg.dot} ${status === 'connected' ? 'animate-pulse' : ''}`} />
          <StatusIcon className={`w-3.5 h-3.5 ${cfg.color} ${status === 'connecting' ? 'animate-spin' : ''}`} />
          <span className={`text-xs font-mono ${cfg.color}`}>{cfg.label}</span>
        </div>
      </div>

      <div className="space-y-3">
        {alerts.length === 0 && (
          <div className="glass rounded-xl p-8 border border-slate-200 dark:border-white/5 text-center">
            <Radio className="w-10 h-10 text-gray-500 mx-auto mb-3" />
            <div className="text-slate-800 dark:text-white font-semibold">Waiting for detections</div>
            <div className="text-gray-500 text-sm">New alerts will appear here the moment they're published.</div>
          </div>
        )}
        {alerts.map((alert) => (
          <Link
            key={alert.id}
            to={`/app/pipeline/events/${alert.id}`}
            className="block glass rounded-xl p-4 border border-slate-200 dark:border-white/5 transition-all hover:border-cyan-500/30"
          >
            <div className="flex items-center justify-between gap-4">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-8 h-8 rounded-lg bg-cyan-500/10 flex items-center justify-center shrink-0">
                  <Radio className="w-4 h-4 text-cyan-400" />
                </div>
                <div className="min-w-0">
                  <div className="text-sm font-bold text-slate-800 dark:text-white truncate">{alert.type}</div>
                  <div className="text-xs text-gray-500 font-mono truncate">
                    {alert.cameraId} • {(alert.confidence * 100).toFixed(0)}% confidence
                  </div>
                </div>
              </div>
              <div className="text-[10px] text-gray-600 font-mono shrink-0">
                {new Date(alert.detectedAt).toLocaleTimeString()}
              </div>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
