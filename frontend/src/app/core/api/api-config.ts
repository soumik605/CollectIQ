import { InjectionToken } from '@angular/core';

import { environment } from '../../../environments/environment';

/** Base URL of the backend API, e.g. http://localhost:8000/api/v1. Tests can override it. */
export const API_BASE_URL = new InjectionToken<string>('API_BASE_URL', {
  factory: () => environment.apiBaseUrl,
});
