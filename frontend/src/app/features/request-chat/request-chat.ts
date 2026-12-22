import {
  afterNextRender,
  afterRenderEffect,
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  type ElementRef,
  inject,
  input,
  linkedSignal,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import type { Subscription } from 'rxjs';

import { type ApiError, toApiError } from '../../core/api/api-error';
import type { ChatMessage } from '../../core/chat/chat.models';
import { ChatService } from '../../core/chat/chat.service';
import { ErrorMessage } from '../../shared/ui/error-message/error-message';
import { Icon } from '../../shared/ui/icon/icon';
import { LoadingIndicator } from '../../shared/ui/loading-indicator/loading-indicator';
import { Markdown } from '../../shared/ui/markdown/markdown';

/** Questions offered before the first one is asked. */
export const SUGGESTED_QUESTIONS = [
  'What does this API do?',
  'Which fields are required?',
  'How do I authenticate?',
  'Show an example request with curl',
  'Why could this return 401 or 400?',
];

/** Matches the backend's limit. */
const MAX_QUESTION_LENGTH = 4000;

/** The question being answered, or the last one that got no answer. */
interface PendingTurn {
  question: string;
  answer: string;
  error: ApiError | null;
}

/** A side panel to chat about one request, using only what its collection documents. */
@Component({
  selector: 'app-request-chat',
  imports: [ErrorMessage, Icon, LoadingIndicator, Markdown],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './request-chat.html',
  styleUrl: './request-chat.scss',
  host: {
    role: 'complementary',
    'aria-labelledby': 'chat-title',
    '(keydown.escape)': 'closed.emit()',
  },
})
export class RequestChat {
  readonly collectionId = input.required<string>();
  readonly requestId = input.required<string>();
  readonly requestName = input.required<string>();
  readonly closed = output();

  private readonly chat = inject(ChatService);
  private readonly scroller = viewChild.required<ElementRef<HTMLElement>>('scroller');
  private readonly questionInput = viewChild.required<ElementRef<HTMLTextAreaElement>>('question');

  private readonly ids = computed(() => ({
    collectionId: this.collectionId(),
    requestId: this.requestId(),
  }));

  protected readonly history = rxResource({
    params: () => this.ids(),
    stream: ({ params }) => this.chat.history(params.collectionId, params.requestId),
  });
  protected readonly historyError = computed(() => {
    const error = this.history.error();
    return error ? toApiError(error) : undefined;
  });

  /** The saved conversation, plus the turns answered since it was loaded. */
  protected readonly messages = linkedSignal<ChatMessage[]>(() =>
    this.history.hasValue() ? this.history.value().messages : [],
  );
  protected readonly pending = linkedSignal<unknown, PendingTurn | null>({
    source: this.ids,
    computation: () => null,
  });
  protected readonly draft = linkedSignal({ source: this.ids, computation: () => '' });
  protected readonly confirmingClear = linkedSignal({ source: this.ids, computation: () => false });
  protected readonly clearError = signal<ApiError | null>(null);

  /** A question is waiting for its answer (rather than showing its error). */
  protected readonly answering = computed(() => this.pending()?.error === null);
  protected readonly canSend = computed(() => this.draft().trim().length > 0 && !this.answering());

  protected readonly suggestions = SUGGESTED_QUESTIONS;
  protected readonly maxLength = MAX_QUESTION_LENGTH;

  private answer: Subscription | null = null;

  constructor() {
    // Moving to another request, or closing the panel, stops the answer being streamed.
    effect((onCleanup) => {
      this.ids();
      onCleanup(() => {
        this.stopAnswer();
      });
    });

    // Keeps the newest message in view as messages arrive and the answer grows.
    afterRenderEffect(() => {
      this.messages();
      this.pending();
      const element = this.scroller().nativeElement;
      element.scrollTop = element.scrollHeight;
    });

    afterNextRender(() => {
      this.questionInput().nativeElement.focus();
    });
  }

  protected send(question: string = this.draft()): void {
    const text = question.trim();
    if (text === '' || this.answering()) return;
    this.draft.set('');
    this.ask(text);
  }

  protected retry(): void {
    const pending = this.pending();
    if (pending) this.ask(pending.question);
  }

  /** Enter sends; Shift+Enter starts a new line. */
  protected onKeydown(event: KeyboardEvent): void {
    if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    this.send();
  }

  protected onInput(event: Event): void {
    this.draft.set((event.target as HTMLTextAreaElement).value);
  }

  protected clear(): void {
    const { collectionId, requestId } = this.ids();
    this.clearError.set(null);
    this.chat.clear(collectionId, requestId).subscribe({
      next: () => {
        this.confirmingClear.set(false);
        this.messages.set([]);
        this.pending.set(null);
      },
      error: (error: unknown) => {
        this.clearError.set(toApiError(error));
      },
    });
  }

  private ask(question: string): void {
    this.stopAnswer();
    const { collectionId, requestId } = this.ids();
    this.pending.set({ question, answer: '', error: null });
    this.answer = this.chat.ask(collectionId, requestId, question).subscribe((event) => {
      switch (event.type) {
        case 'token':
          this.pending.update((turn) => turn && { ...turn, answer: turn.answer + event.text });
          break;
        case 'done':
          this.messages.update((messages) => [...messages, event.question, event.answer]);
          this.pending.set(null);
          break;
        case 'error':
          this.pending.update((turn) => turn && { ...turn, answer: '', error: event.error });
          break;
      }
    });
  }

  private stopAnswer(): void {
    this.answer?.unsubscribe();
    this.answer = null;
  }
}
