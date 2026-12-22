// `ng serve`: the FastAPI backend runs separately on port 8000 and allows this origin via CORS.
export const environment = {
  apiBaseUrl: 'http://localhost:8000/api/v1',
  // Keep in step with the backend's MAX_UPLOAD_SIZE_MB. The backend enforces the limit; this
  // only lets the page refuse a too-large file before uploading it.
  maxUploadSizeMb: 50,
};
