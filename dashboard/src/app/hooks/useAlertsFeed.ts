import { useEffect, useRef, useState } from 'react';
import { Client, type IMessage } from '@stomp/stompjs';
import type { EventSummary } from '@/services/eventsApi';

export type AlertFeedStatus = 'connecting' | 'connected' | 'disconnected';

/**
 * Subscribes to events-service's /topic/alerts over STOMP-over-WebSocket.
 * @stomp/stompjs's reconnectDelay drives the auto-reconnect: on any drop it
 * keeps retrying on that interval and re-subscribes once the connection is
 * back, so callers don't need their own retry loop.
 */
export function useAlertsFeed(maxItems = 50) {
  const [alerts, setAlerts] = useState<EventSummary[]>([]);
  const [status, setStatus] = useState<AlertFeedStatus>('connecting');
  const maxItemsRef = useRef(maxItems);
  maxItemsRef.current = maxItems;

  useEffect(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const client = new Client({
      brokerURL: `${protocol}://${window.location.host}/ws`,
      reconnectDelay: 4000,
      onConnect: () => {
        setStatus('connected');
        client.subscribe('/topic/alerts', (message: IMessage) => {
          const event = JSON.parse(message.body) as EventSummary;
          setAlerts((prev) => [event, ...prev].slice(0, maxItemsRef.current));
        });
      },
      onWebSocketClose: () => setStatus('disconnected'),
      onStompError: () => setStatus('disconnected'),
    });

    client.activate();
    return () => {
      client.deactivate();
    };
  }, []);

  return { alerts, status };
}
