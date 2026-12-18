import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, FileCheck2, Refrigerator, ShieldCheck } from 'lucide-react';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { useMe, useMyAllocations, useMyNgo, useMyVerification } from '@/api/hooks';
import { uploadPrivateFile } from '@/api/hooks/useUploads';
import { AppShell } from '@/components/layout/AppShell';
import { StatusBadge } from '@/components/common/StatusBadge';
import { DemoDataBadge } from '@/components/common/DemoDataBadge';
import { EmptyState, ErrorBanner } from '@/components/common/EmptyState';
import type { DispositionCode } from '@/types/domain';

export function DistributionReportsPage() {
  const { data: me } = useMe();
  const { data: allocations = [] } = useMyAllocations(me?.ngo_id);
  const qc = useQueryClient();

  const reportable = allocations.filter((a) =>
    [
      'RECEIVED',
      'DISPUTED',
      'DISTRIBUTED_REPORTED',
      'DISTRIBUTION_REPORTED',
      'CLOSED_REPORTED',
      'REVIEWED',
      'DISPOSED',
    ].includes(a.status)
  );

  const [area, setArea] = useState('Jaipur Community Distribution Point');
  const [notes, setNotes] = useState('Distributed cleanly within safe consumption window.');
  const [disposition, setDisposition] = useState<DispositionCode>('DISTRIBUTED_TO_BENEFICIARIES');
  const [fridgeTemp, setFridgeTemp] = useState('4.2');
  const [fridgeCleared, setFridgeCleared] = useState('0');
  const [fridgeDisposed, setFridgeDisposed] = useState('0');
  const [qtys, setQtys] = useState<Record<string, number>>({});
  const [evidenceFile, setEvidenceFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);

  const handleSubmit = async (allocationId: string) => {
    const target = allocations.find((a) => a.id === allocationId);
    if (!target) return;

    setUploading(true);
    try {
      let evidenceFileIds: string[] | undefined;
      if (evidenceFile) {
        const fileId = await uploadPrivateFile('distribution-evidence', evidenceFile);
        evidenceFileIds = [fileId];
      }

      const isFridge = target.recipient_type === 'COMMUNITY_FRIDGE';
      const cleared = Number(fridgeCleared) || 0;
      const disposed = Number(fridgeDisposed) || 0;

      await apiClient.submitDistributionReport(allocationId, {
        distributed_at: new Date().toISOString(),
        distribution_area: area,
        description: notes,
        items: target.items.map((it) => ({
          allocation_item_id: it.id,
          quantity_distributed: qtys[it.id] ?? it.quantity_received ?? it.quantity_offered,
        })),
        remaining_disposition_code: disposition,
        remaining_quantity: isFridge ? cleared + disposed : undefined,
        fridge_stock_in_temp_c: isFridge ? Number(fridgeTemp) : undefined,
        fridge_cleared_qty: isFridge ? cleared : undefined,
        fridge_disposed_qty: isFridge ? disposed : undefined,
        evidence_file_ids: evidenceFileIds,
      });
      await qc.invalidateQueries();
      setEvidenceFile(null);
      toast.success('Stage 5 report submitted with synthetic evidence provenance.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to submit report.');
    } finally {
      setUploading(false);
    }
  };

  return (
    <AppShell role="NGO_MEMBER">
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-text-primary">
            Distribution & Community Fridge Stock-In Reports
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Reported distributed quantities cannot exceed confirmed received balances. Avoid beneficiary PII in evidence uploads.
          </p>
        </div>

        {reportable.length === 0 ? (
          <EmptyState
            icon={FileCheck2}
            title="No receipts ready for reporting"
            description="Confirm receipt of an allocation in Pickup & Receipt before filing a Stage 5 distribution or fridge stock-in report."
          />
        ) : (
          <div className="space-y-5">
            {reportable.map((alloc) => {
              const isSubmitted = Boolean(alloc.distribution_report);
              const isFridge = alloc.recipient_type === 'COMMUNITY_FRIDGE';

              return (
                <div key={alloc.id} className="space-y-4 rounded-xl border border-border-subtle bg-surface p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-data text-sm font-bold">{alloc.donation_reference}</span>
                      <StatusBadge status={alloc.status} context="ALLOCATION" />
                      {isFridge && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-cold-chain-soft px-2.5 py-0.5 text-[11px] font-semibold text-cold-chain">
                          <Refrigerator className="h-3 w-3" />
                          <span>COMMUNITY_FRIDGE</span>
                        </span>
                      )}
                    </div>
                    <DemoDataBadge label="SYNTHETIC EVIDENCE" />
                  </div>

                  {isSubmitted && alloc.distribution_report ? (
                    <div className="rounded-lg border border-success/30 bg-success-soft/30 p-4 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="inline-flex items-center gap-1.5 font-semibold text-success">
                          <CheckCircle2 className="h-4 w-4" />
                          <span>Report submitted by {alloc.distribution_report.submitted_by}</span>
                        </span>
                        <StatusBadge status={alloc.distribution_report.evidence_status} context="EVIDENCE" />
                      </div>
                      <p className="mt-2 text-text-primary">{alloc.distribution_report.description}</p>
                      <div className="font-data mt-2 text-text-secondary">
                        {alloc.distribution_report.items
                          .map((i) => `${i.food_name}: ${i.quantity_distributed} ${i.unit_code}`)
                          .join(' · ')}
                      </div>
                      {alloc.distribution_report.recipient_type === 'COMMUNITY_FRIDGE' && (
                        <div className="font-data mt-1.5 text-text-secondary">
                          Stock-in temp: {alloc.distribution_report.fridge_stock_in_temp_c ?? 'UNAVAILABLE'}°C · Cleared:{' '}
                          {alloc.distribution_report.fridge_cleared_qty ?? 0} · Disposed:{' '}
                          {alloc.distribution_report.fridge_disposed_qty ?? 0} · Disposition:{' '}
                          {alloc.distribution_report.remaining_disposition_code ?? 'DISTRIBUTED_TO_BENEFICIARIES'}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="space-y-4 text-xs">
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <div>
                          <label className="block font-semibold">
                            {isFridge ? 'Fridge location / bay' : 'General distribution area (no beneficiary PII)'}
                          </label>
                          <input
                            value={area}
                            onChange={(e) => setArea(e.target.value)}
                            className="mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-3"
                          />
                        </div>

                        {isFridge && (
                          <div>
                            <label className="block font-semibold">Fridge stock-in probe temp (°C, target &lt; 7°C)</label>
                            <input
                              type="number"
                              step="0.1"
                              value={fridgeTemp}
                              onChange={(e) => setFridgeTemp(e.target.value)}
                              className="font-data mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-3"
                            />
                          </div>
                        )}

                        {isFridge && (
                          <>
                            <div>
                              <label className="block font-semibold">Shelf-cleared quantity (servings)</label>
                              <input
                                type="number"
                                min={0}
                                value={fridgeCleared}
                                onChange={(e) => setFridgeCleared(e.target.value)}
                                className="font-data mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-3"
                              />
                            </div>
                            <div>
                              <label className="block font-semibold">Disposed quantity (servings)</label>
                              <input
                                type="number"
                                min={0}
                                value={fridgeDisposed}
                                onChange={(e) => setFridgeDisposed(e.target.value)}
                                className="font-data mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-3"
                              />
                            </div>
                          </>
                        )}

                        <div>
                          <label className="block font-semibold">
                            {isFridge ? 'Remaining / expired disposition code' : 'Remaining / unclaimed disposition code'}
                          </label>
                          <select
                            value={disposition}
                            onChange={(e) => setDisposition(e.target.value as DispositionCode)}
                            className="mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-3"
                          >
                            <option value="DISTRIBUTED_TO_BENEFICIARIES">DISTRIBUTED_TO_BENEFICIARIES</option>
                            <option value="DISPOSED_ON_SITE">DISPOSED_ON_SITE</option>
                            <option value="COMPOSTED">COMPOSTED</option>
                            <option value="RETURNED_TO_DONOR">RETURNED_TO_DONOR</option>
                          </select>
                        </div>
                      </div>

                      <div className="space-y-2 rounded-md border border-border-subtle bg-canvas p-3">
                        {alloc.items.map((it) => {
                          const maxQty = it.quantity_received ?? it.quantity_offered;
                          return (
                            <div key={it.id} className="flex items-center justify-between gap-2">
                              <span>
                                {it.food_name} (Received cap: {maxQty} {it.unit_code})
                              </span>
                              <input
                                type="number"
                                min={0}
                                max={maxQty}
                                value={qtys[it.id] ?? maxQty}
                                onChange={(e) =>
                                  setQtys((p) => ({ ...p, [it.id]: Number(e.target.value) }))
                                }
                                className="font-data h-9 w-24 rounded border border-border-strong bg-surface px-2 text-center"
                              />
                            </div>
                          );
                        })}
                      </div>

                      <div>
                        <label className="block font-semibold">Distribution / stock-in summary</label>
                        <textarea
                          rows={2}
                          value={notes}
                          onChange={(e) => setNotes(e.target.value)}
                          className="mt-1 w-full rounded-md border border-border-strong bg-canvas px-3 py-2"
                        />
                      </div>

                      <div>
                        <label className="block font-semibold">
                          Evidence photo / document (optional, private signed-URL upload)
                        </label>
                        <input
                          type="file"
                          accept="image/*,application/pdf"
                          onChange={(e) => setEvidenceFile(e.target.files?.[0] ?? null)}
                          className="mt-1 block w-full text-xs text-text-secondary file:mr-3 file:rounded-md file:border file:border-border-strong file:bg-surface file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-text-primary"
                        />
                        {evidenceFile && (
                          <p className="mt-1 text-[11px] text-text-muted">Selected: {evidenceFile.name}</p>
                        )}
                      </div>

                      <div className="flex justify-end">
                        <button
                          type="button"
                          disabled={uploading}
                          onClick={() => handleSubmit(alloc.id)}
                          className="min-h-[42px] rounded-md bg-primary px-5 text-xs font-semibold text-primary-foreground disabled:opacity-60"
                        >
                          {uploading
                            ? 'Uploading evidence...'
                            : isFridge
                              ? 'Submit Fridge Stock-In Report'
                              : 'Submit Distribution Report'}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}

export function RecipientVerificationPage() {
  const { data: myOrg } = useMyNgo();
  const { data: overview, isLoading, isError, refetch } = useMyVerification();
  const qc = useQueryClient();
  const requirements = useMemo(() => overview?.requirements.documents ?? [], [overview]);
  const [docType, setDocType] = useState('');
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    if (!docType && requirements.length > 0) setDocType(requirements[0].code);
  }, [docType, requirements]);

  const selectedReq = requirements.find((r) => r.code === docType) ?? null;
  const allowedMime = overview?.requirements.allowed_mime_types ?? [
    'application/pdf',
    'image/jpeg',
    'image/png',
    'image/webp',
  ];

  const handleUpload = async (file: File | null) => {
    if (!file || !myOrg) return;
    if (!allowedMime.includes(file.type)) {
      toast.error('Only PDF, JPEG, PNG, and WEBP files are accepted.');
      return;
    }
    if (selectedReq && file.size > selectedReq.max_size_mb * 1024 * 1024) {
      toast.error(`File exceeds the ${selectedReq.max_size_mb} MB limit for this document.`);
      return;
    }
    setUploading(true);
    try {
      const fileId = await uploadPrivateFile('ngo-verification', file);
      await apiClient.registerNgoDocument(myOrg.id, {
        file_id: fileId,
        doc_type: docType,
        filename: file.name,
      });
      await qc.invalidateQueries();
      toast.success('Document uploaded to private storage and attached to your application.');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to upload document.');
    } finally {
      setUploading(false);
    }
  };

  if (isLoading && !overview) {
    return (
      <AppShell role="NGO_MEMBER">
        <div className="h-48 animate-pulse rounded-xl bg-elevated" />
      </AppShell>
    );
  }

  if (isError || !overview) {
    return (
      <AppShell role="NGO_MEMBER">
        <ErrorBanner message="Verification data could not be loaded." onRetry={() => refetch()} />
      </AppShell>
    );
  }

  const scorecard = overview.scorecard;
  const bandTone =
    scorecard.benchmark_band === 'MEETS_BENCHMARK'
      ? 'text-success'
      : scorecard.benchmark_band === 'PARTIAL'
        ? 'text-warning'
        : 'text-danger';

  return (
    <AppShell role="NGO_MEMBER">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-2xl font-semibold text-text-primary">Verification & Documents</h1>
            <p className="mt-1 text-sm text-text-secondary">
              Only Admin-approved VERIFIED organisations receive matching offers.
            </p>
          </div>
          <StatusBadge status={overview.verification_status} context="NGO" />
        </div>

        {myOrg && (
          <div className="space-y-4 rounded-xl border border-border-subtle bg-surface p-5 text-xs">
            <div className="flex items-center gap-2 text-sm font-semibold text-text-primary">
              <ShieldCheck className="h-4 w-4 text-primary" />
              <span>{myOrg.legal_name}</span>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <span className="text-text-muted">Recipient type: </span>
                <span className="font-semibold text-text-primary">{myOrg.recipient_type}</span>
              </div>
              <div>
                <span className="text-text-muted">Temperature monitoring: </span>
                <span className="font-semibold text-text-primary">
                  {myOrg.temp_monitoring_capability ?? 'MANUAL_PROBE'}
                </span>
              </div>
              {myOrg.recipient_type === 'COMMUNITY_FRIDGE' && (
                <>
                  <div>
                    <span className="text-text-muted">Verified operator: </span>
                    <span className="font-semibold text-text-primary">
                      {myOrg.operator_name || 'Not set'}
                    </span>
                  </div>
                  <div>
                    <span className="text-text-muted">Maintenance lead: </span>
                    <span className="font-semibold text-text-primary">
                      {myOrg.maintenance_responsibility || 'Not set'}
                    </span>
                  </div>
                </>
              )}
            </div>
          </div>
        )}

        <div className="space-y-3 rounded-xl border border-border-subtle bg-surface p-5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-text-primary">Document Checklist & Benchmark</h2>
            <span className={`font-data text-sm font-bold ${bandTone}`}>
              {scorecard.score} / {scorecard.max_score} · {scorecard.benchmark_band.replace('_', ' ')}
            </span>
          </div>
          <p className="text-text-secondary">
            Verified benchmark: {scorecard.benchmark_verified_score} points with all required
            documents clean. Partial benchmark: {scorecard.benchmark_partial_score} points with at
            most one required document missing. The score is advisory. An Admin records the final
            decision.
          </p>
          {scorecard.missing_required_documents.length > 0 && (
            <div className="rounded-md border border-warning/30 bg-warning-soft/40 p-3 text-warning">
              Missing required documents: {scorecard.missing_required_documents.join(', ')}
            </div>
          )}
          {scorecard.hard_fail_reasons.length > 0 && (
            <div className="rounded-md border border-danger/30 bg-danger-soft/40 p-3 text-danger">
              <ul className="list-disc space-y-1 pl-4">
                {scorecard.hard_fail_reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="space-y-2">
            {scorecard.checklist.map((item) => (
              <div
                key={item.document_type}
                className="flex flex-wrap items-start justify-between gap-2 rounded-md border border-border-subtle bg-canvas p-3"
              >
                <div>
                  <div className="font-semibold text-text-primary">
                    {item.label}{' '}
                    <span className="font-normal text-text-muted">
                      ({item.required ? 'required' : 'optional'})
                    </span>
                  </div>
                  <div className="font-data mt-0.5 text-[11px] text-text-muted">
                    {item.document_type}
                    {item.extraction_status ? ` · extraction: ${item.extraction_status}` : ''}
                    {item.expiry_date ? ` · expiry: ${item.expiry_date}` : ''}
                  </div>
                  {item.issues.length > 0 && (
                    <div className="mt-1 text-[11px] text-warning">{item.issues.join(' · ')}</div>
                  )}
                </div>
                <span
                  className={
                    item.uploaded
                      ? 'rounded-full bg-success-soft px-2 py-0.5 text-[10px] font-semibold text-success'
                      : 'rounded-full bg-elevated px-2 py-0.5 text-[10px] font-semibold text-text-muted'
                  }
                >
                  {item.uploaded ? 'Uploaded' : 'Missing'}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-4 rounded-xl border border-border-subtle bg-surface p-5 text-xs">
          <div>
            <div className="font-semibold text-text-primary">
              Uploaded documents ({overview.uploaded_documents.length})
            </div>
            {overview.uploaded_documents.length === 0 ? (
              <p className="mt-1 text-text-muted">No documents uploaded yet.</p>
            ) : (
              <ul className="mt-2 space-y-1.5">
                {overview.uploaded_documents.map((doc) => (
                  <li
                    key={doc.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded border border-border-subtle bg-canvas px-2.5 py-2"
                  >
                    <span className="font-semibold text-text-primary">{doc.document_type}</span>
                    <span className="font-data text-[11px] text-text-secondary">
                      {doc.extraction_status} · {Math.ceil(doc.size_bytes / 1024)} KB
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="grid grid-cols-1 gap-3 border-t border-border-subtle pt-3 sm:grid-cols-2">
            <div>
              <label htmlFor="ngo-doc-type" className="block font-semibold">
                Document type
              </label>
              <select
                id="ngo-doc-type"
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
                className="mt-1 h-10 w-full rounded-md border border-border-strong bg-canvas px-3"
              >
                {requirements.map((req) => (
                  <option key={req.code} value={req.code}>
                    {req.label} ({req.required ? 'required' : 'optional'})
                  </option>
                ))}
              </select>
              {selectedReq && (
                <p className="mt-1 text-[11px] text-text-muted">
                  {selectedReq.description} Accepted: PDF, JPEG, PNG, WEBP. Max {selectedReq.max_size_mb} MB.
                </p>
              )}
            </div>
            <div>
              <label htmlFor="ngo-doc-file" className="block font-semibold">
                Upload document (private signed URL)
              </label>
              <input
                id="ngo-doc-file"
                type="file"
                accept={allowedMime.join(',')}
                disabled={uploading || !docType}
                onChange={(e) => {
                  const file = e.target.files?.[0] ?? null;
                  void handleUpload(file);
                  e.target.value = '';
                }}
                className="mt-1 block w-full text-xs text-text-secondary file:mr-3 file:rounded-md file:border file:border-border-strong file:bg-surface file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-text-primary"
              />
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
