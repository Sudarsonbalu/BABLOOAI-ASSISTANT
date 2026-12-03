/**
 * Structured logger for BABLOO's frontend voice pipeline.
 * Never logs API keys, tokens, or raw audio buffers.
 */

export type VoiceLogLevel = 'info' | 'warn' | 'error';

export function logVoiceEvent(
  event: string,
  meta?: Record<string, string | number | boolean | null | undefined>,
  level: VoiceLogLevel = 'info'
): void {
  const payload = {
    ts: new Date().toISOString(),
    event,
    ...(meta ?? {}),
  };
  if (level === 'error') {
    console.error('[BABLOO:VOICE]', payload);
  } else if (level === 'warn') {
    console.warn('[BABLOO:VOICE]', payload);
  } else {
    console.info('[BABLOO:VOICE]', payload);
  }
}
