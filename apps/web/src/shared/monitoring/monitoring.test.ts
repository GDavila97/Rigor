import * as Sentry from '@sentry/react';
import { afterEach, describe, expect, it } from 'vitest';

import { startMonitoring } from './startMonitoring';
import { stripContent } from './stripContent';

const MARK = 'DOCUMENT-TEXT-MARK';

afterEach(async () => {
  await Sentry.close();
  Sentry.getCurrentScope().setClient(undefined);
});

describe('monitoring', () => {
  it.each([undefined, ''])('stays off without a DSN (%j)', async (dsn) => {
    expect(await startMonitoring(dsn)).toBe(false);
    expect(Sentry.getClient()).toBeUndefined();
  });

  it('sends errors without any document text', async () => {
    const sent: string[] = [];
    const recordingTransport = () => ({
      send: (envelope: unknown) => {
        sent.push(JSON.stringify(envelope));
        return Promise.resolve({});
      },
      flush: () => Promise.resolve(true),
    });
    await startMonitoring('https://public@sentry.invalid/1', { transport: recordingTransport });

    Sentry.setExtra('paragraph', MARK);
    Sentry.setTag('title', MARK);
    Sentry.addBreadcrumb({ message: MARK });
    Sentry.captureException(new TypeError(MARK));
    Sentry.captureMessage(MARK);
    Sentry.logger.error(MARK);
    Sentry.metrics.count('citations', 1, { attributes: { title: MARK } });
    await Sentry.flush();

    expect(sent.some((envelope) => envelope.includes('TypeError'))).toBe(true);
    expect(sent.join()).not.toContain(MARK);
  });

  it.each([
    { type: undefined, message: MARK },
    { type: undefined, message: MARK, exception: { values: [{ value: MARK }] } },
  ])('strips events that carry no stack trace', (event) => {
    expect(JSON.stringify(stripContent(event))).not.toContain(MARK);
  });
});
