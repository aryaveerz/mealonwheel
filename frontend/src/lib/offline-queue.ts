export interface QueuedOfflineEvent {
  id: string;
  allocationId: string;
  kind: 'HANDOVER_VERIFY' | 'CUSTODY_CHECKPOINT' | 'RECEIPT' | 'DISTRIBUTION_REPORT';
  payload: unknown;
  queuedAt: string;
  summary: string;
}

const OFFLINE_QUEUE_KEY = 'rf_offline_queue_v1';

export function getOfflineQueue(): QueuedOfflineEvent[] {
  try {
    const raw = localStorage.getItem(OFFLINE_QUEUE_KEY);
    if (!raw) return [];
    return JSON.parse(raw) as QueuedOfflineEvent[];
  } catch {
    return [];
  }
}

export function enqueueOfflineEvent(
  event: Omit<QueuedOfflineEvent, 'id' | 'queuedAt'>
): QueuedOfflineEvent {
  const queue = getOfflineQueue();
  const next: QueuedOfflineEvent = {
    ...event,
    id: `offline_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
    queuedAt: new Date().toISOString(),
  };
  queue.push(next);
  localStorage.setItem(OFFLINE_QUEUE_KEY, JSON.stringify(queue));
  return next;
}

export function removeOfflineEvent(id: string): void {
  const queue = getOfflineQueue().filter((item) => item.id !== id);
  localStorage.setItem(OFFLINE_QUEUE_KEY, JSON.stringify(queue));
}

export function clearOfflineQueue(): void {
  localStorage.removeItem(OFFLINE_QUEUE_KEY);
}
