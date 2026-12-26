# Applicant rights

Applicants have no login. A loan officer records these on their behalf.

| Right | How it works | What it does not do |
|---|---|---|
| Consent | Each assessment needs the reference of a signed consent form. After withdrawal that reference is refused | It does not hold the form, or check that it exists |
| Explanation | A printable notice with the officer's own explanation and the points the tool flagged; a copy is kept | Notices are not sent; print or save and deliver them yourself |
| Review | Recorded after a decision. Someone who has not decided that application must decide, even after reassessment | No deadline reminders; the lender needs at least two officers |
| Erasure | The database owner removes personal data; who decided what and when remains | Backups taken earlier still contain the data |

Notice wording is in [config/notice.toml](../config/notice.toml) and
[notice.py](../src/creditmind/decision/notice.py). It is example wording: a lawyer must approve it, then
set `example = false`.

The points "the tool flagged" describe the model's estimate, not the officer's reasoning. The officer's
explanation is the reason for the decision. Internal decision notes are never copied into a notice.

## Erasing

```powershell
python scripts/purge_data.py --application 100002 --reason "erasure request 14"        # preview
python scripts/purge_data.py --application 100002 --reason "erasure request 14" --yes  # cannot be undone
python scripts/purge_data.py --older-than-days 2555 --reason "retention period over"   # preview
```

In containers: `docker compose run --rm init python scripts/purge_data.py ...`

How long to keep records is a legal question with no default here. Check what the law requires you to
**keep** before erasing anything.

## Still needed

Legal review of consent and notice wording, a data protection impact assessment, a named data protection
contact, and a written procedure for answering access and correction requests.

## Name and phone

The customer page stores a name and phone number. Each change is kept, searches are sent in the request body
so they stay out of server logs, and erasing an applicant removes them.
