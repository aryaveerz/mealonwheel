import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
import type { ThermalRegime } from '@/types/domain';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatTimeIST(iso: string | undefined | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  }).format(d) + ' IST';
}

export function formatDateTimeIST(iso: string | undefined | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  }).format(d) + ' IST';
}

export function formatTempC(temp: number | null | undefined): string {
  if (temp === null || temp === undefined || Number.isNaN(temp)) {
    return 'UNAVAILABLE';
  }
  return `${temp.toFixed(1)}°C`;
}

export function isThermalExcursion(regime: ThermalRegime, tempC: number | null | undefined): boolean {
  if (tempC === null || tempC === undefined) return false;
  switch (regime) {
    case 'HOT_HOLDING':
      return tempC < 60;
    case 'CHILLED':
      return tempC >= 7; // FSSAI provision < 7°C fridge / <= 5°C transport
    case 'FROZEN':
      return tempC > -18;
    case 'AMBIENT':
      return false;
  }
}

export function getThermalRangeLabel(regime: ThermalRegime): string {
  switch (regime) {
    case 'HOT_HOLDING':
      return '>= 60.0°C (Transport >= 65.0°C)';
    case 'CHILLED':
      return '<= 5.0°C (Fridge < 7.0°C)';
    case 'FROZEN':
      return '<= -18.0°C';
    case 'AMBIENT':
      return 'Sealed dry ambient';
  }
}

export function minutesUntil(iso: string): number {
  const target = new Date(iso).getTime();
  if (Number.isNaN(target)) return 0;
  return Math.round((target - Date.now()) / 60000);
}
