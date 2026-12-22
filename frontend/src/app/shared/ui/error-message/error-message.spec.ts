import { TestBed } from '@angular/core/testing';
import { describe, expect, it, vi } from 'vitest';

import { ErrorMessage } from './error-message';

describe('ErrorMessage', () => {
  function render(inputs: Record<string, unknown>) {
    const fixture = TestBed.createComponent(ErrorMessage);
    for (const [name, value] of Object.entries(inputs)) {
      fixture.componentRef.setInput(name, value);
    }
    fixture.detectChanges();
    return fixture;
  }

  it('shows the message and request ID', () => {
    const fixture = render({ message: 'Database is down.', requestId: 'req-7' });
    const text = (fixture.nativeElement as HTMLElement).textContent;

    expect(text).toContain('Something went wrong');
    expect(text).toContain('Database is down.');
    expect(text).toContain('req-7');
  });

  it('lists the details', () => {
    const fixture = render({ message: 'Invalid.', details: ['item[0]: bad', 'item[1]: worse'] });
    const items = (fixture.nativeElement as HTMLElement).querySelectorAll('.details li');

    expect(Array.from(items, (item) => item.textContent)).toEqual([
      'item[0]: bad',
      'item[1]: worse',
    ]);
  });

  it('emits retry when the button is clicked', () => {
    const fixture = render({ message: 'Failed.' });
    const onRetry = vi.fn();
    fixture.componentInstance.retry.subscribe(onRetry);

    (fixture.nativeElement as HTMLElement).querySelector('button')?.click();

    expect(onRetry).toHaveBeenCalledOnce();
  });

  it('hides the retry button when retrying is not possible', () => {
    const fixture = render({ message: 'Failed.', canRetry: false });

    expect((fixture.nativeElement as HTMLElement).querySelector('button')).toBeNull();
  });
});
