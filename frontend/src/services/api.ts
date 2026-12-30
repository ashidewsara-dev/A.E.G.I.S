export const token: string =
  document.querySelector<HTMLMetaElement>('meta[name="aegis-token"]')?.content ??
  import.meta.env.VITE_AEGIS_TOKEN ?? '';

export async function api<T = unknown>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: { 'X-Aegis-Token': token, ...(body ? { 'Content-Type': 'application/json' } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error('Cannot reach the A.E.G.I.S. backend.');
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    const text = Array.isArray(detail) ? detail.map((d) => d.msg).join(', ') : detail;
    throw new Error(text || `Request failed (${response.status})`);
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}
