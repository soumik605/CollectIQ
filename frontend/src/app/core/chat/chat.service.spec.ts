import { HttpEventType, provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { API_BASE_URL } from '../api/api-config';
import type { ChatEvent, ChatMessage } from './chat.models';
import { ChatService, EventReader } from './chat.service';

const URL = 'http://api.test/api/v1/collections/c-1/requests/r-1/chat';

const question: ChatMessage = {
  id: 'm-1',
  role: 'user',
  content: 'Hi?',
  model: null,
  created_at: '2026-12-23T10:00:00Z',
};
const answer: ChatMessage = { ...question, id: 'm-2', role: 'assistant', content: 'Hello.' };

function sse(event: string, data: unknown): string {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
}

describe('EventReader', () => {
  it('reads each complete event once as the text grows', () => {
    const reader = new EventReader();
    const first = sse('token', { text: 'Hel' });
    const second = sse('token', { text: 'lo.' });

    expect(reader.read(first + second.slice(0, 10))).toEqual([{ type: 'token', text: 'Hel' }]);
    expect(reader.read(first + second)).toEqual([{ type: 'token', text: 'lo.' }]);
    expect(reader.read(first + second)).toEqual([]);
    expect(reader.finished).toBe(false);
  });

  it('turns done and error events into chat events', () => {
    const reader = new EventReader();
    const text =
      sse('done', { question, answer }) +
      sse('error', { error: { code: 'rate_limited', message: 'Busy.' } });

    expect(reader.read(text)).toEqual([
      { type: 'done', question, answer },
      { type: 'error', error: { code: 'rate_limited', message: 'Busy.' } },
    ]);
    expect(reader.finished).toBe(true);
  });
});

describe('ChatService', () => {
  let service: ChatService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: API_BASE_URL, useValue: 'http://api.test/api/v1' },
      ],
    });
    service = TestBed.inject(ChatService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  function ask(): { events: ChatEvent[]; complete: () => boolean } {
    const events: ChatEvent[] = [];
    let completed = false;
    service.ask('c-1', 'r-1', 'Hi?').subscribe({
      next: (event) => events.push(event),
      complete: () => (completed = true),
    });
    return { events, complete: () => completed };
  }

  it('loads and clears the conversation of one request', () => {
    service.history('c-1', 'r-1').subscribe();
    service.clear('c-1', 'r-1').subscribe();

    expect(http.expectOne({ method: 'GET', url: URL })).toBeTruthy();
    expect(http.expectOne({ method: 'DELETE', url: URL })).toBeTruthy();
  });

  it('streams the answer as it arrives', () => {
    const { events, complete } = ask();
    const request = http.expectOne({ method: 'POST', url: URL });
    const first = sse('token', { text: 'Hello.' });
    const body = first + sse('done', { question, answer });

    expect(request.request.body).toEqual({ message: 'Hi?' });
    request.event({ type: HttpEventType.DownloadProgress, loaded: 1, partialText: first });
    expect(events).toEqual([{ type: 'token', text: 'Hello.' }]);
    request.flush(body);

    expect(events).toEqual([
      { type: 'token', text: 'Hello.' },
      { type: 'done', question, answer },
    ]);
    expect(complete()).toBe(true);
  });

  it('reports an HTTP error as an error event', () => {
    const { events } = ask();

    http
      .expectOne(URL)
      .flush(JSON.stringify({ error: { code: 'chat_not_configured', message: 'Not set up.' } }), {
        status: 503,
        statusText: 'Service Unavailable',
      });

    expect(events).toEqual([
      { type: 'error', error: { code: 'chat_not_configured', message: 'Not set up.' } },
    ]);
  });

  it('reports an answer that ends without finishing', () => {
    const { events } = ask();

    http.expectOne(URL).flush(sse('token', { text: 'Hal' }));

    expect(events.at(-1)?.type).toBe('error');
  });
});
