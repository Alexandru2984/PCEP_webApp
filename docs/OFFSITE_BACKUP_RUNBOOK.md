# Offsite database backup security and incident runbook

Status: **ACTIVE on this VPS since 2026-11-29**, using the owner's existing Google
Drive account through the explicit `google-drive-existing-account` profile.

## Current VPS configuration

- Every successful daily `pcep-db-backup.service` run triggers
  `pcep-db-offsite.service` through the installed `20-offsite.conf` drop-in.
- The logical destination is `pcep-drive-crypt:pcep/database/daily`, backed by
  `pcep-drive:pcep-offsite/encrypted`. Contents, filenames and directory names
  below the crypt root are encrypted before upload.
- The profile reuses the operator's existing explicit OAuth client and token with
  `drive` scope. It does not represent this authorization as folder-scoped or as
  a newly issued `drive.file` token. The existing `google-drive` profile remains
  unchanged and rejects broad scope.
- The PCEP config contains only its Drive and crypt remotes. It is stored as
  `/etc/credstore.encrypted/pcep-rclone-config`; systemd decrypts it into a private
  runtime directory for each run. Token refresh does not modify the master config.
- The crypt password and second salt reuse the existing VPS backup encryption
  material. Keep that existing recovery material available when rebuilding the
  PCEP remote; there is no new independently generated key to recover.
- Each run uploads only the newest verified dump and checksum with immutable copy
  operations, downloads both and verifies their SHA-256 before publishing the
  private success marker. It does not delete remote history. Local retention is
  still 30 daily snapshots.
- Activation verification on 2026-11-29 restored the actual Drive download into a
  disposable, network-isolated PostgreSQL container: **308 questions, 1,232 choices
  and 29 migrations**. The production database was not restored or migrated.

Retry the full chain with `sudo systemctl start pcep-db-backup.service`. Inspect
`journalctl -u pcep-db-offsite.service` and
`/var/lib/pcep-db-offsite/last-success` for the completed round-trip. The existing
operations-health publisher continues to fail on missing or stale success.
systemd retries a failed offsite run twice, five minutes apart, before the unit is
marked failed, which covers short Google Drive rate limits.

The dedicated-provider reviews and gates below are retained as historical
requirements for those separate profiles. They do not describe the activated,
owner-authorized existing-account deployment or attest additional provider controls.

## Historical CISO review — 2026-10-05, R2 profile reviewed 2026-10-07, Drive profile reviewed 2026-10-13

### Threat model

The top three STRIDE risks, ordered by likelihood multiplied by impact, are:

1. **Information disclosure — high impact.** A raw backend or leaked rclone config
   and crypt material could expose the full database dump. The live database
   currently has zero Django users and zero server-side sessions, but its schema can
   later contain usernames, email addresses, password hashes and session data. Loss
   of the only crypt recovery copy would instead destroy off-host recoverability.
2. **Denial of service — medium likelihood.** Expired/revoked credentials, provider
   outage or a Google Drive remote left on rclone's retiring shared OAuth client can
   silently eliminate the off-host recovery point unless failure reaches an operator.
3. **Tampering — high impact.** Compromised storage credentials could replace or
   delete remote objects. Client-side encryption protects confidentiality, not
   availability; provider versioning or object lock and independent alerts are
   still required.

Spoofing is reduced by a dedicated least-privilege provider credential. Repudiation
requires provider audit logs retained outside the bucket/account. Elevation of
privilege is limited by the non-root systemd service and read-only host paths.

### Blast radius and cost

The 2026-10-05 live aggregate is zero Django users, zero Django sessions, 308
questions and 1,232 choices. Current disclosure would expose the complete question
bank and schema, not browser-local learner progress. Worst case after future account
use is every database record, account identifier, password hash and active session.
The affected-user count is currently zero and must be recalculated before activation
if accounts or server-side learner data are added.

A defensible annual loss expectancy cannot be calculated from the available inputs:
there is no incident-frequency, revenue-impact, response-cost or contractual data.
Do not substitute an invented monetary estimate; record those inputs before a vendor
approval decision.

### Detection

Target MTTD is under 24 hours. The scheduled job fails on stale local backup, remote
diagnostics, unencrypted configuration, transfer errors or round-trip checksum
mismatch. Journal entries alone are not detection. Current MTTD is therefore
unbounded until an independent monitor pages an operator when the service fails or
fails to update its atomic success marker within 24 hours. Automatic activation is
blocked until that alert and its owner are documented and tested.

### Response

For an alert or suspected compromise:

1. Mask `pcep-db-offsite.service` and remove the PCEP backup `OnSuccess` drop-in; do
   not delete local backups or remote evidence.
2. Preserve the relevant systemd journal and provider audit log with UTC timestamps.
3. Revoke the provider token. If the rclone config or crypt passwords may be exposed,
   treat every remote dump as disclosed and rotate both crypt secrets before the next
   upload.
4. Inventory current `auth_user` and `django_session` counts without exporting row
   contents. Reset administrator passwords and invalidate sessions when those tables
   are non-empty or exposure cannot be excluded.
5. Verify all local checksums and run `make verify-database-restore`. Restore only
   into an isolated database, never over production during investigation.
6. Create a new dedicated remote path and credential. Do not reuse the suspected
   destination or encryption key.
7. Determine whether personal data was exposed, start the notification clock when
   awareness is established, and record the incident decision and evidence.
8. Tabletop this sequence before activation and after any provider/key change.

### Regulatory window

No current learner PII is stored server-side. If future database contents include
personal data, GDPR notification to the supervisory authority may be required within
72 hours of awareness when the breach is likely to risk individuals, as specified by
[GDPR Article 33](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/).
Contractual, national and provider-notification duties still require case-specific
review. No claim of SOC 2, ISO 27001, HIPAA or payment-card scope is made.

### Vendor and supply chain

No new vendor is approved by this change. The reviewed Google Drive candidate
requires a dedicated OAuth client and the exact `drive.file` scope; rclone's shared
client is being retired during 2026 and is rejected. Google Drive still lacks an
Object-Lock-style immutability control for this design, so a credential able to
write the backup can also remove it. The operator's current R2 remote is likewise
blocked: it is shared, raw S3 storage with unknown credential scope and no dedicated
PCEP crypt wrapper.

Cloudflare's official controls make a **new**, PCEP-only R2 bucket a technically
eligible candidate, but not an approved destination. It must be created in the
[EU jurisdiction](https://developers.cloudflare.com/r2/reference/data-location/)
rather than with a best-effort location hint, use a
[bucket-scoped Object Read & Write token](https://developers.cloudflare.com/r2/api/tokens/),
and protect the encrypted prefix with a native
[R2 Bucket Lock](https://developers.cloudflare.com/r2/buckets/bucket-locks/). R2
does not implement the standard S3 versioning or S3 Object Lock interfaces, so do
not claim either control; record the native Bucket Lock rule instead. Cloudflare
[Audit Logs](https://developers.cloudflare.com/r2/platform/audit-logs/) cover
configuration changes, not object access.
[Data Access Logs](https://developers.cloudflare.com/r2/buckets/data-access-logs/)
are best-effort, incomplete and generally available only for buckets without a
jurisdiction, so they cannot replace the independent missed-success alert. The DPA,
subprocessor decision and account terms still require owner review.

**Verdict: 🔴 BLOCK activation.** Mitigate the gates below, repeat this review, then
perform a manually observed first upload and restore before installing the automatic
`OnSuccess` trigger.

## Activation gates

- Create a PCEP-only provider bucket/folder and least-privilege credential.
- Create an rclone `crypt` remote wrapping a non-root PCEP-only backend path.
- Explicitly use standard filename encryption, directory-name encryption, a strong
  password and a distinct second salt.
- Store the crypt recovery material in an independently controlled offline secret
  store; losing it makes every remote backup unrecoverable.
- Enable and verify provider versioning or object lock plus independently retained
  access/audit logs. If Google Drive is chosen despite lacking an immutability gate,
  record explicit availability-risk acceptance and keep another independently
  controlled recovery copy; Drive alone does not satisfy this control.
- Configure an independent failure/missed-success alert with a named responder and
  MTTD under 24 hours; run a real alert test.
- Review the provider DPA, subprocessors and data region.
- Run `make offsite-backup-preflight` and a manually observed first
  `make offsite-backup` followed by `make verify-database-restore`.
- Tabletop the response steps above and record the date and participants.

## Reviewed Cloudflare R2 candidate profile

This profile narrows the acceptable R2 design; it does not authorize bucket creation
or upload. Record screenshots or exported settings without secret values for every
item before changing the verdict:

- Create a new private bucket for PCEP with **EU jurisdiction** at creation. A
  Western/Eastern Europe location hint is not equivalent. Jurisdiction cannot be
  changed later. Keep `r2.dev` access and custom public domains disabled.
- Create an R2 **Object Read & Write** token scoped only to that bucket. Do not put an
  Admin token or a token able to create/delete buckets or edit Bucket Lock rules on
  the application host. Set an expiry/rotation date and a named owner.
- Add a native R2 Bucket Lock rule for the physical `encrypted/` prefix with at least
  30 days of age-based retention. This matches the clear prefix in the backend
  remote; names below it are encrypted by rclone. Verify the rule using an account
  identity separate from the host token, and record its rule ID and retention.
- Retain Cloudflare account audit evidence outside the bucket and alert a named
  operator on bucket deletion, visibility/lifecycle changes, token changes and
  Bucket Lock changes where the account tooling exposes them. Independently alert
  when `/var/lib/pcep-db-offsite/last-success` is older than 24 hours; provider logs
  alone do not satisfy this gate.
- Review and record the current Cloudflare DPA, subprocessors, billing/retention
  impact and account-recovery/MFA controls. A 30-day Bucket Lock can increase storage
  and prevents overwrite/deletion while its rule applies.

Build the dedicated config interactively and store only the resulting mode-`0600`
file. The required shape is shown below with placeholders; do not commit a populated
copy. Cloudflare R2's
[S3 compatibility table](https://developers.cloudflare.com/r2/api/s3/api/) marks
ACL headers, bucket versioning and standard S3 Object Lock as unsupported, so no
`acl` option is specified. `no_check_bucket` prevents rclone from attempting bucket
creation and supports the least-privilege host token.

```ini
[pcep-r2-eu]
type = s3
provider = Cloudflare
access_key_id = <DEDICATED_BUCKET_SCOPED_ACCESS_KEY_ID>
secret_access_key = <DEDICATED_SECRET_ACCESS_KEY>
endpoint = https://<ACCOUNT_ID>.eu.r2.cloudflarestorage.com
region = auto
no_check_bucket = true

[pcep-r2-crypt]
type = crypt
remote = pcep-r2-eu:<PCEP_ONLY_BUCKET>/encrypted
password = <RCLONE_OBSCURED_STRONG_PASSWORD>
password2 = <RCLONE_OBSCURED_DISTINCT_SECOND_SALT>
filename_encryption = standard
directory_name_encryption = true
```

The two crypt values must be generated independently through rclone's supported
configuration flow. Rclone's obscured representation is not a secret-management
control; protection comes from the encrypted systemd credential and the separate
offline recovery copy. The environment destination remains below the wrapper:

```text
PCEP_OFFSITE_REMOTE=pcep-r2-crypt:pcep/database/daily
PCEP_OFFSITE_BACKEND_PROFILE=cloudflare-r2-eu
```

## Reviewed Google Drive candidate profile

This profile makes a future Google Drive configuration fail closed but does not
activate or approve it. Rclone's [Google Drive documentation](https://rclone.org/drive/)
states that the shared client ID is being retired during 2026 and describes
`drive.file` as access only to files and folders created by the application. Create
a dedicated OAuth client in a dedicated Google Cloud project, enable only the Drive
API, secure the Google account with phishing-resistant MFA and review its recovery
methods. Do not reuse a broad operator rclone config, a service account, Shared
Drive, pre-existing folder ID or full `drive` scope.

Build the remote interactively so rclone creates and can refresh its OAuth token.
The validator accepts exactly the five Drive fields below and rejects a blank custom
client, any scope other than `drive.file`, missing token, extra remote or backend
option, service-account material, Shared Drive behavior and `root_folder_id`. The
physical `pcep-offsite/encrypted` folder must be created through this OAuth client;
the destination below it is handled through the crypt wrapper.

```ini
[pcep-drive]
type = drive
client_id = <DEDICATED_OAUTH_CLIENT_ID>
client_secret = <DEDICATED_OAUTH_CLIENT_SECRET>
scope = drive.file
token = <RCLONE_MANAGED_OAUTH_TOKEN>

[pcep-drive-crypt]
type = crypt
remote = pcep-drive:pcep-offsite/encrypted
password = <RCLONE_OBSCURED_STRONG_PASSWORD>
password2 = <RCLONE_OBSCURED_DISTINCT_SECOND_SALT>
filename_encryption = standard
directory_name_encryption = true
```

Rclone's [crypt documentation](https://rclone.org/crypt/) explains that config
password values are only lightly obscured, that the distinct second salt is
recommended and that losing the password/salt loses recovery. Store a separately
encrypted offline copy of the complete config and its encryption password outside
both this host and Google Drive. The systemd credential protects the host copy at
rest; it is not the independent recovery copy. The runtime config remains writable
inside private tmpfs so rclone can refresh OAuth tokens, and is discarded after the
job.

Google receives ciphertext, encrypted names, object sizes/times and account/access
metadata. Drive trash or version history is not immutable backup retention: the
same OAuth identity can delete the files it created. Before activation, review the
app's OAuth consent/testing status, Google terms/privacy and any applicable data
processing requirements, record the account owner and recovery route, and either
add an independently protected copy or explicitly accept this availability gap.

Use this candidate only for manual preflight and a manually observed first
round-trip until every activation gate is closed:

```bash
PCEP_OFFSITE_REMOTE=pcep-drive-crypt:pcep/database/daily \
OFFSITE_BACKEND_PROFILE=google-drive \
OFFSITE_RCLONE_CONFIG=/secure/staging/pcep-rclone.conf \
  make offsite-backup-preflight
```

The eventual root-owned environment file must contain both non-secret selectors:

```text
PCEP_OFFSITE_REMOTE=pcep-drive-crypt:pcep/database/daily
PCEP_OFFSITE_BACKEND_PROFILE=google-drive
```

## Safe configuration and operation

The environment file contains only the crypt remote path, not credentials:

```text
PCEP_OFFSITE_REMOTE=pcep-r2-crypt:pcep/database/daily
PCEP_OFFSITE_BACKEND_PROFILE=cloudflare-r2-eu
```

Store it as root-owned mode `0600` at `/etc/pcep/offsite-backup.env`. Create a
minimal PCEP-only rclone configuration containing only the dedicated backend and its
crypt wrapper. Manual commands require its explicit path and mode `0600`; they never
fall back to the operator's multi-application config. The systemd service loads an
encrypted credential from `/etc/credstore.encrypted/pcep-rclone-config`, copies it to
a private runtime tmpfs for the duration of the job, and never reads the operator's
config. Keep an independently controlled encrypted recovery copy: the host-bound
systemd credential alone cannot recover backups after total host loss.

Before upload, the script requires a real mode-`0600` config owned by the service
user and checks the complete redacted configuration. The `cloudflare-r2-eu` profile
allows exactly the crypt and backend remotes and rejects options outside the reviewed
shape. It requires the Cloudflare S3 provider, a 32-hex-account EU jurisdiction
endpoint, `region = auto`, `no_check_bucket = true`, static credentials, no ambient
authentication or session token, and exactly `bucket-name/encrypted` as the physical
backend path. The `google-drive` profile instead requires exactly two remotes, a
custom OAuth client, `drive.file`, an interactive token and the exact
`pcep-offsite/encrypted` physical path, with no service-account, root-folder or
Shared Drive options. Both profiles require standard filename encryption, directory
encryption and both crypt secrets. Absolute paths, empty or repeated segments,
traversal and self-wrapping crypt remotes are rejected. Any rclone diagnostic fails
the run, including a shared-Google-client retirement notice.

These local checks prove configuration shape, not Cloudflare control-plane state.
They cannot prove that the token is bucket-scoped, the named bucket was created with
EU jurisdiction, public access is disabled or the Bucket Lock exists. Preserve and
review the provider evidence for those gates separately.

The job selects the newest private backup/checksum pair, verifies all complete local
pairs and rejects a scheduled backup older than six hours. It uploads with immutable
`copyto` operations, uploads the checksum marker last, downloads both objects through
the crypt remote into a private temporary directory, verifies SHA-256 and verifies
the local source again. Only then does it atomically update a mode-`0600` success
marker for the independent monitor. It never runs `sync`, `delete`, `deletefile` or
`purge`, and does not implement remote retention. Automatic execution is chained to
a successful local backup via a separately installed systemd `OnSuccess` drop-in;
there is no independent timer that can report success for yesterday's dump.

Only after all activation gates pass:

```bash
PCEP_OFFSITE_REMOTE=pcep-r2-crypt:pcep/database/daily \
OFFSITE_BACKEND_PROFILE=cloudflare-r2-eu \
OFFSITE_RCLONE_CONFIG=/secure/staging/pcep-rclone.conf \
  make offsite-backup-preflight
PCEP_OFFSITE_REMOTE=pcep-r2-crypt:pcep/database/daily \
OFFSITE_BACKEND_PROFILE=cloudflare-r2-eu \
OFFSITE_RCLONE_CONFIG=/secure/staging/pcep-rclone.conf make offsite-backup

sudo install -d -m 0700 -o root -g root /etc/pcep
sudo install -d -m 0700 -o root -g root /etc/credstore.encrypted
sudo install -m 0600 -o root -g root /path/to/offsite-backup.env \
  /etc/pcep/offsite-backup.env
sudo systemd-creds encrypt --name=rclone.conf \
  /secure/staging/pcep-rclone.conf \
  /etc/credstore.encrypted/pcep-rclone-config
sudo install -m 0644 ops/systemd/pcep-db-offsite.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start pcep-db-offsite.service

# Only after the manual service, alert and missed-heartbeat checks pass:
sudo install -d -m 0755 /etc/systemd/system/pcep-db-backup.service.d
sudo install -m 0644 ops/systemd/pcep-db-backup.service.d/20-offsite.conf \
  /etc/systemd/system/pcep-db-backup.service.d/20-offsite.conf
sudo systemctl daemon-reload
```

Inspect the first run with `journalctl -u pcep-db-offsite.service`. Confirm a success
heartbeat and a failure page before installing the `OnSuccess` drop-in. The health
monitor reads `/var/lib/pcep-db-offsite/last-success` without exposing its private
fields. The tracked operations-health service begins failing closed on 2026-10-27
when that marker is missing, malformed or older than 24 hours; its generic public
state is checked by the manually dispatched external smoke. This is a
machine-readable missed-success signal, not an automatic human notification. Remove the
plaintext staging config after its offline recovery copy and encrypted systemd
credential have both been verified.
