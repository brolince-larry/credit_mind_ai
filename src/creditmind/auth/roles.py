"""Who may do what. One table, so it can be read and reviewed in one place."""

OFFICER, FINANCE, COLLECTIONS, AUDITOR, ADMIN = "officer", "finance", "collections", "auditor", "admin"
ROLES = (OFFICER, FINANCE, COLLECTIONS, AUDITOR, ADMIN)

PERMISSIONS = {
    "view": {OFFICER, FINANCE, COLLECTIONS, AUDITOR},  # applications and loans
    "assess": {OFFICER},                               # assess, decide, offer, applicant requests
    "disburse": {FINANCE},                             # open a loan from an accepted offer
    "payments": {FINANCE},                             # record and reverse money received
    "collect": {COLLECTIONS},                          # contact notes, promises, disputes
    "approve_phone": {OFFICER, FINANCE},               # a second person for a change of phone
    "fraud": {FINANCE, AUDITOR},                        # review warning flags
    "staff": {ADMIN},                                  # see and disable accounts; no lending data
}


def permissions_of(role: str) -> list[str]:
    return sorted(name for name, roles in PERMISSIONS.items() if role in roles)
