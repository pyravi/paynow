# ADR 0001: Modular monolith

Status: accepted. One deployable FastAPI service with strict module boundaries (own models, services, repositories, routes, tests).
Why: a small team, relational consistency for money, no operational burden of microservices or Kubernetes.
Rule: modules call each other only through service interfaces; only the ledger service changes balances.
Revisit when a module needs independent scaling or ownership.
