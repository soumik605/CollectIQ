import { Injectable, signal } from '@angular/core';

/** Tells app-wide views, such as the sidebar, that the list of collections changed. */
@Injectable({ providedIn: 'root' })
export class CollectionListChanges {
  private readonly changes = signal(0);

  /** Goes up by one on every change. */
  readonly count = this.changes.asReadonly();

  notify(): void {
    this.changes.update((count) => count + 1);
  }
}
