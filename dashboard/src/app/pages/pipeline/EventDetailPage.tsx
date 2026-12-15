import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router';
import { ArrowLeft, ImageOff } from 'lucide-react';
import { getEvent, parseBbox, type EventDetail } from '../../../services/eventsApi';

export function EventDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [event, setEvent] = useState<EventDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [imgSize, setImgSize] = useState<{ w: number; h: number } | null>(null);

  useEffect(() => {
    if (!id) return;
    getEvent(id)
      .then(setEvent)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load event'));
  }, [id]);

  if (error) {
    return (
      <div className="space-y-4">
        <BackLink />
        <div className="glass rounded-xl p-8 border border-red-500/20 text-center text-red-400">{error}</div>
      </div>
    );
  }

  if (!event) {
    return (
      <div className="space-y-4">
        <BackLink />
        <div className="text-gray-500 text-sm font-mono">Loading…</div>
      </div>
    );
  }

  const bbox = parseBbox(event.bbox);

  return (
    <div className="space-y-6">
      <BackLink />

      <div>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">{event.type}</h1>
        <p className="text-sm text-gray-500 font-mono">{event.id}</p>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 glass rounded-xl p-4 border border-slate-200 dark:border-white/5">
          {event.snapshotUrl ? (
            <div className="relative inline-block max-w-full">
              <img
                src={event.snapshotUrl}
                alt={`Snapshot for detection ${event.id}`}
                className="max-w-full rounded-lg block"
                onLoad={(e) =>
                  setImgSize({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })
                }
              />
              {imgSize && bbox && (
                <div
                  className="absolute border-2 border-red-500 shadow-[0_0_12px_rgba(239,68,68,0.6)]"
                  style={{
                    left: `${(bbox[0] / imgSize.w) * 100}%`,
                    top: `${(bbox[1] / imgSize.h) * 100}%`,
                    width: `${(bbox[2] / imgSize.w) * 100}%`,
                    height: `${(bbox[3] / imgSize.h) * 100}%`,
                  }}
                />
              )}
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center py-16 text-gray-500">
              <ImageOff className="w-10 h-10 mb-3 opacity-50" />
              Snapshot unavailable (its presigned URL may have expired)
            </div>
          )}
        </div>

        <div className="glass rounded-xl p-4 border border-slate-200 dark:border-white/5 space-y-3">
          <Field label="Camera" value={event.cameraId} />
          <Field label="Confidence" value={`${(event.confidence * 100).toFixed(1)}%`} />
          <Field label="Bounding box (x, y, w, h)" value={bbox ? bbox.join(', ') : 'unavailable'} />
          <Field label="Captured at" value={new Date(event.capturedAt).toLocaleString()} />
          <Field label="Detected at" value={new Date(event.detectedAt).toLocaleString()} />
          <Field label="Snapshot key" value={event.snapshotKey} mono />
        </div>
      </div>
    </div>
  );
}

function Field({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <div className="text-[10px] font-mono text-gray-500 tracking-wider mb-0.5">{label.toUpperCase()}</div>
      <div className={`text-sm text-slate-800 dark:text-white break-all ${mono ? 'font-mono text-xs' : ''}`}>{value}</div>
    </div>
  );
}

function BackLink() {
  return (
    <Link to="/app/pipeline/events" className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-cyan-400">
      <ArrowLeft className="w-4 h-4" /> Back to event history
    </Link>
  );
}
