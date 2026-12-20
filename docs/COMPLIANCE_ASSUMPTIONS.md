# Compliance assumptions (to confirm with finance and legal)

Nothing here is legal advice. These must be confirmed before handling real funds or data.

1. The platform's legal position on holding or moving money is undecided. The ledger models entitlement, not custody.
2. BBPS access requires a relationship with an authorised BBPS operating unit or partner. No provider is selected.
3. Cash funding stays disabled until an authorised collection and reconciliation process exists.
4. KYC (PAN, bank account) must use authorised verification providers, with recorded consent.
5. Personal data handling must be checked against India's data protection requirements; retention and deletion rules are undefined.
6. Accounting treatment of prefunding, merchant liabilities, provider settlements, commissions and fees needs sign-off.
7. Sprint 6 commission and settlement postings are implementation defaults, not finance/legal approval. Do not enable live money movement until the applicable account mappings, rates, fee treatment, approval evidence and payout controls are signed off.
8. The BBPS adapter is mock-only. A production partner, provider-specific authentication/webhook verification, data-retention terms and certification have not been selected or tested.
