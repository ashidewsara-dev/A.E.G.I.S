import { createContext, ReactNode, useCallback, useContext, useEffect, useReducer, useRef, useState } from 'react';
import { api } from '../services/api';
import { connect } from '../services/websocket';
import type { Settings, SystemStatus } from '../types';
import { initial, reducer, Store } from './reducer';

interface Value extends Store {
  connected: boolean;
  status?: SystemStatus;
  settings?: Settings;
  level: React.MutableRefObject<number>;
  clapHeard: number;
  send: (text: string) => Promise<void>;
  confirm: (id: string, approve: boolean) => Promise<void>;
  clearChat: () => Promise<void>;
  saveSettings: (patch: Partial<Settings>) => Promise<void>;
  refreshStatus: (force?: boolean) => Promise<void>;
  fail: (e: unknown) => void;
  toast: string;
}

const Context = createContext<Value>(null!);
export const useAssistant = () => useContext(Context);

export function AssistantProvider({ children }: { children: ReactNode }) {
  const [store, dispatch] = useReducer(reducer, initial);
  const [connected, setConnected] = useState(false);
  const [status, setStatus] = useState<SystemStatus>();
  const [settings, setSettings] = useState<Settings>();
  const [clapHeard, setClapHeard] = useState(0);
  const [toast, setToast] = useState('');
  const level = useRef(0);

  const fail = useCallback((e: unknown) => setToast(e instanceof Error ? e.message : String(e)), []);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(''), 5000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const refreshStatus = useCallback(
    (force = false) => api<SystemStatus>(`/system/status?refresh=${force}`).then(setStatus).catch(() => setStatus(undefined)),
    [],
  );

  useEffect(() => connect((e) => {
    if (e.type === 'level') level.current = e.value;
    else if (e.type === 'clap_test') setClapHeard(Date.now());
    else dispatch(e);
  }, setConnected), []);

  useEffect(() => {
    if (!connected) return;
    api<Settings>('/settings').then(setSettings).catch(fail);
    refreshStatus();
    const timer = window.setInterval(() => { if (!document.hidden) refreshStatus(); }, 4000);
    return () => window.clearInterval(timer);
  }, [connected, refreshStatus, fail]);

  useEffect(() => { document.documentElement.dataset.theme = settings?.theme ?? 'blue'; }, [settings?.theme]);

  const value: Value = {
    ...store, connected, status, settings, level, clapHeard, toast, fail, refreshStatus,
    send: (text) => api('/chat', 'POST', { text }).then(() => {}).catch(fail),
    confirm: (id, approve) => api('/chat/confirm', 'POST', { confirmation_id: id, approve }).then(() => {}).catch(fail),
    clearChat: () => api('/chat/new', 'POST').then(() => dispatch({ type: 'clear' })).catch(fail),
    saveSettings: (patch) => api<Settings>('/settings', 'PUT', patch).then((s) => { setSettings(s); refreshStatus(true); }).catch(fail),
  };
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
