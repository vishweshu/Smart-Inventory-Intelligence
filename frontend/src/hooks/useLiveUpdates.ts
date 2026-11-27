import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

export function useLiveUpdates() {
  const queryClient = useQueryClient();
  const [connected, setConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState<{ type: string; timestamp: string } | null>(null);

  useEffect(() => {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = import.meta.env.VITE_WS_URL
      ? `${proto}//${window.location.host}${import.meta.env.VITE_WS_URL}`
      : `${proto}//${window.location.host}/ws`;

    let ws: WebSocket | null = null;
    let timer: number | null = null;

    const connect = () => {
      try {
        ws = new WebSocket(wsUrl);
        ws.onopen = () => setConnected(true);
        ws.onclose = () => {
          setConnected(false);
          timer = window.setTimeout(connect, 4000);
        };
        ws.onerror = () => {
          setConnected(false);
        };
        ws.onmessage = (ev) => {
          try {
            const parsed = JSON.parse(ev.data);
            setLastMessage({ type: parsed.type, timestamp: parsed.timestamp });
            queryClient.invalidateQueries();
          } catch {
            // ignore non-json
          }
        };
      } catch {
        setConnected(false);
      }
    };

    connect();
    return () => {
      if (timer) window.clearTimeout(timer);
      if (ws) ws.close();
    };
  }, [queryClient]);

  return { connected, lastMessage };
}
