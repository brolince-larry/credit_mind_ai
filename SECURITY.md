# Security

This project is a prototype and has not had a security review. Do not put real applicant data in it.

Known gaps: no single sign-on, two-step sign-in is optional for each user and its secrets are stored
unencrypted, API keys for scripts do not expire, no encryption
settings or data retention rules, request limits are kept per process, someone who knows an account
name can lock it, and a development database with no password that listens on the local
machine only.

To report a vulnerability, use the repository's **Security** tab ("Report a vulnerability") rather than
a public issue.
