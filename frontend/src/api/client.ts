import { demoStore } from './demo-store';
import { API_BASE, IS_DEMO_MODE, LIVE_DEMO_AUTH } from '@/lib/env';
import { getActiveLivePersona } from '@/lib/live-personas';
import type {
  AdminNgoDetail,
  AdminOverview,
  AdminReportRow,
  AdminUserRow,
  NgoVerificationOverview,
  ApiClient,
  CreateAllocationsPayload,
  CreateDonationPayload,
  CustodyCheckpointPayload,
  DistributionReportPayload,
  EmailOtpRequestResponse,
  EmailOtpVerifyPayload,
  EmailOtpVerifyResult,
  HandoverVerifyPayload,
  MatchExplainResult,
  NgoApplicationPayload,
  OpsSummaryResult,
  ReceiptPayload,
  RegisterNgoDocumentPayload,
  SignedDownloadResponse,
  SignedUploadRequest,
  SignedUploadResponse,
  UpdateCapacityPayload,
} from '@/types/api';
import type {
  AppNotification,
  AuditLogEntry,
  Donation,
  UserProfile,
  UserRole,
} from '@/types/domain';
import {
  toAdminException,
  toAdminNgoDetail,
  toAdminOverview,
  toAdminReportRow,
  toAdminUserRow,
  toAiIntakeDraft,
  toAllocation,
  toAuditLogEntry,
  toBackendAllocationSplits,
  toCapacityUpdateRequest,
  toCollectorAllocation,
  toCreateDonationRequest,
  toDispositionForReport,
  toDonation,
  toLocationCreateRequest,
  toMatchExplain,
  toNgoApplicationRequest,
  toNotification,
  toOpsSummary,
  toPickupLocation,
  toRecipientCandidate,
  toRecipientFromNgo,
  toUserProfile,
} from './adapters';
import type {
  BackendAiIntake,
  BackendAiMatchExplanation,
  BackendAiOpsSummary,
  BackendAllocationGroup,
  BackendAuditLog,
  BackendCollectorGroup,
  BackendDonation,
  BackendLocation,
  BackendMatchingResponse,
  BackendNgoProfile,
  BackendNotification,
  BackendSignedUpload,
} from './adapters/backend-types';
import { getSession } from '@/lib/auth';

export { IS_DEMO_MODE };

export class ApiRequestError extends Error {
  status: number;
  code: string;
  requestId?: string;
  details?: Record<string, unknown>;

  constructor(
    message: string,
    options: {
      status: number;
      code: string;
      requestId?: string;
      details?: Record<string, unknown>;
    }
  ) {
    super(message);
    this.name = 'ApiRequestError';
    this.status = options.status;
    this.code = options.code;
    this.requestId = options.requestId;
    this.details = options.details;
  }
}

const ACTIONABLE_ERROR_MESSAGES: Record<string, string> = {
  AUTH_REQUIRED: 'Sign in again to continue.',
  FORBIDDEN: 'You do not have permission for this action.',
  IDEMPOTENCY_CONFLICT:
    'This request was already sent with different details. Refresh and try again.',
  NGO_CAPACITY_STALE: 'Recipient capacity is out of date. Refresh capacity before sending offers.',
  NGO_CAPACITY_EXCEEDED:
    'The recipient does not have enough intake capacity. Reduce the quantity or refresh capacity.',
  DONATION_EXPIRED: 'This donation is past its safe pickup window. Update the batch or close it.',
  DISTRIBUTION_EXCEEDS_RECEIVED:
    'Reported quantity cannot exceed the confirmed received quantity.',
  AI_PROVIDER_UNAVAILABLE: 'AI assistance is unavailable right now. Continue with the manual form.',
  RATE_LIMITED: 'Too many requests. Wait a moment and try again.',
  OFFER_EXPIRED: 'This offer has expired. Ask the donor to send a new offer.',
  INVALID_HANDOVER_PIN: 'The handover PIN is not correct.',
  INVALID_CUSTODY_STAGE_PROGRESSION:
    'Custody stage cannot move backwards. Record the next stage in order.',
  PROMPT_INJECTION_DETECTED:
    'The text contains blocked instruction patterns. Remove them and try again.',
};

export function getActionableErrorMessage(code: string, fallback: string): string {
  return ACTIONABLE_ERROR_MESSAGES[code] ?? fallback;
}

function getAccessToken(): string | null {
  try {
    return window.localStorage.getItem('rf-supabase-access-token');
  } catch {
    return null;
  }
}

function buildAuthHeaders(includeJson: boolean): Record<string, string> {
  const headers: Record<string, string> = {};
  if (includeJson) headers['Content-Type'] = 'application/json';

  if (IS_DEMO_MODE) {
    const persona = demoStore.getActivePersona();
    headers['X-Demo-Role'] = persona.role;
    headers['X-Demo-User-Id'] = persona.id;
  } else if (LIVE_DEMO_AUTH) {
    const persona = getActiveLivePersona();
    headers['X-Demo-User-Id'] = persona.id;
  } else {
    const token = getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  return headers;
}

function createIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `rf-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

async function httpJson<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method ?? 'GET').toUpperCase();
  const headers: Record<string, string> = {
    ...buildAuthHeaders(true),
    ...(init?.headers as Record<string, string> | undefined),
  };

  if (!['GET', 'HEAD'].includes(method) && !headers['Idempotency-Key']) {
    headers['Idempotency-Key'] = createIdempotencyKey();
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, method, headers });

  if (!res.ok) {
    let code = 'REQUEST_FAILED';
    let message = `Request failed (${res.status})`;
    let requestId: string | undefined;
    let details: Record<string, unknown> | undefined;
    try {
      const body = (await res.json()) as {
        error?: {
          code?: string;
          message?: string;
          request_id?: string;
          details?: Record<string, unknown>;
        };
      };
      if (body?.error) {
        code = body.error.code ?? code;
        message = body.error.message ?? message;
        requestId = body.error.request_id;
        details = body.error.details;
      }
    } catch {
      // ignore json parse failure
    }
    throw new ApiRequestError(getActionableErrorMessage(code, message), {
      status: res.status,
      code,
      requestId,
      details,
    });
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export interface LiveEvent {
  type: string;
  data: unknown;
}

/** Fetch-based SSE subscription so auth and demo headers are sent with the request. */
export async function subscribeToEvents(
  onEvent: (event: LiveEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE}/events/stream`, {
    method: 'GET',
    headers: { ...buildAuthHeaders(false), Accept: 'text/event-stream' },
    signal,
  });

  if (!res.ok || !res.body) {
    throw new ApiRequestError(`Live updates failed (${res.status})`, {
      status: res.status,
      code: 'STREAM_UNAVAILABLE',
    });
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split('\n\n');
    buffer = chunks.pop() ?? '';

    for (const chunk of chunks) {
      let type = 'message';
      const dataLines: string[] = [];
      for (const line of chunk.split('\n')) {
        if (line.startsWith('event:')) type = line.slice(6).trim();
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
      }
      if (dataLines.length === 0) continue;
      const raw = dataLines.join('\n');
      let data: unknown = raw;
      try {
        data = JSON.parse(raw);
      } catch {
        // keep raw text payload
      }
      onEvent({ type, data });
    }
  }
}

/** Step 2 of the signed upload flow: PUT the file bytes to the signed URL. */
export async function uploadFileToSignedUrl(
  uploadUrl: string,
  file: File,
  contentType: string
): Promise<void> {
  const res = await fetch(uploadUrl, {
    method: 'PUT',
    headers: { 'Content-Type': contentType },
    body: file,
  });
  if (!res.ok) {
    throw new ApiRequestError(`File upload failed (${res.status})`, {
      status: res.status,
      code: 'UPLOAD_FAILED',
    });
  }
}

const delay = (ms = 120) => new Promise((r) => setTimeout(r, ms));

interface PendingUpload {
  storage_path: string;
  mime_type: string;
  size_bytes: number;
}
const pendingUploads = new Map<string, PendingUpload>();

function currentRole(): UserRole {
  const session = getSession();
  if (!session) return 'DONOR';
  return session.role === 'NGO' ? 'NGO_MEMBER' : session.role;
}

async function fetchLiveDonation(donationId: string): Promise<Donation> {
  const raw = await httpJson<BackendDonation>(`/donations/${donationId}`);
  return toDonation(raw);
}

export const apiClient: ApiClient = {
  async requestEmailOtp(email: string): Promise<EmailOtpRequestResponse> {
    if (!IS_DEMO_MODE) {
      return httpJson<EmailOtpRequestResponse>('/auth/otp/request', {
        method: 'POST',
        body: JSON.stringify({ email }),
      });
    }
    await delay(60);
    return demoStore.requestEmailOtp(email);
  },
  async verifyEmailOtp(payload: EmailOtpVerifyPayload): Promise<EmailOtpVerifyResult> {
    if (!IS_DEMO_MODE) {
      return httpJson<EmailOtpVerifyResult>('/auth/otp/verify', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    }
    await delay(60);
    return demoStore.verifyEmailOtp(payload);
  },
  async bootstrapProfile(payload: {
    display_name: string;
    role: 'DONOR' | 'NGO_MEMBER';
    phone?: string;
  }): Promise<UserProfile> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<import('./adapters/backend-types').BackendMe>('/auth/bootstrap', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      return toUserProfile(raw);
    }
    await delay(40);
    return demoStore.bootstrapProfile();
  },
  async getMe(): Promise<UserProfile> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<import('./adapters/backend-types').BackendMe>('/me');
      return toUserProfile(raw);
    }
    await delay(40);
    return demoStore.getActivePersona();
  },
  async getLocations() {
    if (!IS_DEMO_MODE) {
      const rows = await httpJson<BackendLocation[]>('/locations');
      return rows.map(toPickupLocation);
    }
    await delay(50);
    return demoStore.getLocations();
  },
  async createLocation(loc) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendLocation>('/locations', {
        method: 'POST',
        body: JSON.stringify(toLocationCreateRequest(loc)),
      });
      return toPickupLocation(raw);
    }
    await delay(80);
    return demoStore.createLocation(loc);
  },
  async extractAiIntake(note) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendAiIntake>('/ai/intake-extract', {
        method: 'POST',
        body: JSON.stringify({ raw_text: note }),
      });
      return toAiIntakeDraft(raw);
    }
    await delay(260);
    return demoStore.extractAiIntake(note);
  },
  async createDonation(payload: CreateDonationPayload) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendDonation>('/donations', {
        method: 'POST',
        body: JSON.stringify(toCreateDonationRequest(payload)),
      });
      return toDonation(raw);
    }
    await delay(140);
    return demoStore.createDonation(payload);
  },
  async getDonations() {
    if (!IS_DEMO_MODE) {
      const rows = await httpJson<BackendDonation[]>('/donations?mine=true');
      return rows.map(toDonation);
    }
    await delay(60);
    return demoStore.getDonations();
  },
  async getDonation(id: string) {
    if (!IS_DEMO_MODE) return fetchLiveDonation(id);
    await delay(50);
    return demoStore.getDonation(id);
  },
  async cancelDonation(id: string, reason: string) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendDonation>(`/donations/${id}/cancel`, {
        method: 'POST',
        body: JSON.stringify({ reason_code: reason.slice(0, 60) || 'DONOR_CANCELLED', note: reason }),
      });
      return toDonation(raw);
    }
    await delay(100);
    return demoStore.cancelDonation(id, reason);
  },
  async getMatchingCandidates(donationId: string) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendMatchingResponse>(
        `/donations/${donationId}/matching-candidates`,
        {
          method: 'POST',
          body: JSON.stringify({ max_results: 20, include_ineligible: true }),
        }
      );
      return raw.candidates.map(toRecipientCandidate);
    }
    await delay(90);
    return demoStore.getMatchingCandidates(donationId);
  },
  async explainMatches(donationId: string): Promise<MatchExplainResult> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendAiMatchExplanation>('/ai/match-explain', {
        method: 'POST',
        body: JSON.stringify({ donation_id: donationId }),
      });
      return toMatchExplain(raw);
    }
    await delay(150);
    return demoStore.explainMatches(donationId);
  },
  async createAllocations(donationId: string, payload: CreateAllocationsPayload) {
    if (!IS_DEMO_MODE) {
      await httpJson<BackendAllocationGroup[]>(`/donations/${donationId}/allocations`, {
        method: 'POST',
        body: JSON.stringify(toBackendAllocationSplits(payload)),
      });
      return fetchLiveDonation(donationId);
    }
    await delay(160);
    return demoStore.createAllocations(donationId, payload);
  },
  async getMyAllocations(ngoId?: string) {
    if (!IS_DEMO_MODE) {
      const rows = await httpJson<BackendAllocationGroup[]>('/ngos/me/allocations');
      return rows.map(toAllocation);
    }
    await delay(60);
    return demoStore.getMyAllocations(ngoId);
  },
  async getMyNgo() {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendNgoProfile>('/ngos/me');
      return toRecipientFromNgo(raw);
    }
    await delay(50);
    return demoStore.getMyNgo();
  },
  async getMyVerification(): Promise<NgoVerificationOverview> {
    if (!IS_DEMO_MODE) {
      return httpJson<NgoVerificationOverview>('/ngos/me/verification');
    }
    await delay(50);
    return demoStore.getMyVerification();
  },
  async verifyCollectorHandover(token: string, payload: HandoverVerifyPayload) {
    if (!IS_DEMO_MODE) {
      const received: Record<string, number> = {};
      for (const row of payload.collected_quantities) {
        received[row.allocation_item_id] = row.quantity_collected;
      }
      const raw = await httpJson<BackendCollectorGroup>(
        `/collector/${token}/handover-verify`,
        {
          method: 'POST',
          body: JSON.stringify({
            handover_pin: payload.pin,
            temperature_c: payload.temperature_c,
            reading_source: payload.reading_source,
            packaging_condition: payload.packaging_condition,
            notes: payload.notes,
            received_quantities: received,
          }),
        }
      );
      return toCollectorAllocation(raw);
    }
    await delay(130);
    return demoStore.verifyCollectorHandover(token, payload);
  },
  async getAllocationByCollectorToken(token: string) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendCollectorGroup>(`/collector/${token}`);
      return toCollectorAllocation(raw);
    }
    await delay(60);
    return demoStore.getAllocationByCollectorToken(token);
  },
  async acceptAllocation(allocationId: string) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendAllocationGroup>(
        `/allocation-groups/${allocationId}/accept`,
        { method: 'POST', body: '{}' }
      );
      return toAllocation(raw);
    }
    await delay(120);
    return demoStore.acceptAllocation(allocationId);
  },
  async proposeAmendment(
    allocationId: string,
    items: Array<{ allocation_item_id: string; quantity: number }>
  ) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendAllocationGroup>(
        `/allocation-groups/${allocationId}/amendment-propose`,
        {
          method: 'POST',
          body: JSON.stringify({
            items: items.map((item) => ({
              allocation_id: item.allocation_item_id,
              amended_quantity: item.quantity,
            })),
          }),
        }
      );
      return toAllocation(raw);
    }
    await delay(120);
    return demoStore.proposeAmendment(allocationId, items);
  },
  async confirmAmendment(allocationId: string, approve: boolean) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendAllocationGroup>(
        `/allocation-groups/${allocationId}/amendment-confirm`,
        { method: 'POST', body: JSON.stringify({ approve }) }
      );
      return toAllocation(raw);
    }
    await delay(120);
    return demoStore.confirmAmendment(allocationId, approve);
  },
  async rejectAllocation(allocationId: string, reason: string) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendAllocationGroup>(
        `/allocation-groups/${allocationId}/reject`,
        {
          method: 'POST',
          body: JSON.stringify({ reason_code: reason.slice(0, 100) || 'NOT_ACCEPTED', note: reason }),
        }
      );
      return toAllocation(raw);
    }
    await delay(120);
    return demoStore.rejectAllocation(allocationId, reason);
  },
  async verifyHandover(allocationId: string, payload: HandoverVerifyPayload) {
    if (!IS_DEMO_MODE) {
      const received: Record<string, number> = {};
      for (const row of payload.collected_quantities) {
        received[row.allocation_item_id] = row.quantity_collected;
      }
      const raw = await httpJson<BackendAllocationGroup>(
        `/allocation-groups/${allocationId}/handover-verify`,
        {
          method: 'POST',
          body: JSON.stringify({
            handover_pin: payload.pin,
            temperature_c: payload.temperature_c,
            reading_source: payload.reading_source,
            packaging_condition: payload.packaging_condition,
            notes: payload.notes,
            received_quantities: received,
          }),
        }
      );
      return toAllocation(raw);
    }
    await delay(140);
    return demoStore.verifyHandover(allocationId, payload);
  },
  async addCustodyCheckpoint(allocationId: string, payload: CustodyCheckpointPayload) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendAllocationGroup>(
        `/allocation-groups/${allocationId}/custody-checkpoints`,
        {
          method: 'POST',
          body: JSON.stringify({
            stage: payload.stage,
            temperature_c: payload.temperature_c,
            reading_source: payload.reading_source,
            packaging_condition: payload.packaging_condition,
            transport_mode: payload.transport_mode,
            notes: payload.notes,
          }),
        }
      );
      if (payload.spoilage_detected) {
        try {
          await httpJson<BackendAllocationGroup>(`/allocation-groups/${allocationId}/spoilage`, {
            method: 'POST',
          });
        } catch {
          // The thermal checkpoint already opened the exception. Ignore duplicate state error.
        }
        const fresh = await httpJson<BackendAllocationGroup>(
          `/allocation-groups/${allocationId}`
        );
        return toAllocation(fresh);
      }
      return toAllocation(raw);
    }
    await delay(120);
    return demoStore.addCustodyCheckpoint(allocationId, payload);
  },
  async recordReceipt(allocationId: string, payload: ReceiptPayload) {
    if (!IS_DEMO_MODE) {
      const received: Record<string, number> = {};
      for (const row of payload.received_quantities) {
        received[row.allocation_item_id] = row.quantity_received;
      }
      const raw = await httpJson<BackendAllocationGroup>(`/allocation-groups/${allocationId}/receipt`, {
        method: 'POST',
        body: JSON.stringify({
          temperature_c: payload.temperature_c,
          reading_source: payload.reading_source,
          notes: payload.discrepancy_note ?? payload.rejected_reason,
          received_quantities: received,
        }),
      });
      return toAllocation(raw);
    }
    await delay(130);
    return demoStore.recordReceipt(allocationId, payload);
  },
  async submitDistributionReport(allocationId: string, payload: DistributionReportPayload) {
    if (!IS_DEMO_MODE) {
      await httpJson<unknown>(`/allocation-groups/${allocationId}/distribution-report`, {
        method: 'POST',
        body: JSON.stringify({
          items: payload.items.map((item) => ({
            allocation_id: item.allocation_item_id,
            distributed_quantity: item.quantity_distributed,
            unaccounted_quantity: 0,
            disposition_code: toDispositionForReport(payload.remaining_disposition_code),
          })),
          distribution_location: payload.distribution_area,
          distributed_at: payload.distributed_at,
          description: payload.description,
          disposition_code: toDispositionForReport(payload.remaining_disposition_code),
          fridge_stock_in_temp_c: payload.fridge_stock_in_temp_c ?? null,
          fridge_cleared_qty: payload.fridge_cleared_qty ?? null,
          fridge_disposed_qty: payload.fridge_disposed_qty ?? null,
          evidence_file_ids: payload.evidence_file_ids ?? [],
        }),
      });
      const groupId = allocationId;
      const raw = await httpJson<BackendAllocationGroup>(`/allocation-groups/${groupId}`);
      return toAllocation(raw);
    }
    await delay(150);
    return demoStore.submitDistributionReport(allocationId, payload);
  },
  async updateRecipientCapacity(_ngoId: string, payload: UpdateCapacityPayload) {
    if (!IS_DEMO_MODE) {
      await httpJson<unknown>('/ngos/me/capacity', {
        method: 'PUT',
        body: JSON.stringify(toCapacityUpdateRequest(payload)),
      });
      const ngo = await httpJson<BackendNgoProfile>('/ngos/me');
      return toRecipientFromNgo(ngo);
    }
    await delay(120);
    return demoStore.updateRecipientCapacity(_ngoId, payload);
  },
  async submitNgoApplication(payload: NgoApplicationPayload) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendNgoProfile>('/ngos/applications', {
        method: 'POST',
        body: JSON.stringify(toNgoApplicationRequest(payload)),
      });
      return toRecipientFromNgo(raw);
    }
    await delay(150);
    return demoStore.submitNgoApplication(payload);
  },
  async getAdminOverview(): Promise<AdminOverview> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<import('./adapters/backend-types').BackendAdminOverview>(
        '/admin/overview'
      );
      return toAdminOverview(raw);
    }
    await delay(60);
    return demoStore.getAdminOverview();
  },
  async getAdminReports(): Promise<AdminReportRow[]> {
    if (!IS_DEMO_MODE) {
      const rows = await httpJson<import('./adapters/backend-types').BackendAdminReport[]>(
        '/admin/reports'
      );
      return rows.map(toAdminReportRow);
    }
    await delay(60);
    return demoStore.getAdminReports();
  },
  async getAdminUsers(): Promise<AdminUserRow[]> {
    if (!IS_DEMO_MODE) {
      const rows = await httpJson<import('./adapters/backend-types').BackendAdminUser[]>(
        '/admin/users'
      );
      return rows.map(toAdminUserRow);
    }
    await delay(60);
    return demoStore.getAdminUsers();
  },
  async getAdminRecipients() {
    if (!IS_DEMO_MODE) {
      const rows = await httpJson<BackendNgoProfile[]>('/admin/ngos');
      return rows.map(toRecipientFromNgo);
    }
    await delay(60);
    return demoStore.getAdminRecipients();
  },
  async decideNgoVerification(ngoId, decision, reasonCode, notes) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendNgoProfile>(`/admin/ngos/${ngoId}/decision`, {
        method: 'POST',
        body: JSON.stringify({ decision, reason_code: reasonCode, notes }),
      });
      return toRecipientFromNgo(raw);
    }
    await delay(120);
    return demoStore.decideNgoVerification(ngoId, decision, reasonCode, notes);
  },
  async getAdminExceptions() {
    if (!IS_DEMO_MODE) {
      const rows = await httpJson<import('./adapters/backend-types').BackendException[]>(
        '/admin/exceptions'
      );
      return rows.map(toAdminException);
    }
    await delay(60);
    return demoStore.getAdminExceptions();
  },
  async resolveException(exceptionId: string, notes: string) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<import('./adapters/backend-types').BackendException>(
        `/admin/exceptions/${exceptionId}/resolve`,
        {
          method: 'POST',
          body: JSON.stringify({ resolution_code: 'ADMIN_RESOLVED', resolution_notes: notes }),
        }
      );
      return toAdminException(raw);
    }
    await delay(110);
    return demoStore.resolveException(exceptionId, notes);
  },
  async triggerRecallFreeze(donationId: string, reason: string) {
    if (!IS_DEMO_MODE) {
      await httpJson<unknown>(`/admin/donations/${donationId}/recall`, {
        method: 'POST',
        body: JSON.stringify({ reason_code: 'SAFETY_RECALL', notes: reason }),
      });
      return fetchLiveDonation(donationId);
    }
    await delay(150);
    return demoStore.triggerRecallFreeze(donationId, reason);
  },
  async verifySpoiledDisposal(allocationId: string, disposition, notes: string) {
    if (!IS_DEMO_MODE) {
      await httpJson<unknown>(`/admin/allocations/${allocationId}/disposal`, {
        method: 'POST',
        body: JSON.stringify({ method: disposition, reason_code: 'SAFETY_DISPOSAL', notes }),
      });
      const raw = await httpJson<BackendAllocationGroup>(`/allocation-groups/${allocationId}`);
      return toAllocation(raw);
    }
    await delay(120);
    return demoStore.verifySpoiledDisposal(allocationId, disposition, notes);
  },
  async reviewEvidence(allocationId: string, status, notes: string) {
    if (!IS_DEMO_MODE) {
      await httpJson<unknown>(`/admin/allocations/${allocationId}/evidence-review`, {
        method: 'POST',
        body: JSON.stringify({ decision: status, notes }),
      });
      const raw = await httpJson<BackendAllocationGroup>(`/allocation-groups/${allocationId}`);
      return toAllocation(raw);
    }
    await delay(120);
    return demoStore.reviewEvidence(allocationId, status, notes);
  },
  async approveSafetyReview(donationId: string, approve: boolean, reason: string) {
    if (!IS_DEMO_MODE) {
      await httpJson<unknown>(`/admin/donations/${donationId}/safety-review`, {
        method: 'POST',
        body: JSON.stringify({
          decision: approve ? 'MATCHABLE' : 'REJECTED_SAFETY',
          reason_code: 'ADMIN_SAFETY_REVIEW',
          notes: reason,
        }),
      });
      return fetchLiveDonation(donationId);
    }
    await delay(120);
    return demoStore.approveSafetyReview(donationId, approve, reason);
  },
  async getOpsSummary(): Promise<OpsSummaryResult> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendAiOpsSummary>('/ai/ops-summary', {
        method: 'POST',
        body: '{}',
      });
      return toOpsSummary(raw);
    }
    await delay(140);
    return demoStore.getOpsSummary();
  },
  async getAuditLogs(): Promise<AuditLogEntry[]> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<{ items: BackendAuditLog[] }>('/admin/audit-logs?limit=200');
      return raw.items.map(toAuditLogEntry);
    }
    await delay(60);
    return demoStore.getAuditLogs();
  },
  async getDonationAuditLogs(donationId: string): Promise<AuditLogEntry[]> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<{ items: BackendAuditLog[] }>(
        `/donations/${donationId}/audit-logs?limit=200`
      );
      return raw.items.map(toAuditLogEntry);
    }
    await delay(50);
    return demoStore.getDonationAuditLogs(donationId);
  },
  async getNotifications(): Promise<AppNotification[]> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendNotification[]>('/notifications');
      const role = currentRole();
      return raw.map((n) => toNotification(n, role));
    }
    await delay(50);
    return demoStore.getNotifications();
  },
  async markNotificationRead(id: string) {
    if (!IS_DEMO_MODE) {
      await httpJson<BackendNotification>(`/notifications/${id}/read`, { method: 'PATCH' });
      return;
    }
    await delay(40);
    return demoStore.markNotificationRead(id);
  },
  async runNgoDocReview(ngoId: string) {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<{ ngo_id: string; extraction_status: string }>(
        '/ai/ngo-doc-review',
        { method: 'POST', body: JSON.stringify({ ngo_id: ngoId }) }
      );
      return {
        ngo_id: raw.ngo_id,
        extraction_status: raw.extraction_status as
          | 'PENDING'
          | 'PROCESSING'
          | 'COMPLETED'
          | 'FAILED',
      };
    }
    await delay(120);
    return demoStore.runNgoDocReview(ngoId);
  },
  async getAdminNgo(ngoId: string): Promise<AdminNgoDetail> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<import('./adapters/backend-types').BackendAdminNgoDetail>(
        `/admin/ngos/${ngoId}`
      );
      return toAdminNgoDetail(raw);
    }
    await delay(60);
    return demoStore.getAdminNgo(ngoId);
  },
  async requestSignedUpload(payload: SignedUploadRequest): Promise<SignedUploadResponse> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<BackendSignedUpload>('/uploads/signed-url', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      pendingUploads.set(raw.file_id, {
        storage_path: raw.storage_path,
        mime_type: payload.content_type,
        size_bytes: payload.size_bytes,
      });
      return {
        file_id: raw.file_id,
        upload_url: raw.upload_url,
        expires_in_seconds: raw.expires_in,
      };
    }
    await delay(80);
    return demoStore.requestSignedUpload(payload);
  },
  async getFileDownloadUrl(fileId: string): Promise<SignedDownloadResponse> {
    if (!IS_DEMO_MODE) {
      const raw = await httpJson<{ download_url: string; expires_in: number }>(
        `/files/${fileId}/download-url`
      );
      return {
        file_id: fileId,
        download_url: raw.download_url,
        expires_in_seconds: raw.expires_in,
      };
    }
    await delay(60);
    return demoStore.getFileDownloadUrl(fileId);
  },
  async registerNgoDocument(ngoId: string, payload: RegisterNgoDocumentPayload) {
    if (!IS_DEMO_MODE) {
      const upload = pendingUploads.get(payload.file_id);
      await httpJson<{ id: string; extraction_status: string }>(`/ngos/${ngoId}/documents`, {
        method: 'POST',
        body: JSON.stringify({
          document_type: payload.doc_type.toUpperCase(),
          storage_path: upload?.storage_path ?? `${payload.file_id}`,
          mime_type: upload?.mime_type ?? 'application/pdf',
          size_bytes: upload?.size_bytes ?? 1,
        }),
      });
      const ngo = await httpJson<BackendNgoProfile>('/ngos/me');
      return toRecipientFromNgo(ngo);
    }
    await delay(90);
    return demoStore.registerNgoDocument(ngoId, payload);
  },
  async resetDemoState() {
    if (!IS_DEMO_MODE) return;
    demoStore.reset();
  },
};
