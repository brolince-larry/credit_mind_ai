"""The dashboard, and the counts shown beside the menu."""
from datetime import date

from fastapi import Depends, FastAPI, Query

from creditmind.auth.roles import PERMISSIONS
from creditmind.governance.report import gaps
from creditmind.lending.dashboard import dashboard


def add_dashboard_routes(app: FastAPI, may, audit_store, model: str, mpesa_mode: str,
                         fairness: dict | None) -> None:
    signed_in = [Depends(may("view"))]
    # None until the audit has been built; never "passed" by default
    material = None if fairness is None else sum(g["material"] for g in gaps(fairness["groups"]))

    @app.get("/v1/dashboard", dependencies=signed_in)
    def figures(days: int = Query(30, ge=7, le=365), audit=Depends(audit_store)):
        payments, income = audit.money_movements()
        result = dashboard(audit.dashboard_assessments(2 * days), audit.list_loans(), payments, income, days,
                           date.today())
        # only what this request really checked: it reached the database to get here
        return result | {"system": {"model_version": model, "mpesa": mpesa_mode}, "fairness_gaps": material}

    @app.get("/v1/badges")
    def badges(user=Depends(may("view")), audit=Depends(audit_store)):
        counts = audit.overview(30)
        extra = {}
        if user.role in PERMISSIONS["fraud"]:
            extra["fraud"] = sum(not flag["review"] for flag in audit.fraud_flags())
        return extra | {"awaiting": counts["awaiting"], "reviews": counts["open_reviews"],
                "overdue": sum(x["status"] == "in_arrears" for x in audit.list_loans()),
                "phones": len(audit.pending_phone_changes())}
