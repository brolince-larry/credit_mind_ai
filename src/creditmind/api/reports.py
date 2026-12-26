"""Payment receipts, loan statements and portfolio reports."""
from datetime import date
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Response

from creditmind.api.csv_export import as_csv
from creditmind.lending import reports


def add_report_routes(app: FastAPI, may, audit_store, notice_settings: dict) -> None:
    signed_in = [Depends(may("view"))]

    def heading(audit, application_id: int) -> dict:
        """Who issues the document and who it is for."""
        return {"lender": notice_settings.get("lender", ""), "contact": notice_settings.get("contact", ""),
                "example": notice_settings.get("example", True), "issued_on": date.today(),
                "customer_name": audit.customer_name(application_id)}

    @app.get("/v1/payments/{payment_id}/receipt", dependencies=signed_in)
    def receipt(payment_id: UUID, audit=Depends(audit_store)):
        loan_id = audit.loan_of_payment(payment_id)
        found = reports.receipt(audit.get_loan(loan_id), payment_id) if loan_id else None
        if found is None:
            raise HTTPException(404, "No such payment.")
        return found | heading(audit, found["application_id"])

    @app.get("/v1/loans/{loan_id}/statement", dependencies=signed_in)
    def statement(loan_id: UUID, audit=Depends(audit_store)):
        loan = audit.get_loan(loan_id)
        if loan is None:
            raise HTTPException(404, "No such loan.")
        return reports.statement(loan) | heading(audit, loan["application_id"])

    @app.get("/v1/reports/portfolio", dependencies=signed_in)
    def portfolio(start: date | None = Query(None, alias="from"), end: date | None = Query(None, alias="to"),
                  audit=Depends(audit_store)):
        today = date.today()
        first, last = reports.default_period(today)
        start, end = start or first, end or last
        try:
            reports.check_period(start, end)
        except ValueError as error:
            raise HTTPException(400, str(error))
        payments, income = audit.money_movements()
        return reports.portfolio_report(audit.list_loans(), payments, income, start, end, today)

    @app.get("/v1/reports/loans.csv", dependencies=signed_in)
    def loan_book(audit=Depends(audit_store)):
        return Response(as_csv(reports.loan_rows(audit.list_loans()), reports.LOAN_COLUMNS), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="loan-book.csv"'})
