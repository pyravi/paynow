from fastapi import APIRouter

from app.api.v1 import (
    access,
    admin,
    auth,
    bbps,
    commissions,
    disputes,
    funding,
    kyc,
    ledger,
    merchant,
    payouts,
    reconciliation,
    reports,
    settlements,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(admin.router)
api_router.include_router(access.router)
api_router.include_router(merchant.router)
api_router.include_router(ledger.router)
api_router.include_router(kyc.router)
api_router.include_router(funding.router)
api_router.include_router(bbps.router)
api_router.include_router(commissions.router)
api_router.include_router(disputes.router)
api_router.include_router(settlements.router)
api_router.include_router(payouts.router)
api_router.include_router(reconciliation.router)
api_router.include_router(reports.router)
