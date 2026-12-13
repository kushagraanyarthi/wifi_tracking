import { useEffect, useRef, useState, useCallback } from 'react';

const WS_URL  = 'ws://localhost:8000/ws';
const API_URL = 'http://localhost:8000';

export function useWifiSocket() {
  const [state, setState]       = useState(null);
  const [connected, setConn]    = useState(false);
  const wsRef                   = useRef(null);
  const reconnTimer             = useRef(null);

  const connect = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState < 2) return;
    const ws = new WebSocket(WS_URL);
    wsRef.current = ws;

    ws.onopen  = () => { setConn(true); clearTimeout(reconnTimer.current); };
    ws.onclose = () => {
      setConn(false);
      reconnTimer.current = setTimeout(connect, 2000);
    };
    ws.onerror = () => ws.close();
    ws.onmessage = (e) => {
      try { setState(JSON.parse(e.data)); } catch { /* ignore */ }
    };
  }, []);

  useEffect(() => {
    connect();
    return () => {
      clearTimeout(reconnTimer.current);
      wsRef.current?.close();
    };
  }, [connect]);

  const post = useCallback(async (path, params = {}) => {
    const url = new URL(API_URL + path);
    Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, v));
    const r = await fetch(url.toString(), { method: 'POST' });
    return r.json();
  }, []);

  return { state, connected, post };
}
