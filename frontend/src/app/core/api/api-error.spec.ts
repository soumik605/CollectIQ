import { HttpErrorResponse } from '@angular/common/http';
import { describe, expect, it } from 'vitest';

import { toApiError } from './api-error';

describe('toApiError', () => {
  it('uses the message and request ID from the backend error format', () => {
    const error = new HttpErrorResponse({
      status: 404,
      error: { error: { code: 'not_found', message: 'No such API.', request_id: 'req-9' } },
    });

    expect(toApiError(error)).toEqual({ message: 'No such API.', requestId: 'req-9' });
  });

  it('explains a network failure', () => {
    const error = new HttpErrorResponse({ status: 0 });

    expect(toApiError(error).message).toContain('Cannot reach the backend');
  });

  it('falls back to the status code for unexpected bodies', () => {
    const error = new HttpErrorResponse({ status: 502, error: '<html>Bad gateway</html>' });

    expect(toApiError(error)).toEqual({ message: 'The backend responded with HTTP 502.' });
  });

  it('unwraps an HTTP error carried as the cause of another error', () => {
    const cause = new HttpErrorResponse({ status: 0 });

    expect(toApiError(new Error('wrapped', { cause })).message).toContain('Cannot reach');
  });

  it('gives a generic message for anything else', () => {
    expect(toApiError(new Error('boom')).message).toBe('Something went wrong. Please try again.');
  });
});
