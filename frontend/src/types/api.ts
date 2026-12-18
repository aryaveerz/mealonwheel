import type {
  AiIntakeDraft,
  Allocation,
  AppNotification,
  AuditLogEntry,
  CustodyStage,
  DispositionCode,
  Donation,
  EvidenceStatus,
  ExtractionStatus,
  FoodCategory,
  NgoVerificationStatus,
  OperationalException,
  PickupLocation,
  ReadingSource,
  RecipientCandidate,
  RecipientType,
  ThermalRegime,
  TransportMode,
  UnitCode,
  UserProfile,
  UserRole,
} from './domain';

export interface EmailOtpRequestResponse {
  status: 'sent';
  expires_in_seconds: number;
  resend_after_seconds: number;
}

export interface EmailOtpVerifyPayload {
  email: string;
  code: string;
}

export interface EmailOtpVerifyResult {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in?: number | null;
  expires_at?: number | null;
  user_id: string;
  email: string;
  profile_exists: boolean;
}

export interface ApiErrorBody {
  error: {
    code:
      | 'AUTH_REQUIRED'
      | 'FORBIDDEN'
      | 'FILE_ACCESS_DENIED'
      | 'NOT_FOUND'
      | 'NGO_NOT_VERIFIED'
      | 'NGO_CAPACITY_STALE'
      | 'DONATION_NOT_MATCHABLE'
      | 'DONATION_EXPIRED'
      | 'ALLOCATION_QUANTITY_EXCEEDED'
      | 'NGO_CAPACITY_EXCEEDED'
      | 'ALLOCATION_ALREADY_RESPONDED'
      | 'INVALID_STATE_TRANSITION'
      | 'IDEMPOTENCY_CONFLICT'
      | 'FOOD_CATEGORY_NOT_ACCEPTED'
      | 'NGO_MINIMUM_NOT_MET'
      | 'DISTRIBUTION_EXCEEDS_RECEIVED'
      | 'RATE_LIMITED'
      | 'AI_PROVIDER_UNAVAILABLE'
      | 'VALIDATION_ERROR';
    message: string;
    request_id: string;
    details?: Record<string, unknown>;
  };
}

export interface CreateDonationPayload {
  pickup_location_id: string;
  pickup_ready_at: string;
  pickup_deadline_at: string;
  collection_preference: TransportMode | 'NO_PREFERENCE';
  containers_provided_by: 'DONOR' | 'COLLECTOR_REQUIRED';
  donor_confirmation: boolean;
  items: Array<{
    food_name: string;
    category: FoodCategory;
    dietary_tags: string[];
    allergens: string[];
    thermal_regime: ThermalRegime;
    quantity_offered: number;
    unit_code: UnitCode;
    estimated_servings?: number | null;
    prepared_at: string;
    last_suitable_consumption_time: string;
    served_to_customers: boolean;
    contamination_status: 'NO_KNOWN_CONTAMINATION' | 'SUSPECTED' | 'UNKNOWN';
    storage_method: string;
    temp_at_submission_c: number | null;
    reading_source: ReadingSource;
    reheating_instructions?: string;
    batch_number?: string;
    fssai_license?: string;
    mfg_date?: string;
    expiry_or_best_before?: string;
    packaging_intact?: boolean;
  }>;
}

export interface CreateAllocationsPayload {
  allocations: Array<{
    ngo_id: string;
    capacity_window_id?: string;
    items: Array<{
      donation_item_id: string;
      quantity_offered: number;
      unit_code: UnitCode;
      capacity_window_id?: string;
    }>;
  }>;
  donor_confirmed: boolean;
}

export interface HandoverVerifyPayload {
  pin: string;
  temperature_c: number | null;
  reading_source: ReadingSource;
  packaging_condition: 'INTACT' | 'MINOR_DAMAGE' | 'BREACHED';
  collected_quantities: Array<{
    allocation_item_id: string;
    quantity_collected: number;
  }>;
  notes?: string;
}

export interface CustodyCheckpointPayload {
  stage: CustodyStage;
  temperature_c: number | null;
  reading_source: ReadingSource;
  packaging_condition: 'INTACT' | 'MINOR_DAMAGE' | 'BREACHED';
  transport_mode?: string;
  notes?: string;
  spoilage_detected?: boolean;
}

export interface ReceiptPayload {
  received_quantities: Array<{
    allocation_item_id: string;
    quantity_received: number;
  }>;
  temperature_c: number | null;
  reading_source: ReadingSource;
  condition_ok: boolean;
  discrepancy_note?: string;
  rejected_reason?: string;
}

export interface DistributionReportPayload {
  distributed_at: string;
  distribution_area: string;
  description: string;
  items: Array<{
    allocation_item_id: string;
    quantity_distributed: number;
  }>;
  remaining_disposition_code?: DispositionCode;
  remaining_quantity?: number;
  fridge_stock_in_temp_c?: number | null;
  fridge_cleared_qty?: number;
  fridge_disposed_qty?: number;
  evidence_file_ids?: string[];
}

export interface UpdateCapacityPayload {
  current_demand: number;
  available_intake_capacity: number;
  minimum_quantity: number;
  partial_acceptance: boolean;
  collection_availability: string;
  transport_mode: TransportMode;
  can_provide_insulated_containers: boolean;
  cold_storage: boolean;
  hot_holding: boolean;
  frozen_storage: boolean;
  reheating_available: boolean;
  food_categories_accepted: FoodCategory[];
}

export interface NgoApplicationPayload {
  recipient_type: RecipientType;
  legal_name: string;
  display_name: string;
  city: string;
  area_label: string;
  operator_name?: string;
  accessibility_notes?: string;
  temp_monitoring_capability?: 'MANUAL_PROBE' | 'DIGITAL_PROBE' | 'LOGGER' | 'NONE';
  operating_hours?: string;
  maintenance_responsibility?: string;
}

export interface MatchExplainResult {
  summary: string;
  candidate_notes: Array<{
    ngo_id: string;
    ngo_name: string;
    status: 'RECOMMENDED' | 'EXCLUDED';
    reason: string;
  }>;
  is_fallback: boolean;
}

export interface OpsSummaryResult {
  headline: string;
  critical_items: string[];
  recommended_checks: string[];
  is_fallback: boolean;
}

export interface MealOnWheelStateSnapshot {
  activePersonaId: string;
  profiles: Record<string, UserProfile>;
  locations: PickupLocation[];
  donations: Donation[];
  recipients: RecipientCandidate[];
  exceptions: OperationalException[];
  auditLogs: AuditLogEntry[];
  notifications: AppNotification[];
}

export interface NgoDocReviewResult {
  ngo_id: string;
  extraction_status: ExtractionStatus;
}

export type AdminNgoDetail = RecipientCandidate & {
  extraction_status: ExtractionStatus;
  scorecard?: VerificationScorecard;
};

export interface AdminOverview {
  total_donations: number;
  total_allocations: number;
  open_exceptions: number;
  p0_open_exceptions: number;
  pending_verifications: number;
  funnels_by_unit: Array<{
    unit_code: string;
    offered: number;
    allocated: number;
    received: number;
    distributed_reported: number;
  }>;
}

export interface AdminReportRow {
  id: string;
  allocation_id: string;
  ngo_id: string;
  distributed_quantity: number;
  unaccounted_quantity: number;
  disposition_code: string;
  distribution_location: string;
  distributed_at: string;
  review_status: EvidenceStatus;
  notes?: string;
  created_at: string;
}

export interface AdminUserRow {
  id: string;
  display_name: string;
  email: string;
  phone?: string;
  primary_role: UserRole | 'NGO_MEMBER';
  account_status: string;
  ngo_id?: string;
  created_at: string;
}

export interface SignedUploadRequest {
  bucket: 'ngo-verification' | 'distribution-evidence';
  filename: string;
  content_type: string;
  size_bytes: number;
}

export interface SignedUploadResponse {
  file_id: string;
  upload_url: string;
  expires_in_seconds?: number;
}

export interface SignedDownloadResponse {
  file_id: string;
  download_url: string;
  expires_in_seconds?: number;
}

export interface RegisterNgoDocumentPayload {
  file_id: string;
  doc_type: string;
  filename: string;
}

export type DemoActionResponse<T> = Promise<T>;

export interface VerificationRequirement {
  code: string;
  label: string;
  description: string;
  required: boolean;
  validity_required: boolean;
  accepted_mime_types: string[];
  max_size_mb: number;
}

export interface VerificationChecklistItem {
  document_type: string;
  label: string;
  required: boolean;
  uploaded: boolean;
  extraction_status: string | null;
  expired: boolean;
  expiry_date: string | null;
  injection_detected: boolean;
  document_id: string | null;
  issues: string[];
}

export interface VerificationScorecard {
  recipient_type: RecipientType;
  score: number;
  max_score: number;
  benchmark_band: 'MEETS_BENCHMARK' | 'PARTIAL' | 'INSUFFICIENT';
  benchmark_verified_score: number;
  benchmark_partial_score: number;
  missing_required_documents: string[];
  hard_fail_reasons: string[];
  checklist: VerificationChecklistItem[];
  advisory_only: boolean;
  human_decision_required: boolean;
}

export interface NgoVerificationOverview {
  ngo_id: string;
  verification_status: NgoVerificationStatus;
  requirements: {
    recipient_type: RecipientType;
    max_upload_mb: number;
    allowed_mime_types: string[];
    documents: VerificationRequirement[];
  };
  scorecard: VerificationScorecard;
  uploaded_documents: Array<{
    id: string;
    document_type: string;
    mime_type: string;
    size_bytes: number;
    extraction_status: string;
    uploaded_at: string;
  }>;
}

export interface ApiClient {
  getMe(): DemoActionResponse<UserProfile>;
  bootstrapProfile(payload: {
    display_name: string;
    role: 'DONOR' | 'NGO_MEMBER';
    phone?: string;
  }): DemoActionResponse<UserProfile>;
  requestEmailOtp(email: string): DemoActionResponse<EmailOtpRequestResponse>;
  verifyEmailOtp(payload: EmailOtpVerifyPayload): DemoActionResponse<EmailOtpVerifyResult>;
  getLocations(): DemoActionResponse<PickupLocation[]>;
  createLocation(loc: Omit<PickupLocation, 'id'>): DemoActionResponse<PickupLocation>;
  extractAiIntake(note: string): DemoActionResponse<AiIntakeDraft>;
  createDonation(payload: CreateDonationPayload): DemoActionResponse<Donation>;
  getDonations(): DemoActionResponse<Donation[]>;
  getDonation(id: string): DemoActionResponse<Donation>;
  cancelDonation(id: string, reason: string): DemoActionResponse<Donation>;
  getMatchingCandidates(donationId: string): DemoActionResponse<RecipientCandidate[]>;
  explainMatches(donationId: string): DemoActionResponse<MatchExplainResult>;
  createAllocations(donationId: string, payload: CreateAllocationsPayload): DemoActionResponse<Donation>;
  getMyAllocations(ngoId?: string): DemoActionResponse<Allocation[]>;
  getMyNgo(): DemoActionResponse<RecipientCandidate>;
  getMyVerification(): DemoActionResponse<NgoVerificationOverview>;
  verifyCollectorHandover(token: string, payload: HandoverVerifyPayload): DemoActionResponse<Allocation>;
  getAllocationByCollectorToken(token: string): DemoActionResponse<Allocation>;
  acceptAllocation(allocationId: string): DemoActionResponse<Allocation>;
  proposeAmendment(allocationId: string, items: Array<{ allocation_item_id: string; quantity: number }>): DemoActionResponse<Allocation>;
  confirmAmendment(allocationId: string, approve: boolean): DemoActionResponse<Allocation>;
  rejectAllocation(allocationId: string, reason: string): DemoActionResponse<Allocation>;
  verifyHandover(allocationId: string, payload: HandoverVerifyPayload): DemoActionResponse<Allocation>;
  addCustodyCheckpoint(allocationId: string, payload: CustodyCheckpointPayload): DemoActionResponse<Allocation>;
  recordReceipt(allocationId: string, payload: ReceiptPayload): DemoActionResponse<Allocation>;
  submitDistributionReport(allocationId: string, payload: DistributionReportPayload): DemoActionResponse<Allocation>;
  updateRecipientCapacity(ngoId: string, payload: UpdateCapacityPayload): DemoActionResponse<RecipientCandidate>;
  submitNgoApplication(payload: NgoApplicationPayload): DemoActionResponse<RecipientCandidate>;
  getAdminRecipients(): DemoActionResponse<RecipientCandidate[]>;
  getAdminOverview(): DemoActionResponse<AdminOverview>;
  getAdminReports(): DemoActionResponse<AdminReportRow[]>;
  getAdminUsers(): DemoActionResponse<AdminUserRow[]>;
  decideNgoVerification(ngoId: string, decision: NgoVerificationStatus, reasonCode: string, notes: string): DemoActionResponse<RecipientCandidate>;
  getAdminExceptions(): DemoActionResponse<OperationalException[]>;
  resolveException(exceptionId: string, notes: string): DemoActionResponse<OperationalException>;
  triggerRecallFreeze(donationId: string, reason: string): DemoActionResponse<Donation>;
  verifySpoiledDisposal(allocationId: string, disposition: DispositionCode, notes: string): DemoActionResponse<Allocation>;
  reviewEvidence(allocationId: string, status: EvidenceStatus, notes: string): DemoActionResponse<Allocation>;
  approveSafetyReview(donationId: string, approve: boolean, reason: string): DemoActionResponse<Donation>;
  getOpsSummary(): DemoActionResponse<OpsSummaryResult>;
  getAuditLogs(): DemoActionResponse<AuditLogEntry[]>;
  getDonationAuditLogs(donationId: string): DemoActionResponse<AuditLogEntry[]>;
  getNotifications(): DemoActionResponse<AppNotification[]>;
  markNotificationRead(id: string): DemoActionResponse<void>;
  runNgoDocReview(ngoId: string): DemoActionResponse<NgoDocReviewResult>;
  getAdminNgo(ngoId: string): DemoActionResponse<AdminNgoDetail>;
  requestSignedUpload(payload: SignedUploadRequest): DemoActionResponse<SignedUploadResponse>;
  getFileDownloadUrl(fileId: string): DemoActionResponse<SignedDownloadResponse>;
  registerNgoDocument(
    ngoId: string,
    payload: RegisterNgoDocumentPayload
  ): DemoActionResponse<RecipientCandidate>;
  resetDemoState(): DemoActionResponse<void>;
}
