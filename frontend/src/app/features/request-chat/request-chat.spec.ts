import { TestBed } from '@angular/core/testing';
import { of, Subject } from 'rxjs';
import { describe, expect, it } from 'vitest';

import type { ChatEvent, ChatMessage } from '../../core/chat/chat.models';
import { ChatService } from '../../core/chat/chat.service';
import { RequestChat, SUGGESTED_QUESTIONS } from './request-chat';

function message(id: string, role: ChatMessage['role'], content: string): ChatMessage {
  return { id, role, content, model: null, created_at: '2026-12-23T10:00:00Z' };
}

async function open(saved: ChatMessage[] = []) {
  /** Each question asked, with the stream its answer arrives on. */
  const asked: { question: string; answer: Subject<ChatEvent> }[] = [];
  let cleared = 0;
  TestBed.configureTestingModule({
    providers: [
      {
        provide: ChatService,
        useValue: {
          history: () => of({ messages: saved }),
          ask: (_c: string, _r: string, question: string) => {
            const answer = new Subject<ChatEvent>();
            asked.push({ question, answer });
            return answer;
          },
          clear: () => {
            cleared += 1;
            return of(null);
          },
        },
      },
    ],
  });
  const fixture = TestBed.createComponent(RequestChat);
  fixture.componentRef.setInput('collectionId', 'c-1');
  fixture.componentRef.setInput('requestId', 'r-1');
  fixture.componentRef.setInput('requestName', 'Create a payment');
  await fixture.whenStable();
  const panel = fixture.nativeElement as HTMLElement;

  const messages = () =>
    Array.from(panel.querySelectorAll('.log > li'), (item) => [
      item.className.replace('message', '').trim(),
      item.textContent.trim().replace(/\s+/g, ' '),
    ]);
  const button = (label: string) => {
    const found = Array.from(panel.querySelectorAll<HTMLButtonElement>('button')).find(
      (candidate) =>
        (candidate.getAttribute('aria-label') ?? candidate.textContent.trim()) === label,
    );
    if (!found) throw new Error(`No button labelled "${label}"`);
    return found;
  };
  const click = async (label: string) => {
    button(label).click();
    await fixture.whenStable();
  };
  const textarea = () => {
    const found = panel.querySelector('textarea');
    if (!found) throw new Error('The question box is missing');
    return found;
  };
  const type = async (text: string) => {
    textarea().value = text;
    textarea().dispatchEvent(new Event('input'));
    await fixture.whenStable();
  };
  const pressEnter = async (init: KeyboardEventInit = {}) => {
    textarea().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', ...init }));
    await fixture.whenStable();
  };
  const emit = async (event: ChatEvent) => {
    asked.at(-1)?.answer.next(event);
    await fixture.whenStable();
  };
  return {
    fixture,
    panel,
    asked,
    messages,
    button,
    click,
    type,
    pressEnter,
    emit,
    cleared: () => cleared,
  };
}

describe('RequestChat', () => {
  it('offers suggested questions for a new conversation', async () => {
    const { panel, click, asked } = await open();

    const suggestions = Array.from(panel.querySelectorAll('.suggestion'), (b) =>
      b.textContent.trim(),
    );
    expect(suggestions).toEqual(SUGGESTED_QUESTIONS);
    await click('How do I authenticate?');
    expect(asked.map((turn) => turn.question)).toEqual(['How do I authenticate?']);
  });

  it('shows the saved conversation, with answers as Markdown', async () => {
    const { messages, panel } = await open([
      message('1', 'user', 'Which fields?'),
      message('2', 'assistant', 'Send **amount**.'),
    ]);

    expect(messages()).toEqual([
      ['user', 'Which fields?'],
      ['assistant', 'Send amount.'],
    ]);
    expect(panel.querySelector('.assistant strong')?.textContent).toBe('amount');
    expect(panel.querySelector('.intro')).toBeNull();
  });

  it('streams an answer, then keeps the saved messages', async () => {
    const { type, pressEnter, emit, messages, asked, button, panel } = await open();

    await type('  How do I call it?  ');
    await pressEnter();
    expect(asked.map((turn) => turn.question)).toEqual(['How do I call it?']);
    expect(panel.querySelector('.thinking')).not.toBeNull();
    expect(button('Send').disabled).toBe(true);

    await emit({ type: 'token', text: 'Send a ' });
    await emit({ type: 'token', text: 'POST.' });
    expect(messages()).toEqual([
      ['user', 'How do I call it?'],
      ['assistant', 'Send a POST.'],
    ]);

    await emit({
      type: 'done',
      question: message('q', 'user', 'How do I call it?'),
      answer: message('a', 'assistant', 'Send a POST.'),
    });
    expect(messages()).toEqual([
      ['user', 'How do I call it?'],
      ['assistant', 'Send a POST.'],
    ]);
    expect(panel.querySelector('textarea')?.value).toBe('');
  });

  it('does not send on Shift+Enter or an empty question', async () => {
    const { type, pressEnter, asked, button } = await open();

    await pressEnter();
    await type('Line one');
    await pressEnter({ shiftKey: true });

    expect(asked).toEqual([]);
    expect(button('Send').disabled).toBe(false);
  });

  it('explains a rate limit and asks the same question again on retry', async () => {
    const { type, pressEnter, emit, panel, click, asked } = await open();
    await type('Hi?');
    await pressEnter();

    await emit({ type: 'error', error: { code: 'rate_limited', message: 'Try again soon.' } });

    expect(panel.querySelector('[role="alert"] .title')?.textContent).toBe('Gemini is busy');
    await click('Try again');
    expect(asked.map((turn) => turn.question)).toEqual(['Hi?', 'Hi?']);
  });

  it('offers no retry when chat is not set up', async () => {
    const { type, pressEnter, emit, panel } = await open();
    await type('Hi?');
    await pressEnter();

    await emit({
      type: 'error',
      error: { code: 'chat_not_configured', message: 'Set GEMINI_API_KEY.' },
    });

    expect(panel.querySelector('[role="alert"]')?.textContent).toContain('Set GEMINI_API_KEY.');
    expect(panel.querySelector('[role="alert"] button')).toBeNull();
  });

  it('clears the conversation after confirming', async () => {
    const { click, messages, cleared, panel } = await open([
      message('1', 'user', 'Q'),
      message('2', 'assistant', 'A'),
    ]);

    await click('Clear conversation');
    await click('Cancel');
    expect(cleared()).toBe(0);
    await click('Clear conversation');
    await click('Delete');

    expect(cleared()).toBe(1);
    expect(messages()).toEqual([]);
    expect(panel.querySelector('.intro')).not.toBeNull();
  });

  it('stops the answer when another request is selected', async () => {
    const { fixture, type, pressEnter, asked } = await open();
    await type('Hi?');
    await pressEnter();

    fixture.componentRef.setInput('requestId', 'r-2');
    await fixture.whenStable();

    expect(asked[0].answer.observed).toBe(false);
  });

  it('closes on Escape', async () => {
    const { fixture, panel } = await open();
    let closed = 0;
    fixture.componentInstance.closed.subscribe(() => (closed += 1));

    panel.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));

    expect(closed).toBe(1);
  });
});
