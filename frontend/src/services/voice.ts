import { api } from './api';

export const listen = () => api('/voice/listen', 'POST');
export const stop = () => api('/voice/stop', 'POST');
