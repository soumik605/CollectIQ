export interface Liveness {
  status: 'ok';
  service: 'runner';
  uptime_seconds: number;
}

/** The runner process is up. It checks nothing else. */
export function getLiveness(): Liveness {
  return { status: 'ok', service: 'runner', uptime_seconds: Math.round(process.uptime()) };
}
