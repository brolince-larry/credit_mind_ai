# Security

This project is a prototype and has not had a security review. Do not put real applicant data in it.

Known gaps: no single sign-on or multi-factor sign-in, API keys for scripts do not expire, no encryption
settings or data retention rules, no request rate limiting (only account lockout, which someone who
knows a name can trigger), and a development database with no password that listens on the local
machine only.

To report a vulnerability, use the repository's **Security** tab ("Report a vulnerability") rather than
a public issue.
