"""Fairness and governance: the model's audit and how decisions are going."""
from fastapi import Depends, FastAPI, Query

from creditmind.governance import report


def add_governance_routes(app: FastAPI, may, audit_store, model: str, fairness: dict | None) -> None:
    @app.get("/v1/governance", dependencies=[Depends(may("view"))])
    def governance(days: int = Query(90, ge=7, le=365), audit=Depends(audit_store)):
        assessments = audit.governance_assessments(days)
        return {
            "model_version": model, "days": days, "audit": fairness,
            "gaps": report.gaps(fairness["groups"]) if fairness else [],
            "by_age": report.by_age(assessments), "overrides": report.overrides(assessments),
        }
