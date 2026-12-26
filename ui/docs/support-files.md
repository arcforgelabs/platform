# Files on support replies

A customer can attach one PDF or plain text file (`.pdf`, `.txt`, `.log`) of up
to 10 MB to a support reply. The code is in
[support-files.ts](../worker/support-files.ts).
[Issue 2397](https://github.com/arcforgelabs/platform/issues/2397) holds the
requirements.

**The feature is off.** It needs `SUPPORT_FILES = "true"` and a
`SUPPORT_FILE_SCANNER` service binding. With either one missing, the console
offers images only and the file routes answer 404. No configuration in this
repo sets them.

## What happens to a file

1. The Worker checks sign-in, account, requester and agent access. The request
   must be linked to the Platform inbox in Chatwoot.
2. It holds the file in memory. It checks the size, name, declared type and
   contents. It refuses a locked PDF, because no scanner can read one.
3. It sends the bytes to the scanner. Only a `clean` result goes on.
4. It records the file's details, then posts the file to Chatwoot.
5. After Chatwoot confirms, the reply appears in the console.

If an answer is lost, the browser keeps the file. A retry uses the same request
ID, and the Worker first looks in Chatwoot for the earlier send. If the file is
absent, the Worker sends it again only after 15 minutes. A reply found on a
retry keeps the time of its first send. It does not reopen a request that staff
answered or closed after that time.

The 10 MB limit covers most scanned documents. It is below Chatwoot's 40 MB
default. It also leaves room in the Worker's 128 MB of memory, which holds the
form and the decoded file at the same time.

## Downloads

`GET /api/accounts/:id/tickets/:t/files/:f` runs every access check again. It
then reads the Chatwoot message again. It refuses a message that is private,
deleted, or not the one that was sent. Chatwoot's signed links never reach the
browser. The console link has no secret in it, so it needs no expiry date:
access ends when the person's access ends.

The answer always asks the browser to save the file, with `nosniff` and a
sandbox policy.

## Retention

| Data | Place | Kept until |
| --- | --- | --- |
| File before a clean scan | Worker memory | The request ends |
| Sent file | Chatwoot | The message is deleted there |
| Name, size, type, hash, scan engine | `support_files` | The reply or ticket is deleted |
| Details of an unconfirmed upload | `support_files` | One day |

An unconfirmed upload can still be in Chatwoot if its answer was lost and the
customer did not retry. Staff can see it there. After one day the Worker no
longer knows about that send, so a retry from a page left open sends a second
copy. The daily removal also runs when the feature is off.

## Scanner interface

`POST /v1/scan` on the bound service. The body is the raw file. The headers are
`content-type` and `x-content-sha256`. The scanner does not get the file name,
customer, account or request.

```json
{ "verdict": "clean", "engine": "clamav 1.4 / 27850", "sha256": "<same hash>" }
```

`verdict` is `clean`, `infected` or `unscannable`. The scanner must answer
`unscannable` for a file that it did not read in full. The Worker treats a
different hash, an unknown verdict, an error, or no answer in 60 seconds as "not
scanned", and sends nothing.

## Recommended scanner

Run ClamAV in a Cloudflare Container behind a private Worker service binding.

| Option | Cost | Privacy | Limits |
| --- | --- | --- | --- |
| **ClamAV in a Container** | About US$27 a month always on, plus CPU time. Less if it sleeps. | Files stay in our Cloudflare account. | We maintain it. It mostly finds known malware. |
| ClamAV on the Chatwoot server | No new bill if the server has 3 to 4 GB of free memory. | Files stay on our server. | It needs a new private route and shares memory with Chatwoot. |
| Cloudflare malicious upload detection | Enterprise plan with a paid add-on. | Cloudflare scans the request. | It sets firewall fields, so it needs an adapter for this interface. |
| Outside scanning service | Differs by service. | Customer files go to another company. | It needs a contract and a privacy review. |

The US$27 is for a `standard-1` Container (4 GiB of memory, 8 GB of disk) over
30 days, at [Cloudflare's prices](https://developers.cloudflare.com/containers/platform/pricing/)
on 25 December 2026. [ClamAV](https://docs.clamav.net/manual/Installing/Docker.html)
asks for 3 to 4 GB. A sleeping Container must load its signatures before the
first scan. Measure that time against the 60 second limit before you choose
sleep. Update the signatures every day.

A clean scan does not prove that a file is safe. Staff should still open files
with care.

## Before you turn it on

- Build the scanner. Prove it with a clean file, the EICAR test file, a locked
  PDF, a 10 MB file and a stopped scanner.
- Send several 10 MB files at the same time to a test Worker. One upload holds
  more than one copy in memory, and uploads can share the 128 MB.
- Prove an upload and a download against the real desk. The bridge defaults to
  Chatwoot Cloud. If the desk sends downloads to another host, set
  `SUPPORT_FILE_STORAGE_ORIGIN` to that exact origin.
- On our own Chatwoot server, `/rails/active_storage` is behind staff Access.
  The Worker sends no Access credentials now, so downloads fail there until a
  reviewed route exists.
- Check who can open files in Chatwoot, and how long it and its backups keep
  them.
- Apply migration 0055 (Postgres 31).
