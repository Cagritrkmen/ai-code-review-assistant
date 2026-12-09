// Client-side hints mirroring the backend defaults (MAX_CODE_CHARS,
// MAX_CODE_LINES). The server remains the source of truth and returns 413.
export const MAX_CODE_CHARS = 100_000;
export const MAX_CODE_LINES = 2_000;

/** Same line-break rule as the backend: \r\n, \r or \n. */
export function countLines(code: string): number {
  return code.split(/\r\n|\r|\n/).length;
}
