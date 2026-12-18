import { useEffect } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { IS_DEMO_MODE, apiClient, subscribeToEvents } from './client';
import { demoStore } from './demo-store';
import { activateLivePersona, persistSession } from '@/lib/auth';
import { livePersonaById } from '@/lib/live-personas';

const LIVE_POLL_MS = 12000;

export const QUERY_KEYS = {
  me: ['me'] as const,
  locations: ['locations'] as const,
  donations: ['donations'] as const,
  donation: (id: string) => ['donation', id] as const,
  matches: (id: string) => ['matches', id] as const,
  matchExplain: (id: string) => ['match-explain', id] as const,
  myAllocations: (ngoId?: string) => ['my-allocations', ngoId ?? 'all'] as const,
  myNgo: ['my-ngo'] as const,
  myVerification: ['my-verification'] as const,
  collector: (token: string) => ['collector', token] as const,
  adminRecipients: ['admin-recipients'] as const,
  adminNgo: (id: string) => ['admin-ngo', id] as const,
  adminOverview: ['admin-overview'] as const,
  adminReports: ['admin-reports'] as const,
  adminUsers: ['admin-users'] as const,
  adminExceptions: ['admin-exceptions'] as const,
  opsSummary: ['ops-summary'] as const,
  auditLogs: ['audit-logs'] as const,
  donationAuditLogs: (id: string) => ['donation-audit-logs', id] as const,
  notifications: ['notifications'] as const,
};

/**
 * Live updates over fetch-based SSE (GET /api/v1/events/stream).
 * Query hooks also poll every 12s as a fallback when the stream is down.
 * Demo mode uses the local store, so no stream is opened.
 */
export function useLiveEvents() {
  const qc = useQueryClient();

  useEffect(() => {
    if (IS_DEMO_MODE) return;

    let stopped = false;
    let retryTimer: number | undefined;
    let controller: AbortController | null = null;

    const invalidate = () => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.donations });
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.notifications });
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.adminExceptions });
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.adminRecipients });
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.opsSummary });
      void qc.invalidateQueries({ queryKey: ['my-allocations'] });
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.myNgo });
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.myVerification });
      void qc.invalidateQueries({ queryKey: ['donation'] });
    };

    const connect = async () => {
      if (stopped) return;
      controller = new AbortController();
      try {
        await subscribeToEvents(() => invalidate(), controller.signal);
      } catch {
        // Stream failed or closed. Polling fallback stays active; retry shortly.
      }
      if (!stopped) {
        retryTimer = window.setTimeout(() => {
          void connect();
        }, LIVE_POLL_MS);
      }
    };

    void connect();

    return () => {
      stopped = true;
      controller?.abort();
      if (retryTimer) window.clearTimeout(retryTimer);
    };
  }, [qc]);
}

export function useMe() {
  return useQuery({
    queryKey: QUERY_KEYS.me,
    queryFn: () => apiClient.getMe(),
  });
}

export function useSwitchDemoPersona() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (personaId: string) => {
      if (IS_DEMO_MODE) {
        const profile = demoStore.switchPersona(personaId);
        persistSession({
          name: profile.display_name,
          email: profile.email,
          role:
            profile.role === 'ADMIN' ? 'ADMIN' : profile.role === 'NGO_MEMBER' ? 'NGO' : 'DONOR',
        });
        return profile;
      }
      const persona = livePersonaById(personaId);
      if (!persona) throw new Error('Unknown demo persona.');
      activateLivePersona(persona.id, persona);
      return apiClient.getMe();
    },
    onSuccess: () => {
      qc.invalidateQueries();
    },
  });
}

export function useResetDemoState() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiClient.resetDemoState(),
    onSuccess: () => {
      qc.invalidateQueries();
    },
  });
}

export function useLocations() {
  return useQuery({
    queryKey: QUERY_KEYS.locations,
    queryFn: () => apiClient.getLocations(),
  });
}

export function useDonations() {
  return useQuery({
    queryKey: QUERY_KEYS.donations,
    queryFn: () => apiClient.getDonations(),
    refetchInterval: IS_DEMO_MODE ? false : LIVE_POLL_MS,
  });
}

export function useDonation(id: string) {
  return useQuery({
    queryKey: QUERY_KEYS.donation(id),
    queryFn: () => apiClient.getDonation(id),
    enabled: Boolean(id),
  });
}

export function useMatchingCandidates(donationId: string) {
  return useQuery({
    queryKey: QUERY_KEYS.matches(donationId),
    queryFn: () => apiClient.getMatchingCandidates(donationId),
    enabled: Boolean(donationId),
  });
}

export function useMatchExplain(donationId: string, enabled: boolean) {
  return useQuery({
    queryKey: QUERY_KEYS.matchExplain(donationId),
    queryFn: () => apiClient.explainMatches(donationId),
    enabled: Boolean(donationId) && enabled,
  });
}

export function useMyAllocations(ngoId?: string) {
  return useQuery({
    queryKey: QUERY_KEYS.myAllocations(ngoId),
    queryFn: () => apiClient.getMyAllocations(ngoId),
    refetchInterval: IS_DEMO_MODE ? false : LIVE_POLL_MS,
  });
}

export function useMyNgo() {
  return useQuery({
    queryKey: QUERY_KEYS.myNgo,
    queryFn: () => apiClient.getMyNgo(),
  });
}

export function useMyVerification() {
  return useQuery({
    queryKey: QUERY_KEYS.myVerification,
    queryFn: () => apiClient.getMyVerification(),
  });
}

export function useAdminOverview() {
  return useQuery({
    queryKey: QUERY_KEYS.adminOverview,
    queryFn: () => apiClient.getAdminOverview(),
    refetchInterval: IS_DEMO_MODE ? false : LIVE_POLL_MS,
  });
}

export function useAdminNgo(ngoId: string) {
  return useQuery({
    queryKey: QUERY_KEYS.adminNgo(ngoId),
    queryFn: () => apiClient.getAdminNgo(ngoId),
    enabled: Boolean(ngoId),
  });
}

export function useAdminReports() {
  return useQuery({
    queryKey: QUERY_KEYS.adminReports,
    queryFn: () => apiClient.getAdminReports(),
    refetchInterval: IS_DEMO_MODE ? false : LIVE_POLL_MS,
  });
}

export function useAdminUsers() {
  return useQuery({
    queryKey: QUERY_KEYS.adminUsers,
    queryFn: () => apiClient.getAdminUsers(),
  });
}

export function useAdminRecipients() {
  return useQuery({
    queryKey: QUERY_KEYS.adminRecipients,
    queryFn: () => apiClient.getAdminRecipients(),
    refetchInterval: IS_DEMO_MODE ? false : LIVE_POLL_MS,
  });
}

export function useAdminExceptions() {
  return useQuery({
    queryKey: QUERY_KEYS.adminExceptions,
    queryFn: () => apiClient.getAdminExceptions(),
    refetchInterval: IS_DEMO_MODE ? false : LIVE_POLL_MS,
  });
}

export function useOpsSummary() {
  return useQuery({
    queryKey: QUERY_KEYS.opsSummary,
    queryFn: () => apiClient.getOpsSummary(),
  });
}

export function useAuditLogs() {
  return useQuery({
    queryKey: QUERY_KEYS.auditLogs,
    queryFn: () => apiClient.getAuditLogs(),
  });
}

export function useDonationAuditLogs(donationId: string) {
  return useQuery({
    queryKey: QUERY_KEYS.donationAuditLogs(donationId),
    queryFn: () => apiClient.getDonationAuditLogs(donationId),
    enabled: Boolean(donationId),
  });
}

export function useNotifications() {
  return useQuery({
    queryKey: QUERY_KEYS.notifications,
    queryFn: () => apiClient.getNotifications(),
    refetchInterval: IS_DEMO_MODE ? false : LIVE_POLL_MS,
  });
}
