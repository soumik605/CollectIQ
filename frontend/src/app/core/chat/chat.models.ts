import type { ApiError } from '../api/api-error';

export type ChatRole = 'user' | 'assistant';

/** A saved message of a conversation about one request. */
export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
  /** The Gemini model that wrote an answer; null for questions. */
  model: string | null;
  created_at: string;
}

export interface ChatHistory {
  messages: ChatMessage[];
}

/** What arrives while a question is being answered. */
export type ChatEvent =
  /** The next piece of the answer. */
  | { type: 'token'; text: string }
  /** The answer is complete; both messages are saved. */
  | { type: 'done'; question: ChatMessage; answer: ChatMessage }
  /** No answer; nothing was saved, so the question can be asked again. */
  | { type: 'error'; error: ApiError };
