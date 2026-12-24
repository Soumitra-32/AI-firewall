import type { Rate } from '../api/schemas';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

export function formatDate(iso: string): string {
  return dateFormat.format(new Date(iso));
}

export function toPercent(rate: Rate): number {
  return (100 * rate.count) / rate.total;
}

export function formatRate(rate: Rate | null): string {
  return rate === null ? '–' : `${Math.round(toPercent(rate))}%`;
}

export function formatInterval(rate: Rate): string {
  return `${Math.round(100 * rate.low)}–${Math.round(100 * rate.high)}%`;
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`;
}
