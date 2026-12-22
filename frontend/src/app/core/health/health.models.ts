/** Mirrors the backend's /health/ready response. */
export type DependencyState = 'up' | 'down';

export interface DependencyCheck {
  status: DependencyState;
  latency_ms?: number;
  message?: string;
}

export interface ReadinessResponse {
  status: 'ready' | 'not_ready';
  checks: {
    database: DependencyCheck;
    runner: DependencyCheck;
  };
}
