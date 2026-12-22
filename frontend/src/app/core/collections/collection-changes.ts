import { Injectable, signal } from '@angular/core';

/**
 * Tells the open collection page that its requests changed, such as when one is archived or
 * re-versioned, so it can reload its tree and counts. Provided by the collection page; views
 * inside it inject it optionally.
 */
@Injectable()
export class CollectionChanges {
  private readonly changes = signal(0);

  /** Goes up by one on every change. */
  readonly count = this.changes.asReadonly();

  notify(): void {
    this.changes.update((count) => count + 1);
  }
}
