"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import type { KycCase, KycEvidence } from "@/types/api";

const documents = [
  { value: "PAN_CARD", label: "PAN card" },
  { value: "BUSINESS_PROOF", label: "Business proof" },
  { value: "ADDRESS_PROOF", label: "Address proof" },
] as const;

function EvidenceList({ items }: { items: KycEvidence[] }) {
  if (items.length === 0) return <p className="text-sm text-muted-foreground">No evidence uploaded yet.</p>;
  return (
    <ul className="space-y-2 text-sm">
      {items.map((item) => (
        <li key={item.id} className="flex flex-wrap justify-between gap-2">
          <span>{documents.find((doc) => doc.value === item.document_type)?.label ?? item.document_type}</span>
          <span className="text-muted-foreground">
            {item.filename} · {(item.size_bytes / 1024).toFixed(0)} KB
          </span>
        </li>
      ))}
    </ul>
  );
}

export default function MerchantKycPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [pan, setPan] = useState("");
  const [gstin, setGstin] = useState("");
  const [documentType, setDocumentType] = useState<(typeof documents)[number]["value"]>("PAN_CARD");
  const [file, setFile] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const query = useQuery({
    queryKey: ["my-kyc"],
    queryFn: () => api<KycCase | null>("/merchant/kyc"),
  });
  const editable = can(me, "kyc:submit_own");
  const draft = query.data?.status === "DRAFT" ? query.data : undefined;
  const hasPanCard = draft?.evidence.some((item) => item.document_type === "PAN_CARD") ?? false;
  const hasBusinessProof = draft?.evidence.some((item) => item.document_type === "BUSINESS_PROOF") ?? false;
  const canSubmit = consent && hasPanCard && hasBusinessProof;

  const save = useMutation({
    mutationFn: () => api<KycCase>("/merchant/kyc", { method: "POST", body: { pan, gstin: gstin || null } }),
    onSuccess: (value) => qc.setQueryData(["my-kyc"], value),
  });
  const upload = useMutation({
    mutationFn: async () => {
      if (!draft || !file) throw new Error("Save a draft and choose a file first.");
      const body = new FormData();
      body.append("document_type", documentType);
      body.append("file", file);
      return api<KycEvidence>(`/merchant/kyc/${draft.id}/evidence`, { method: "POST", body });
    },
    onSuccess: (uploaded) => {
      setFile(null);
      const uploadedTypes = new Set([...(draft?.evidence ?? []).map((item) => item.document_type), uploaded.document_type]);
      setDocumentType(
        !uploadedTypes.has("PAN_CARD")
          ? "PAN_CARD"
          : !uploadedTypes.has("BUSINESS_PROOF")
            ? "BUSINESS_PROOF"
            : "ADDRESS_PROOF",
      );
      qc.invalidateQueries({ queryKey: ["my-kyc"] });
    },
  });
  const submit = useMutation({
    mutationFn: () =>
      api<KycCase>(`/merchant/kyc/${draft?.id}/submit`, { method: "POST", body: { consent: true } }),
    onSuccess: (value) => qc.setQueryData(["my-kyc"], value),
  });

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">KYC submission</h1>
        <p className="text-sm text-muted-foreground">Submit your PAN and business evidence for operations review.</p>
      </div>
      {query.error && <p role="alert" className="text-sm text-destructive">{query.error.message}</p>}
      {query.data && query.data.status !== "DRAFT" && (
        <Card>
          <CardHeader>
            <CardTitle>Submission status: {query.data.status}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <p>PAN ending in {query.data.pan_last4}</p>
            {query.data.gstin && <p>GSTIN: {query.data.gstin}</p>}
            <p>{query.data.evidence.length} evidence file(s) submitted.</p>
            {query.data.review_reason && <p className="text-destructive">Review note: {query.data.review_reason}</p>}
            {query.data.status === "PENDING" && <p>We will notify you after the review is complete.</p>}
            {query.data.status === "REJECTED" && (
              <p>You may update the details and submit a new version for review.</p>
            )}
          </CardContent>
        </Card>
      )}

      {editable && (!query.data || draft || query.data.status === "REJECTED") && (
        <>
          <Card>
            <CardHeader><CardTitle>Business identity</CardTitle></CardHeader>
            <CardContent>
              <form
                className="grid gap-4 sm:grid-cols-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  save.mutate();
                }}
              >
                <Field label="PAN" hint="Format: ABCDE1234F. The full value is encrypted and never returned.">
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
                  <Input maxLength={15} value={gstin} onChange={(event) => setGstin(event.target.value.toUpperCase())} />
                </Field>
                <div className="sm:col-span-2">
                  {save.error && <p role="alert" className="mb-3 text-sm text-destructive">{save.error.message}</p>}
                  <Button type="submit" disabled={save.isPending}>
                    {save.isPending ? "Saving…" : draft ? "Update draft" : "Save draft"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          {draft && (
            <Card>
              <CardHeader><CardTitle>Evidence files</CardTitle></CardHeader>
              <CardContent className="space-y-4">
                <EvidenceList items={draft.evidence} />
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
                    onChange={(event) => setDocumentType(event.target.value as (typeof documents)[number]["value"])}
                  >
                    {documents.map((doc) => <option key={doc.value} value={doc.value}>{doc.label}</option>)}
                  </Select>
                  <Input
                    aria-label="Evidence file"
                    accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                    required
                    type="file"
                    onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                  />
                  <Button type="submit" disabled={!file || upload.isPending}>
                    {upload.isPending ? "Uploading…" : "Upload"}
                  </Button>
                </form>
                {upload.error && <p role="alert" className="text-sm text-destructive">{upload.error.message}</p>}
                <div className="space-y-3 border-t pt-4">
                  <label className="flex items-start gap-2 text-sm">
                    <input
                      className="mt-1"
                      type="checkbox"
                      checked={consent}
                      onChange={(event) => setConsent(event.target.checked)}
                    />
                    <span>
                      I consent to the collection and review of these business identity details and documents for
                      merchant verification.
                    </span>
                  </label>
                  {submit.error && <p role="alert" className="text-sm text-destructive">{submit.error.message}</p>}
                  <p aria-live="polite" className="text-xs text-muted-foreground">
                    Before submitting: {hasPanCard ? "PAN card uploaded" : "select PAN card as the document type and upload it"};{" "}
                    {hasBusinessProof ? "business proof uploaded" : "upload business proof"};{" "}
                    {consent ? "consent confirmed" : "confirm consent"}.
                  </p>
                  <Button
                    type="button"
                    disabled={!canSubmit || submit.isPending}
                    onClick={() => submit.mutate()}
                  >
                    {submit.isPending ? "Submitting…" : "Submit for review"}
                  </Button>
                  <p className="text-xs text-muted-foreground">
                    Required documents: PAN card and business proof. Files are limited to PDF, JPEG, or PNG (10 MB each).
                  </p>
                </div>
              </CardContent>
            </Card>
          )}
        </>
      )}
      {!editable && <p className="text-sm text-muted-foreground">Your role can view KYC status but cannot submit documents.</p>}
    </div>
  );
}
