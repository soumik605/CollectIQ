import { HttpClient, HttpEventType } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { catchError, concat, defer, mergeMap, type Observable, of } from 'rxjs';

import { API_BASE_URL } from '../api/api-config';
import { fromErrorBody, isErrorResponseBody, toApiError } from '../api/api-error';
import type { ChatEvent, ChatHistory, ChatMessage } from './chat.models';

const UNFINISHED: ChatEvent = {
  type: 'error',
  error: { message: 'The answer stopped before it was finished. Please try again.' },
};

/** The conversation about one request: its saved messages and streamed answers. */
@Injectable({ providedIn: 'root' })
export class ChatService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = inject(API_BASE_URL);

  history(collectionId: string, requestId: string): Observable<ChatHistory> {
    return this.http.get<ChatHistory>(this.chatUrl(collectionId, requestId));
  }

  /** Deletes the conversation; the backend answers 204 with no body. */
  clear(collectionId: string, requestId: string): Observable<null> {
    return this.http.delete<null>(this.chatUrl(collectionId, requestId));
  }

  /**
   * Asks a question. The answer arrives as `token` events and ends with `done` or `error`;
   * failures become an `error` event too, so the stream itself never fails.
   * Unsubscribing cancels the request, and with it the answer.
   */
  ask(collectionId: string, requestId: string, message: string): Observable<ChatEvent> {
    return defer(() => {
      const reader = new EventReader();
      const events = this.http
        .post(
          this.chatUrl(collectionId, requestId),
          { message },
          { observe: 'events', reportDownloadProgress: true, responseType: 'text' },
        )
        .pipe(
          mergeMap((event) => {
            // Both carry all the text received so far; the reader skips what it has seen.
            if (event.type === HttpEventType.DownloadProgress) {
              return reader.read(event.partialText ?? '');
            }
            if (event.type === HttpEventType.Response) return reader.read(event.body ?? '');
            return [];
          }),
          catchError((error: unknown) => {
            reader.finished = true;
            return of<ChatEvent>({ type: 'error', error: toApiError(error) });
          }),
        );
      // A connection that closes without `done` or `error` still ends the answer.
      return concat(
        events,
        defer(() => (reader.finished ? [] : [UNFINISHED])),
      );
    });
  }

  private chatUrl(collectionId: string, requestId: string): string {
    return (
      `${this.baseUrl}/collections/${encodeURIComponent(collectionId)}` +
      `/requests/${encodeURIComponent(requestId)}/chat`
    );
  }
}

/** Reads Server-Sent Events from text that grows as the response arrives. */
export class EventReader {
  /** True once a `done` or `error` event was read. */
  finished = false;
  private consumed = 0;

  read(text: string): ChatEvent[] {
    const events: ChatEvent[] = [];
    let end = text.indexOf('\n\n', this.consumed);
    while (end !== -1) {
      const event = parseEvent(text.slice(this.consumed, end));
      if (event) {
        events.push(event);
        if (event.type !== 'token') this.finished = true;
      }
      this.consumed = end + 2;
      end = text.indexOf('\n\n', this.consumed);
    }
    return events;
  }
}

function parseEvent(block: string): ChatEvent | null {
  let name = '';
  let data = '';
  for (const line of block.split('\n')) {
    if (line.startsWith('event: ')) name = line.slice('event: '.length);
    if (line.startsWith('data: ')) data += line.slice('data: '.length);
  }
  let payload: unknown;
  try {
    payload = JSON.parse(data);
  } catch {
    return null;
  }
  switch (name) {
    case 'token':
      return { type: 'token', text: (payload as { text: string }).text };
    case 'done': {
      const { question, answer } = payload as { question: ChatMessage; answer: ChatMessage };
      return { type: 'done', question, answer };
    }
    case 'error':
      return {
        type: 'error',
        error: isErrorResponseBody(payload)
          ? fromErrorBody(payload)
          : { message: 'Something went wrong. Please try again.' },
      };
    default:
      return null;
  }
}
