import { useEffect, useState } from 'react';
import { API_BASE_URL } from '../api/client';

const CLIENT_ID_KEY = 'interia_presence_client_id';
const HEARTBEAT_INTERVAL_MS = 20_000;

function getOrCreateClientId() {
  try {
    const existing = window.sessionStorage.getItem(CLIENT_ID_KEY);
    if (existing && /^[a-zA-Z0-9_-]{8,64}$/.test(existing)) {
      return existing;
    }
    const generated =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID()
        : `tab_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
    window.sessionStorage.setItem(CLIENT_ID_KEY, generated);
    return generated;
  } catch {
    return `tab_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
  }
}

export default function LiveUsersBadge() {
  const [activeUsers, setActiveUsers] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const clientId = getOrCreateClientId();
    const pingUrl = `${API_BASE_URL}/api/presence/ping`;
    const leaveUrl = `${API_BASE_URL}/api/presence/leave`;

    const sendPing = async () => {
      if (document.visibilityState === 'hidden') return;
      try {
        const res = await fetch(pingUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ client_id: clientId }),
          keepalive: true,
        });
        if (!res.ok) return;
        const data = await res.json();
        if (!cancelled && typeof data.active_users === 'number') {
          setActiveUsers(data.active_users);
        }
      } catch {
        // Silently ignore transient backend cold-start or network errors.
      }
    };

    const sendLeave = () => {
      try {
        const body = new Blob([JSON.stringify({ client_id: clientId })], {
          type: 'application/json',
        });
        if (navigator.sendBeacon) {
          navigator.sendBeacon(leaveUrl, body);
        }
      } catch {
        // Ignore errors on page unload.
      }
    };

    const handleVisibility = () => {
      if (document.visibilityState === 'visible') {
        sendPing();
      }
    };

    sendPing();
    const timer = window.setInterval(sendPing, HEARTBEAT_INTERVAL_MS);
    window.addEventListener('pagehide', sendLeave);
    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
      window.removeEventListener('pagehide', sendLeave);
      document.removeEventListener('visibilitychange', handleVisibility);
      sendLeave();
    };
  }, []);

  if (activeUsers === null) return null;

  return (
    <div
      className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#EAE9E6] border border-[#C7C5C0] text-[11px] font-medium text-[#343434] whitespace-nowrap"
      title="Approximate active browser tabs right now (updated every 20s)"
    >
      <span className="relative flex h-2 w-2">
        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-500 opacity-75" />
        <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-600" />
      </span>
      <span>{activeUsers} live</span>
    </div>
  );
}
