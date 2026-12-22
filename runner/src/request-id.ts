import { randomUUID } from 'node:crypto';

export const REQUEST_ID_HEADER = 'x-request-id';

// Only accept IDs that are safe to write into logs and headers. Matches the backend's rule.
const VALID_REQUEST_ID = /^[A-Za-z0-9._-]{1,64}$/;

/** Reuse the caller's request ID (normally the backend's) when well formed, else create one. */
export function resolveRequestId(incoming: string | string[] | undefined): string {
  if (typeof incoming === 'string' && VALID_REQUEST_ID.test(incoming)) {
    return incoming;
  }
  return randomUUID().replaceAll('-', '');
}
