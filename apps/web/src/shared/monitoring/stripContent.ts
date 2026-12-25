import type { ErrorEvent, Exception } from '@sentry/react';

/** Keeps only where an error happened, never what was being processed. */
export function stripContent(event: ErrorEvent): ErrorEvent {
  return {
    type: undefined,
    ...pick(event, ['event_id', 'timestamp', 'level', 'platform', 'release', 'environment']),
    exception: { values: (event.exception?.values ?? []).map(stripException) },
  };
}

function stripException({ type, stacktrace }: Exception): Exception {
  const frames = (stacktrace?.frames ?? []).map((frame) =>
    pick(frame, ['filename', 'function', 'module', 'lineno', 'colno', 'in_app']),
  );
  return { ...(type && { type }), stacktrace: { frames } };
}

function pick<T extends object, K extends keyof T>(source: T, keys: K[]): Pick<T, K> {
  return Object.fromEntries(
    keys.filter((key) => key in source).map((key) => [key, source[key]]),
  ) as Pick<T, K>;
}
