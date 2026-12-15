import { useEffect, useState } from 'react';
import { Camera as CameraIcon, Signal, SignalZero } from 'lucide-react';
import { listCameras, isCameraOnline, CAMERA_ONLINE_WINDOW_S, type Camera } from '../../../services/eventsApi';

export function CameraStatusPage() {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [now, setNow] = useState(new Date());

  // Re-fetch camera rows periodically, and re-derive online/offline every
  // second in between so a camera visibly flips to offline the moment it
  // crosses the 30s window, without waiting for the next fetch.
  useEffect(() => {
    const fetchCameras = () => listCameras().then(setCameras).catch(() => {});
    fetchCameras();
    const fetchId = window.setInterval(fetchCameras, 10000);
    const tickId = window.setInterval(() => setNow(new Date()), 1000);
    return () => {
      window.clearInterval(fetchId);
      window.clearInterval(tickId);
    };
  }, []);

  const onlineCount = cameras.filter((c) => isCameraOnline(c, now)).length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Camera Status</h1>
        <p className="text-sm text-gray-500 font-mono">
          Online if last seen within {CAMERA_ONLINE_WINDOW_S}s • {onlineCount}/{cameras.length} online
        </p>
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {cameras.map((cam) => {
          const online = isCameraOnline(cam, now);
          const ageS = cam.lastSeenAt ? Math.floor((now.getTime() - new Date(cam.lastSeenAt).getTime()) / 1000) : null;
          return (
            <div
              key={cam.id}
              className={`glass rounded-xl p-4 border transition-all ${online ? 'border-emerald-500/20' : 'border-gray-500/10'}`}
            >
              <div className="flex items-start justify-between mb-2">
                <div className="flex items-center gap-2">
                  <div className="w-8 h-8 rounded-lg bg-cyan-500/10 flex items-center justify-center">
                    <CameraIcon className="w-4 h-4 text-cyan-400" />
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-slate-800 dark:text-white">{cam.name || cam.id}</div>
                    <div className="text-[10px] text-gray-600 font-mono">{cam.id}</div>
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  {online ? (
                    <Signal className="w-3.5 h-3.5 text-emerald-400" />
                  ) : (
                    <SignalZero className="w-3.5 h-3.5 text-gray-500" />
                  )}
                  <span className={`text-[10px] font-mono ${online ? 'text-emerald-400' : 'text-gray-500'}`}>
                    {online ? 'ONLINE' : 'OFFLINE'}
                  </span>
                </div>
              </div>
              <div className="text-xs text-gray-500">{cam.location || 'Unknown location'}</div>
              <div className="text-[10px] text-gray-600 font-mono mt-1">
                {ageS === null ? 'Never seen' : `Last seen ${ageS}s ago`}
              </div>
            </div>
          );
        })}
        {cameras.length === 0 && (
          <div className="col-span-full glass rounded-xl p-8 border border-slate-200 dark:border-white/5 text-center text-gray-500">
            No cameras have reported detections yet.
          </div>
        )}
      </div>
    </div>
  );
}
