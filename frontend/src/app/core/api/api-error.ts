import { HttpErrorResponse } from '@angular/common/http';

/** An API failure reduced to what the UI shows the user. */
export interface ApiError {
  message: string;
  requestId?: string;
}

/** The backend's error response body. */
interface ErrorResponseBody {
  error: { code: string; message: string; request_id?: string };
}

function isErrorResponseBody(body: unknown): body is ErrorResponseBody {
  if (typeof body !== 'object' || body === null || !('error' in body)) return false;
  const { error } = body;
  return typeof error === 'object' && error !== null && 'message' in error;
}

export function toApiError(error: unknown): ApiError {
  // Angular resources may wrap the original error; the HTTP details are then in `cause`.
  if (error instanceof Error && error.cause instanceof HttpErrorResponse) {
    return toApiError(error.cause);
  }
  if (!(error instanceof HttpErrorResponse)) {
    return { message: 'Something went wrong. Please try again.' };
  }
  if (error.status === 0) {
    return { message: 'Cannot reach the backend. Check that it is running.' };
  }
  if (isErrorResponseBody(error.error)) {
    const { message, request_id: requestId } = error.error.error;
    return requestId ? { message, requestId } : { message };
  }
  return { message: `The backend responded with HTTP ${String(error.status)}.` };
}
