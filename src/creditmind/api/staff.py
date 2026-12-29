"""Managing staff accounts, and what each person has done. Administrators only.

Figures and history name customer numbers, never a customer's name, phone or ID.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from creditmind.auth.passwords import hash_password
from creditmind.auth.roles import ROLES
from creditmind.lending.performance import by_month, summarise

Role = Literal["officer", "finance", "collections", "auditor", "admin"]
assert set(Role.__args__) == set(ROLES)


class NewStaff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{2,39}$")
    role: Role
    password: str = Field(max_length=200)  # temporary: replaced at first sign-in


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role


def add_staff_routes(app: FastAPI, may, audit_store) -> None:
    administrator = may("staff")

    def not_yourself(username: str, user, what: str) -> None:
        # so there is always an administrator left, and nobody widens their own access
        if username == user.name:
            raise HTTPException(409, f"You cannot {what} your own account.")

    def done(found: bool) -> Response:
        if not found:
            raise HTTPException(404, "No account of that name.")
        return Response(status_code=204)

    @app.get("/v1/staff", dependencies=[Depends(administrator)])
    def staff(audit=Depends(audit_store)):
        return audit.list_users()

    @app.post("/v1/staff", status_code=201)
    def create(body: NewStaff, user=Depends(administrator), audit=Depends(audit_store)):
        try:
            hashed = hash_password(body.password)
        except ValueError as error:
            raise HTTPException(400, str(error))
        if not audit.add_user(body.username, hashed, body.role, actor=user.name, must_change=True):
            raise HTTPException(409, "That name is taken. Names of deleted accounts are not reused.")
        return {"username": body.username, "role": body.role}

    @app.post("/v1/staff/{username}/role", status_code=204)
    def change_role(username: str, body: RoleChange, user=Depends(administrator), audit=Depends(audit_store)):
        not_yourself(username, user, "change the role of")
        return done(audit.set_role(username, body.role, user.name))

    @app.post("/v1/staff/{username}/disable", status_code=204)
    def disable(username: str, user=Depends(administrator), audit=Depends(audit_store)):
        not_yourself(username, user, "disable")
        return done(audit.disable_user(username, user.name))

    @app.delete("/v1/staff/{username}", status_code=204)
    def remove(username: str, user=Depends(administrator), audit=Depends(audit_store)):
        not_yourself(username, user, "delete")
        return done(audit.remove_user(username, user.name))

    def figures(audit, days: int, username: str | None = None) -> tuple[list[dict], list[dict]]:
        """The accounts asked for with their figures, and the actions behind them."""
        since = datetime.now(timezone.utc) - timedelta(days=days)
        actions = audit.staff_actions(since, username)
        mine: dict[str, list] = {}
        for row in actions:
            mine.setdefault(row["actor"], []).append(row)
        loans, approvers, seen = audit.list_loans(), audit.loan_approvers(), audit.last_sign_ins()
        people = [
            account | {"last_sign_in": seen.get(account["username"])}
            | summarise(account["username"], mine.get(account["username"], []), loans, approvers)
            for account in audit.list_users() if username is None or account["username"] == username
        ]
        return people, actions

    @app.get("/v1/staff-performance", dependencies=[Depends(administrator)])
    def performance(days: int = Query(90, ge=7, le=3650), audit=Depends(audit_store)):
        return {"days": days, "people": figures(audit, days)[0]}

    @app.get("/v1/staff/{username}/record", dependencies=[Depends(administrator)])
    def record(username: str, days: int = Query(90, ge=7, le=3650), audit=Depends(audit_store)):
        people, actions = figures(audit, days, username)
        if not people:
            raise HTTPException(404, "No account of that name.")
        # the chart always shows six months, whatever period the figures cover
        half_year = audit.staff_actions(datetime.now(timezone.utc) - timedelta(days=190), username)
        return people[0] | {
            "days": days,
            "monthly": by_month(half_year, date.today()),
            "history": [{k: row[k] for k in ("at", "action", "application_id", "detail")} for row in actions[:200]],
            "history_total": len(actions),
        }
