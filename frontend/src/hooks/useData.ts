import { useCallback, useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAssistant } from '../context/AssistantContext';

/** Fetch a resource, with loading/error state, refreshed when the assistant changes data. */
export function useData<T>(path: string) {
  const { revision } = useAssistant();
  const [data, setData] = useState<T>();
  const [error, setError] = useState('');
  const reload = useCallback(
    () => api<T>(path).then((d) => { setData(d); setError(''); }).catch((e) => setError(e.message)),
    [path],
  );
  useEffect(() => { reload(); }, [reload, revision]);
  return { data, error, reload, loading: !data && !error };
}
