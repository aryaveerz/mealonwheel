import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Cpu, ExternalLink, FileText, Refrigerator, ShieldCheck } from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { QUERY_KEYS, useAdminNgo, useAdminRecipients } from '@/api/hooks';
import { openPrivateFile } from '@/api/hooks/useUploads';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import type { ExtractionStatus, NgoVerificationStatus } from '@/types/domain';

export function AdminVerificationPage() {
  const { data: recipients = [] } = useAdminRecipients();
  const qc = useQueryClient();
  const [selectedId, setSelectedId] = useState<string>('');
  const [notes, setNotes] = useState('');
  const [reasonCode, setReasonCode] = useState('CHECKLIST_VERIFIED');
  const [reviewing, setReviewing] = useState(false);
  const mountedRef = useRef(true);

  const selected =
    recipients.find((r) => r.id === selectedId) ??
    recipients.find((r) => r.verification_status === 'PENDING') ??
    recipients[0];
  const selectedNgoId = selected?.id ?? '';
  const { data: detail, isLoading: detailLoading } = useAdminNgo(selectedNgoId);

  const [extractionStatus, setExtractionStatus] = useState<ExtractionStatus>('PENDING');
  const activeNgoIdRef = useRef<string | undefined>(selected?.id);
  activeNgoIdRef.current = selected?.id;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    setExtractionStatus(detail?.extraction_status ?? selected?.extraction_status ?? 'PENDING');
  }, [detail?.extraction_status, selected?.id, selected?.extraction_status]);

  const handleDecision = async (decision: NgoVerificationStatus) => {
    if (!selected) return;
    if (notes.trim().length < 3) {
      toast.error('Enter reviewer notes before recording a verification decision.');
      return;
    }
    try {
      await apiClient.decideNgoVerification(selected.id, decision, reasonCode, notes.trim());
      await qc.invalidateQueries();
      setNotes('');
      toast.success(`${selected.display_name} updated to ${decision}. Logged to audit trail.`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to record decision.');
    }
  };

  const handleRunAiReview = async () => {
    if (!selected || reviewing) return;
    const ngoId = selected.id;
    setReviewing(true);
    try {
      const started = await apiClient.runNgoDocReview(ngoId);
      if (!mountedRef.current || activeNgoIdRef.current !== ngoId) return;
      setExtractionStatus(started.extraction_status);

      if (started.extraction_status === 'FAILED') {
        toast.error('AI extraction is unavailable. Review the documents manually.');
        return;
      }

      // The backend runs extraction as a background job. Poll the NGO detail
      // until extraction_status leaves PENDING / PROCESSING.
      for (let attempt = 0; attempt < 15; attempt += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, 1000));
        if (!mountedRef.current || activeNgoIdRef.current !== ngoId) return;

        const latest = await apiClient.getAdminNgo(ngoId);
        setExtractionStatus(latest.extraction_status);

        if (latest.extraction_status === 'COMPLETED') {
          await qc.invalidateQueries();
          await qc.invalidateQueries({ queryKey: QUERY_KEYS.adminNgo(ngoId) });
          toast.success('AI extraction completed. Human review is still required.');
          return;
        }
        if (latest.extraction_status === 'FAILED') {
          toast.error('AI extraction failed. Review the documents manually.');
          return;
        }
      }

      toast.warning('AI extraction is still processing. Check again shortly.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to start AI extraction.');
    } finally {
      if (mountedRef.current) setReviewing(false);
    }
  };

  const handlePreview = async (fileId: string) => {
    try {
      await openPrivateFile(fileId);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to open document preview.');
    }
  };

  const aiBusy = reviewing || extractionStatus === 'PROCESSING';
  const documents = detail?.documents ?? [];
  const scorecard = detail?.scorecard;
  const displayOrg = detail ?? selected;

  return (
    <AppShell role="ADMIN">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">
            Recipient Verification Workspace
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Review NGO_SHELTER and COMMUNITY_FRIDGE applications. AI extraction highlights
            mismatches, but approval is strictly human.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Queue */}
          <div className="space-y-2.5 lg:col-span-5">
            {recipients.length === 0 && (
              <div className="rounded-lg border border-dashed border-border-strong bg-surface p-5 text-xs text-text-muted">
                No recipient organisations found.
              </div>
            )}
            {recipients.map((rec) => (
              <button
                key={rec.id}
                type="button"
                onClick={() => setSelectedId(rec.id)}
                className={`w-full rounded-lg border p-3.5 text-left transition-colors ${
                  selected?.id === rec.id
                    ? 'border-primary bg-primary-soft/20'
                    : 'border-border-subtle bg-surface hover:bg-elevated/50'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-text-primary">{rec.display_name}</span>
                  <StatusBadge status={rec.verification_status} context="NGO" />
                </div>
                <div className="mt-1 flex items-center gap-2 text-[11px] text-text-secondary">
                  <span>{rec.recipient_type}</span>
                  <span>·</span>
                  <span>{rec.available_intake_capacity} {rec.unit_code} capacity</span>
                </div>
              </button>
            ))}
          </div>

          {/* Detail Review */}
          {displayOrg && (
            <div className="space-y-5 rounded-xl border border-border-subtle bg-surface p-5 lg:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle pb-3">
                <div>
                  <h2 className="text-lg font-bold text-text-primary">{displayOrg.legal_name}</h2>
                  <div className="text-xs text-text-secondary">
                    Display: {displayOrg.display_name} · Type: {displayOrg.recipient_type}
                  </div>
                </div>
                <StatusBadge status={displayOrg.verification_status} context="NGO" />
              </div>

              {displayOrg.recipient_type === 'COMMUNITY_FRIDGE' && (
                <div className="rounded-lg border border-cold-chain/30 bg-cold-chain-soft/20 p-3.5 text-xs">
                  <div className="flex items-center gap-1.5 font-semibold text-cold-chain">
                    <Refrigerator className="h-4 w-4" />
                    <span>Community Fridge Governance Checklist</span>
                  </div>
                  <div className="mt-1.5 space-y-1 text-text-secondary">
                    <div>Operator: {displayOrg.operator_name || 'Not provided'}</div>
                    <div>
                      Hours: {displayOrg.operating_hours || 'Not provided'} · Probe:{' '}
                      {displayOrg.temp_monitoring_capability || 'MANUAL_PROBE'}
                    </div>
                    <div>Maintenance: {displayOrg.maintenance_responsibility || 'Not provided'}</div>
                    <div>Access: {displayOrg.accessibility_notes || 'Not provided'}</div>
                  </div>
                </div>
              )}

              {scorecard && (
                <div className="space-y-2 rounded-lg border border-border-subtle bg-canvas p-3.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-text-primary">
                      Verification benchmark scorecard
                    </span>
                    <span className="font-data font-bold text-text-primary">
                      {scorecard.score} / {scorecard.max_score} ·{' '}
                      {scorecard.benchmark_band.replace('_', ' ')}
                    </span>
                  </div>
                  <p className="text-text-secondary">
                    Advisory only. Verified requires {scorecard.benchmark_verified_score} points
                    with all required documents clean. Admin records the final decision.
                  </p>
                  {scorecard.missing_required_documents.length > 0 && (
                    <div className="rounded border border-warning/30 bg-warning-soft/40 p-2 text-warning">
                      Missing required: {scorecard.missing_required_documents.join(', ')}
                    </div>
                  )}
                  {scorecard.hard_fail_reasons.map((reason) => (
                    <div
                      key={reason}
                      className="rounded border border-danger/30 bg-danger-soft/40 p-2 text-danger"
                    >
                      {reason}
                    </div>
                  ))}
                </div>
              )}

              {/* Side-by-side Document & AI Extraction */}
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                    Uploaded Documents & AI Extraction Flags
                  </h3>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-data rounded-full border border-border-subtle bg-elevated px-2.5 py-0.5 text-[10px] font-semibold text-text-secondary">
                      AI extraction: {extractionStatus}
                    </span>
                    <button
                      type="button"
                      onClick={handleRunAiReview}
                      disabled={aiBusy}
                      className="inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-primary/40 bg-primary-soft px-3 text-[11px] font-semibold text-primary disabled:opacity-60"
                    >
                      <Cpu className="h-3.5 w-3.5" />
                      <span>{aiBusy ? 'Extracting...' : 'Run AI document review'}</span>
                    </button>
                  </div>
                </div>

                {extractionStatus === 'FAILED' && (
                  <p
                    role="status"
                    className="rounded-md border border-warning/30 bg-warning-soft/40 px-3 py-2 text-xs text-warning"
                  >
                    AI extraction is unavailable. Review the uploaded documents manually before
                    recording a decision.
                  </p>
                )}

                {detailLoading && documents.length === 0 ? (
                  <div className="h-24 animate-pulse rounded-lg bg-elevated" />
                ) : documents.length === 0 ? (
                  <p className="text-xs text-text-muted">No verification files attached yet.</p>
                ) : (
                  documents.map((doc) => (
                    <div key={doc.id} className="rounded-lg border border-border-subtle bg-canvas p-3.5 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2 font-semibold text-text-primary">
                        <span className="inline-flex items-center gap-1.5">
                          <FileText className="h-3.5 w-3.5 text-primary" />
                          {doc.doc_type}
                        </span>
                        <button
                          type="button"
                          onClick={() => handlePreview(doc.file_id ?? doc.id)}
                          className="inline-flex min-h-[32px] items-center gap-1 rounded border border-border-strong bg-surface px-2.5 text-[11px] font-semibold text-text-primary hover:bg-elevated"
                        >
                          <ExternalLink className="h-3 w-3" />
                          <span>Preview</span>
                        </button>
                      </div>
                      <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                        <div className="rounded bg-surface p-2">
                          <div className="text-[10px] text-text-muted">Submitted Legal Name</div>
                          <div className="font-semibold">{displayOrg.legal_name}</div>
                        </div>
                        <div className="rounded bg-surface p-2">
                          <div className="text-[10px] text-text-muted">
                            AI Extracted Name (Non-Authoritative)
                          </div>
                          <div className="font-semibold">{doc.ai_extracted_org_name || 'None'}</div>
                        </div>
                      </div>
                      {doc.ai_mismatch_flags.map((flag) => (
                        <div
                          key={flag}
                          className="mt-2 flex items-center gap-1.5 rounded bg-warning-soft p-2 text-warning"
                        >
                          <AlertTriangle className="h-3 w-3 shrink-0" />
                          <span>{flag}</span>
                        </div>
                      ))}
                    </div>
                  ))
                )}
              </div>

              {/* Human Decision Form */}
              <div className="space-y-3 border-t border-border-subtle pt-4 text-xs">
                <div className="flex items-center gap-1.5 font-semibold text-text-primary">
                  <ShieldCheck className="h-4 w-4 text-primary" />
                  <span>Record Human Verification Decision</span>
                </div>
                <select
                  aria-label="Reason code"
                  value={reasonCode}
                  onChange={(e) => setReasonCode(e.target.value)}
                  className="h-10 w-full rounded-md border border-border-strong bg-canvas px-3"
                >
                  <option value="CHECKLIST_VERIFIED">CHECKLIST_VERIFIED</option>
                  <option value="DOCUMENT_MISMATCH">DOCUMENT_MISMATCH</option>
                  <option value="STORAGE_UNCONFIRMED">STORAGE_UNCONFIRMED</option>
                  <option value="COMPLIANCE_SUSPENSION">COMPLIANCE_SUSPENSION</option>
                </select>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Mandatory reviewer justification..."
                  className="w-full rounded-md border border-border-strong bg-canvas px-3 py-2"
                />
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => handleDecision('VERIFIED')}
                    className="min-h-[40px] rounded-md bg-success px-4 font-semibold text-white"
                  >
                    Approve (VERIFIED)
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDecision('MORE_INFORMATION_REQUIRED')}
                    className="min-h-[40px] rounded-md border border-warning/40 bg-warning-soft px-4 font-semibold text-warning"
                  >
                    Request More Info
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDecision('REJECTED')}
                    className="min-h-[40px] rounded-md border border-danger/30 bg-danger-soft px-4 font-semibold text-danger"
                  >
                    Decline
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
