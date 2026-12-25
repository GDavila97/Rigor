import type { BrowserOptions } from '@sentry/react';

import { stripContent } from './stripContent';

/** Sentry is loaded only when a DSN is configured. */
export async function startMonitoring(
  dsn: string | undefined,
  overrides: Pick<BrowserOptions, 'transport'> = {},
): Promise<boolean> {
  if (!dsn) return false;

  const { init, globalHandlersIntegration } = await import('@sentry/react');
  init({
    dsn,
    // Default integrations record clicks, URLs and console output.
    defaultIntegrations: false,
    integrations: [globalHandlersIntegration()],
    maxBreadcrumbs: 0,
    beforeSend: stripContent,
    beforeSendLog: () => null,
    beforeSendMetric: () => null,
    ...overrides,
  });
  return true;
}
