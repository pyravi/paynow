"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { WorkflowBadge } from "@/components/ui/badge";
import { formatDate } from "@/lib/utils";
import type { KycCase, KycEvidence } from "@/types/api";

const documentTypes = [
  { value: "PAN_CARD", label: "PAN card" },
  { value: "BUSINESS_PROOF", label: "Business proof" },
  { value: "ADDRESS_PROOF", label: "Address proof" },
] as const;

export function MerchantKycPanel({
  merchantId,
  canSubmitForMerchant,
}: {
  merchantId: string;
  canSubmitForMerchant: boolean;
}) {
  const qc = useQueryClient();
  const [pan, setPan] = useState("");
  const [gstin, setGstin] = useState<string | null>(null);
  const [documentType, setDocumentType] = useState<(typeof documentTypes)[number]["value"]>("PAN_CARD");
  const [file, setFile] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const [note, setNote] = useState("");
  const queryKey = ["merchant-kyc", merchantId];
  const kyc = useQuery({
    queryKey,
    queryFn: () => api<KycCase | null>(`/admin/merchants/${merchantId}/kyc`),
  });
  const item = kyc.data;
  const draft = item?.status === "DRAFT" ? item : undefined;
  const editable = canSubmitForMerchant && !kyc.isLoading && !kyc.error && item?.status !== "PENDING";
  const hasPanCard = draft?.evidence.some((evidence) => evidence.document_type === "PAN_CARD") ?? false;
  const hasBusinessProof = draft?.evidence.some((evidence) => evidence.document_type === "BUSINESS_PROOF") ?? false;

  const saveDraft = useMutation({
    mutationFn: () =>
      api<KycCase>(`/admin/merchants/${merchantId}/kyc`, {
        method: "POST",
        body: { pan, gstin: (gstin ?? item?.gstin ?? "") || null },
      }),
    onSuccess: (value) => {
      setPan("");
      setGstin(null);
      setConsent(false);
      qc.setQueryData(queryKey, value);
    },
  });
  const upload = useMutation({
    mutationFn: async () => {
      if (!draft || !file) throw new Error("Save a draft and choose a file first.");
      const body = new FormData();
      body.append("document_type", documentType);
      body.append("file", file);
      return api<KycEvidence>(`/admin/merchants/${merchantId}/kyc/${draft.id}/evidence`, {
        method: "POST",
        body,
      });
    },
    onSuccess: (uploaded) => {
      setFile(null);
      setConsent(false);
      const types = new Set([...(draft?.evidence ?? []).map((evidence) => evidence.document_type), uploaded.document_type]);
      setDocumentType(
        !types.has("PAN_CARD")
          ? "PAN_CARD"
          : !types.has("BUSINESS_PROOF")
            ? "BUSINESS_PROOF"
            : "ADDRESS_PROOF",
      );
      qc.setQueryData<KycCase | null>(queryKey, (current) =>
        current?.status === "DRAFT" ? { ...current, evidence: [...current.evidence, uploaded] } : current,
      );
    },
  });
  const submitForReview = useMutation({
    mutationFn: () =>
      api<KycCase>(`/admin/merchants/${merchantId}/kyc/${draft?.id}/submit`, {
        method: "POST",
        body: { consent: true },
      }),
    onSuccess: (value) => {
      setConsent(false);
      qc.setQueryData(queryKey, value);
      qc.invalidateQueries({ queryKey: ["admin-kyc-cases"] });
    },
  });
  const review = useMutation({
    mutationFn: (input: { decision: "APPROVED" | "REJECTED"; reason?: string }) =>
      api<KycCase>(`/admin/kyc/cases/${item?.id}/review`, { method: "POST", body: input }),
    onSuccess: (value) => {
      setNote("");
      qc.setQueryData(queryKey, value);
      qc.invalidateQueries({ queryKey: ["admin-kyc-cases"] });
    },
  });
  const comment = useMutation({
    mutationFn: () =>
      api<KycCase>(`/admin/kyc/cases/${item?.id}/comment`, {
        method: "POST",
        body: { comment: note.trim() },
      }),
    onSuccess: (value) => {
      setNote("");
      qc.setQueryData(queryKey, value);
      qc.invalidateQueries({ queryKey: ["admin-kyc-cases"] });
    },
  });

  const canSendNote = note.trim().length >= 5;
  const pending = review.isPending || comment.isPending;
  const canSubmit = consent && hasPanCard && hasBusinessProof;

  return (
    <Card>
      <CardHeader>
        <CardTitle>KYC verification</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {kyc.isLoading && <p className="text-sm text-muted-foreground">Loading KYC details…</p>}
        {kyc.error && <p role="alert" className="text-sm text-destructive">{kyc.error.message}</p>}
        {!kyc.isLoading && !kyc.error && !item && (
          <p className="text-sm text-muted-foreground">The merchant has not started KYC submission.</p>
        )}
        {item && (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <WorkflowBadge status={item.status} />
              <span className="text-sm text-muted-foreground">Version {item.version}</span>
            </div>
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div><dt className="text-muted-foreground">PAN</dt><dd>••••{item.pan_last4}</dd></div>
              <div><dt className="text-muted-foreground">GSTIN</dt><dd>{item.gstin ?? "—"}</dd></div>
              <div><dt className="text-muted-foreground">Submitted</dt><dd>{item.submitted_at ? formatDate(item.submitted_at) : "—"}</dd></div>
              <div><dt className="text-muted-foreground">Reviewed</dt><dd>{item.reviewed_at ? formatDate(item.reviewed_at) : "—"}</dd></div>
            </dl>
            <div>
              <h3 className="mb-2 text-sm font-medium">Evidence</h3>
              {item.evidence.length ? (
                <ul className="space-y-1 text-sm">
                  {item.evidence.map((evidence) => (
                    <li key={evidence.id}>
                      <a className="text-primary underline" href={`/api/v1/admin/kyc/evidence/${evidence.id}`} download={evidence.filename}>
                        {evidence.document_type.replaceAll("_", " ")} · {evidence.filename}
                      </a>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">No evidence uploaded.</p>
              )}
            </div>
            {item.review_reason && (
              <div className="rounded-md border bg-muted/40 p-3 text-sm">
                <p className="font-medium">Latest note shared with merchant</p>
                <p className="mt-1 whitespace-pre-wrap">{item.review_reason}</p>
              </div>
            )}
            {item.status === "PENDING" && (
              <p className="text-sm text-muted-foreground">This KYC case is pending review and cannot be edited.</p>
            )}
            {item.status === "PENDING" && (
              <div className="space-y-3 border-t pt-4">
                <label className="block space-y-1.5">
                  <span className="text-sm font-medium">Note for merchant</span>
                  <Textarea
                    maxLength={500}
                    rows={3}
                    value={note}
                    onChange={(event) => setNote(event.target.value)}
                    placeholder="Add a review comment, or include it with your decision."
                  />
                </label>
                <p className="text-xs text-muted-foreground">Comments are visible to the merchant. Rejection requires a note of at least 5 characters.</p>
                {(review.error || comment.error) && (
                  <p role="alert" className="text-sm text-destructive">
                    {(review.error ?? comment.error)?.message}
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    disabled={pending}
                    onClick={() => review.mutate({ decision: "APPROVED", reason: note.trim() || undefined })}
                  >
                    {review.isPending ? "Approving…" : "Approve"}
                  </Button>
                  <Button
                    size="sm"
                    variant="destructive"
                    disabled={pending || !canSendNote}
                    onClick={() => review.mutate({ decision: "REJECTED", reason: note.trim() })}
                  >
                    Reject
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={pending || !canSendNote}
                    onClick={() => comment.mutate()}
                  >
                    {comment.isPending ? "Sending…" : "Send comment"}
                  </Button>
                </div>
              </div>
            )}
          </>
        )}
        {editable && (
          <div className="space-y-4 border-t pt-4">
            <div>
              <h3 className="font-medium">
                {draft ? "Update KYC draft" : "Enter KYC for this merchant"}
              </h3>
              {!draft && item?.status === "APPROVED" && (
                <p className="mt-1 text-sm text-muted-foreground">
                  Starting a new submission will require another review before KYC is approved again.
                </p>
              )}
            </div>
            <form
              className="grid gap-3 sm:grid-cols-2"
              onSubmit={(event) => {
                event.preventDefault();
                saveDraft.mutate();
              }}
            >
              <Field
                label="PAN"
                hint={draft ? `Saved PAN ends in ${draft.pan_last4}. Re-enter the full PAN to update it.` : "Full PAN is encrypted and never returned."}
              >
                <Input
                  autoComplete="off"
                  maxLength={10}
                  pattern="[A-Za-z]{5}[0-9]{4}[A-Za-z]"
                  required
                  value={pan}
                  onChange={(event) => setPan(event.target.value.toUpperCase())}
                />
              </Field>
              <Field label="GSTIN (optional)">
                <Input
                  maxLength={15}
                  value={gstin ?? item?.gstin ?? ""}
                  onChange={(event) => setGstin(event.target.value.toUpperCase())}
                />
              </Field>
              {saveDraft.error && <p role="alert" className="text-sm text-destructive sm:col-span-2">{saveDraft.error.message}</p>}
              <div className="sm:col-span-2">
                <Button type="submit" size="sm" disabled={saveDraft.isPending}>
                  {saveDraft.isPending ? "Saving…" : draft ? "Update draft PAN/GSTIN" : "Save KYC draft"}
                </Button>
              </div>
            </form>
            {draft && (
              <div className="space-y-3">
                <form
                  className="grid gap-3 sm:grid-cols-[1fr_2fr_auto]"
                  onSubmit={(event) => {
                    event.preventDefault();
                    upload.mutate();
                  }}
                >
                  <Select
                    aria-label="Document type"
                    value={documentType}
                    onChange={(event) => setDocumentType(event.target.value as (typeof documentTypes)[number]["value"])}
                  >
                    {documentTypes.map((doc) => <option key={doc.value} value={doc.value}>{doc.label}</option>)}
                  </Select>
                  <Input
                    aria-label="Evidence file"
                    accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                    required
                    type="file"
                    onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                  />
                  <Button type="submit" size="sm" disabled={!file || upload.isPending}>
                    {upload.isPending ? "Uploading…" : "Upload"}
                  </Button>
                </form>
                {upload.error && <p role="alert" className="text-sm text-destructive">{upload.error.message}</p>}
                <label className="flex items-start gap-2 text-sm">
                  <input
                    className="mt-1"
                    type="checkbox"
                    checked={consent}
                    onChange={(event) => setConsent(event.target.checked)}
                  />
                  <span>I confirm the merchant has consented to this KYC submission and review.</span>
                </label>
                <p className="text-xs text-muted-foreground">
                  Before submission: {hasPanCard ? "PAN card uploaded" : "select PAN card and upload it"};{" "}
                  {hasBusinessProof ? "business proof uploaded" : "select business proof and upload it"};{" "}
                  {consent ? "consent confirmed" : "confirm merchant consent"}.
                </p>
                {submitForReview.error && (
                  <p role="alert" className="text-sm text-destructive">{submitForReview.error.message}</p>
                )}
                <Button
                  size="sm"
                  disabled={!canSubmit || submitForReview.isPending}
                  onClick={() => submitForReview.mutate()}
                >
                  {submitForReview.isPending ? "Submitting…" : "Submit for review"}
                </Button>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
