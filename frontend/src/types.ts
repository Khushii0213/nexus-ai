export type Row = Record<string, any>;
export type Screen =
  | "Chat"
  | "Projects"
  | "Agents"
  | "Knowledge"
  | "Model Lab"
  | "Voice Studio"
  | "Settings"
  | "Models"
  | "Memory"
  | "Status";
export interface Model {
  model_id?: string;
  id: string;
  name: string;
  provider: string;
  available: boolean;
  detail: string;
  context: number | null;
  location: string;
}
export interface Source {
  kind: string;
  name: string;
  text: string;
  page?: number;
  ordinal?: number;
  url?: string;
  doc?: string;
}
export interface Message {
  id: string;
  role: string;
  content: string;
  meta?: {
    sources?: Source[];
    model?: string;
    model_label?: string;
    status?: string;
    memories?: string[];
  };
}
export interface Activity {
  agent: string;
  summary: string;
  ms?: number;
}
export interface Preferences {
  model: string;
  memory: boolean;
  appearance: "dark" | "light";
  voice: string;
  language: string;
  style: string;
  allow_speech_service: boolean;
}
