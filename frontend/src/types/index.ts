export type AssistantState = 'STANDBY' | 'LISTENING' | 'PROCESSING' | 'THINKING' | 'SPEAKING' | 'ERROR';

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  provider?: string | null;
  error?: boolean;
  confirmationId?: string;
  notice?: string;
}

export interface Note { note_id: number; title: string; content: string; category: string; created_at: string; updated_at: string }
export interface Task { task_id: number; title: string; due_at: string | null; priority: 'low' | 'normal' | 'high'; status: 'pending' | 'completed'; updated_at: string }

export interface SystemStatus {
  cpu_percent: number; ram_percent: number; ram_used_gb: number; ram_total_gb: number;
  disk_free_gb: number; disk_used_gb: number; disk_percent: number; internet: boolean; mode: 'hybrid' | 'online' | 'local';
  openai: { ok: boolean; message: string };
  ollama: { ok: boolean; message: string; models: string[] };
  agent: { running: boolean; microphone: boolean; message: string };
}

export interface Settings {
  ai_mode: 'hybrid' | 'online' | 'local'; openai_model: string; ollama_model: string;
  tts_enabled: boolean; tts_voice: string; tts_rate: number; tts_volume: number;
  mic_device: string; stt_model: string; silence_seconds: number; max_record_seconds: number;
  history_enabled: boolean; reminders_enabled: boolean; theme: 'blue' | 'violet' | 'crimson';
  open_on_start: boolean; start_with_windows: boolean; api_key_configured: boolean;
}

export interface Clap {
  sensitivity: number; minimum_interval: number; maximum_interval: number;
  enabled: boolean; noise_filter: boolean; microphone_device: string;
}
