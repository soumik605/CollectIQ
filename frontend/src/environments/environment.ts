// Production build: the API is expected behind the same origin (set up in Milestone 8).
export const environment = {
  apiBaseUrl: '/api/v1',
  // Keep in step with the backend's MAX_UPLOAD_SIZE_MB. The backend enforces the limit; this
  // only lets the page refuse a too-large file before uploading it.
  maxUploadSizeMb: 50,
};
