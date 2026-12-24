# Operations Runbook

This project is deployed as a Dockerized Django API behind system nginx, with a
static Vite build served from `/var/www/pcep/frontend`.

## Daily Checks

```bash
make status
make production-smoke
DJANGO_SETTINGS_MODULE=pcep_project.test_settings backend/.venv/bin/python backend/manage.py audit_questions --fail-on-warnings
```

## First-time volume bootstrap

Compose treats persistent data as externally managed so even
`docker compose down -v` cannot delete it. Create the configured volume names
once before the first start (the commands are idempotent):

```bash
docker volume create pcep_webapp_postgres_data
```

The default comes from `.env.example`; create the matching name instead when
`PCEP_POSTGRES_VOLUME` is changed. The API has no uploads, serves no files from
its container, and receives no persistent filesystem mount. Previously created
static/media volumes are deliberately left untouched for rollback but are no
longer attached. Create `.env` from `.env.example` for Django and `.env.db` from
`.env.db.example` for the database container. Both must be mode 0600. `PCEP_APP_DB`,
`PCEP_APP_USER` and `PCEP_APP_PASSWORD` in `.env.db` must match the three
`POSTGRES_*` application values in `.env`; the administrator password must differ.

## Local Verification

```bash
make install
make test
make audit
make django-check
make compose-build
make audit-image
make compose-build-frontend
bash scripts/check_postgres_container.sh
make audit-db-image
```

`make test` runs the local SQLite-backed backend test suite plus the frontend
unit/lint/format/build checks. CI runs the backend suite against PostgreSQL.
The pinned image scans cover the backend's Debian/Python packages and the database's
Alpine packages, and fail on fixable HIGH/CRITICAL findings. Unfixed vendor findings
remain visible in a full Trivy report and are reviewed separately rather than
permanently breaking CI. Each audit resolves the requested image to its immutable
ID, exports that exact image to a private temporary archive, and gives the scanner
only the archive and its cache. Never mount the Docker daemon socket into the
scanner: socket access is equivalent to privileged control of the host. The
PostgreSQL runtime validator gives its disposable container and synthetic-data
volume a fresh 128-bit run token and matching ownership label. Its exit trap
re-inspects the label, validates the full container ID and exact volume name, then
removes only those proven resources. A pre-existing same-named resource is refused,
not deleted, and an otherwise successful check becomes a failure unless final label
queries prove that no owned container or volume remains. The validator publishes no
port and never mounts the production data volume; after an interrupted manual run,
locate remnants only with the exact
`com.pcep.postgres-hardening-check` label and inspect them before removal.

The PostgreSQL runtime check builds the reviewed image,
starts a disposable cluster with the production restrictions, writes data, verifies
the kernel controls and read-only root, restarts it and verifies persistence.
The runtime base pins both Python 3.12.15 and the official multi-architecture
image digest. The runtime stage applies current Debian updates so a versioned
upstream image cannot leave newly fixed packages behind between image rebuilds.
Update the Python version and digest together only after rebuilding, scanning and
running the backend suite. Test code, pytest configuration and development
requirements are excluded from the production build context. Production and
development Python installs use committed transitive locks with SHA-256 hashes;
the Docker build verifies the production lock once while collecting wheels and
again during its network-free runtime install. After intentionally changing an
input `.in` manifest, install the development lock and run `make lock-backend`,
then review both `.txt` lock diffs and repeat the audit and image build. CI reruns
`pip-compile` with the pinned Python and `pip-tools` versions, restricts resolution
to binary distributions and rejects either lock if regeneration changes it.

`make audit-secrets` creates a mode-0700 temporary tree containing only paths known
to Git plus a text rendering of all reachable commit history. It deliberately
excludes ignored/untracked operator files such as `.env`, rclone configuration,
backup data and `.claude/`. The digest-pinned Trivy secret scanner runs against that
tree without network access, capabilities or a writable root filesystem. Repository
`trivy.yaml`, ignore files and secret-rule configuration cannot suppress their own
finding: the scanner starts in `/`, outside the read-only target mounted at
`/workspace`, so target files are data rather than scanner configuration. The
command refuses shallow clones; the CI ops checkout therefore fetches full history.
Scanner output redacts matched values. Treat a finding as exposed even if a later
commit removes it, rotate the credential first, then purge history only through a
separately reviewed procedure.

`make audit-misconfig` applies the immutable scanner's embedded HIGH/CRITICAL
infrastructure checks to the same current tracked-file boundary. It does not include
Git history because configuration findings concern the candidate tree rather than
past secret exposure. The container is read-only, unprivileged, networkless and has
no Docker socket. Empty explicit `--config` and `--ignorefile` values, disabled check
updates and the scanner's `/` working directory prevent a tracked `trivy.yaml`,
ignore file or custom policy from suppressing the scan that evaluates it. CI runs
this control before Compose, systemd, PostgreSQL, Nginx and image validation.

The frontend builder uses a versioned Node 24/Alpine tag plus the official
multi-architecture image digest. Run it through `make compose-build-frontend`;
the target maps the invoking host UID/GID into the disposable container so a
non-root builder can replace `frontend/dist` without leaving root-owned files or
assuming UID 1000. Its home and npm cache remain inside the disposable container.
The pinned runtime is Node 24.21.0 with npm 11.19.0. `.npmrc` blocks all dependency
lifecycle scripts, including on older npm releases that predate `allowScripts`.
`frontend/scripts/install-dependencies.sh` performs `npm ci --ignore-scripts`, then
checks the lockfile and installed package metadata against an exact reviewed
inventory. Every downloaded dependency artifact must resolve from
`registry.npmjs.org` with SHA-512 integrity; `inBundle` entries must trace to such a
parent artifact. The current graph needs no lifecycle installer. The package
manifest also denies the optional macOS-only `fsevents@2.3.3` installer for npm
versions that understand `allowScripts`. A new version, lifecycle command or
package with an install script fails before any such code runs.
After a dependency change, review both inventory failures before updating the
checker; never replace the script-free install with blanket lifecycle enablement.

`workbox-build@7.4.1` still requests `glob@^11.0.1`. Its resolved 11.1.0 release is
patched for the known CLI injection advisory but is deprecated upstream. Neither
the current Workbox release nor `vite-plugin-pwa@2` changes that dependency. The
frontend therefore applies an exact, scoped override to `glob@13.0.6`. Workbox uses
only the retained `globSync` library API; glob 13 removes the CLI and its associated
dependency subtree. Do not widen the override. On every change, reproduce the PWA
build and offline Playwright test, and remove the override once Workbox declares
support for a current glob major.
CI actions are also pinned to full release commit SHAs. Keep the adjacent
version comments synchronized and review official release notes before updating
those pins; current action majors use the supported Node 24 runtime. Every workflow
uses the explicit Ubuntu 24.04 runner label instead of the moving `ubuntu-latest`
alias. Python jobs pin 3.12.15, matching the backend image. Upgrade either runner
or interpreter only as a reviewed change after
the complete CI suite passes on the candidate combination.

Repository Actions policy enforces full-length commit SHA references and permits
only actions owned by GitHub (`actions/*` and `github/*`). Do not weaken the remote
policy to admit a new publisher. A genuinely required third-party action needs a
separate supply-chain review, an explicit narrow allowlist entry and an immutable
commit reference before its workflow can merge. Workflow tokens default to read-only
and cannot approve pull requests.

Run `make check-workflows` after changing `.github/workflows/`. It downloads the
Linux/amd64 `actionlint` 1.7.12 and `zizmor` 1.31.1 archives over HTTPS, verifies
each release's pinned SHA-256 before extraction, and validates every workflow.
Actionlint checks schema, expressions and embedded shell; zizmor's pedantic offline
persona checks hash pinning, permissions, triggers, secret handling and other static
CI security properties. No GitHub token is exposed to the scanner.

`.github/workflows/codeql.yml` runs GitHub CodeQL advanced setup for the repository's
GitHub Actions, Python and JavaScript/TypeScript sources. Pull requests and pushes
to `main` are analyzed immediately, and manual dispatch supports incident response.
The workflow uses the `security-extended` suite, no-build analysis for
all three interpreted languages, a 20-minute bound and a separate matrix result per
language. Repository access remains read-only except for the job-scoped
`security-events: write` permission required to publish SARIF results. Keep both
CodeQL action steps on the same reviewed full commit SHA.

The command supplies trusted tool configuration, disables repository ignore rules,
passes every workflow explicitly, and rejects symlinks, nested entries and unsafe
filenames in the workflow directory. Update each version, archive checksum and this
documentation together after reviewing the upstream release; never replace a fixed
version with `latest`.

`.github/workflows/dependency-audit.yml` installs and audits the committed hashed
production Python lock and production npm dependency tree on manual dispatch.
It uses read-only repository permissions, has ten-minute job limits and runs
`npm ci --ignore-scripts` before the Node audit. Both the push/PR and manual audits
run `npm audit signatures` to verify registry signatures and provenance attestations
for the resolved packages. Run the broader development-tree check locally with
`make audit` before changing a version pin; newly published development-tool
advisories do not create unattended failing workflows.

`.github/dependabot.yml` retains ecosystem grouping and compatibility policy, but
sets every ecosystem's open pull-request limit to zero so routine update PRs are
paused. Python uses conventional
`requirements.in` and `requirements-dev.in` manifests with generated, hashed
`.txt` locks; CI regenerates both locks and rejects drift. Compatible minor/patch
grouping, major-version exclusions and runtime-line constraints remain documented
for a future deliberate reactivation. There is no auto-merge configuration.

Docker image tags are not assumed to share the language's compatibility model.
In particular, Dependabot's SemVer interpretation treats `3.12` to `3.14` as a
minor container update, while Python treats each language minor as a planned
runtime migration. Routine Docker proposals therefore keep `python` on the reviewed
3.12 line and still allow patch and digest refreshes. Move to 3.13 or later only in
an explicit migration that updates every CI toolchain, rebuilds the hashed locks,
runs the complete compatibility suite and passes the rebuilt image scan.

Dependabot alerts and the dependency graph remain enabled for visibility. Automatic
security-fix PRs are disabled at repository level, so alerts require an explicit
operator-initiated dependency change instead of starting CI without intervention.

`.github/workflows/dependency-review.yml` compares the dependency snapshots for
every pull request targeting `main` through GitHub's dependency review API. It
fails its check when a change introduces a known vulnerability rated moderate or
higher in runtime, development or unknown scope. The workflow is separate from CI,
uses only `contents: read`, does not post PR comments and pins the official action
to its full release commit.

License enforcement is intentionally disabled: the repository has not adopted a
reviewed allowlist, so a generic scanner default must not stand in for legal policy.
OpenSSF scorecard output is also disabled because it is informational rather than a
merge rule. Revisit both settings only through a documented policy change. This
PR-time comparison complements rather than replaces runtime audits and the explicit
manual full-tree audit; it cannot be reproduced offline because the comparison
comes from GitHub's dependency graph. Run `make check-workflows` locally after any
configuration change.

The repository dependency graph and Dependabot alerts were enabled on 2026-10-05.
GitHub's initial SBOM contains 609 packages and 1,150 relationships, with no open
Dependabot alert at activation time. Check the current setting without changing it
with `gh api -i repos/Alexandru2984/PCEP_webApp/vulnerability-alerts`: HTTP 204 means
enabled. Do not disable it; GitHub's disable endpoint removes both alerts and the
dependency graph that this workflow requires. Dependabot security updates were
enabled on 2026-10-07 and disabled on 2026-11-01 after they repeatedly opened
unattended PRs against a base with newly disclosed development-tool advisories.
Alerts remain enabled and visible.

The hosted dependency review, all four CI jobs and all three CodeQL language jobs
are required by `main` branch protection. Required checks are bound to the GitHub
Actions app rather than accepted from any producer with a matching name. The branch
must be current before merge;
pull requests, resolved conversations and linear history are mandatory, including
for repository administrators. Zero approving reviews are required because this is
a single-maintainer repository, while force pushes and branch deletion are blocked.
Inspect the live control without changing it with:

```bash
gh api repos/Alexandru2984/PCEP_webApp/branches/main/protection
```

Do not rename or remove a required workflow job until its replacement has completed
successfully on a pull request and the protection setting has been updated. If an
incident requires a temporary gate change, record the reason and exact prior JSON,
make the narrowest change through repository administration, then restore and
re-verify protection immediately after the incident.

Python is included through pip-compile's supported `.in`/`.txt` convention. Both
SHA-256 locks must still be regenerated together with `make lock-backend`, reviewed
and audited. Dependabot proposes Dockerfile base-image changes, but each
tag/digest pair remains a manual merge decision and must be rebuilt, runtime tested
and scanned together. Regression tests require the Python and Node build versions to
match CI and the PostgreSQL base digest to match the CI service, so a partial image
proposal fails closed until every coupled pin is reviewed. The daily advisory
workflow still detects vulnerable Python and npm resolutions between upgrades.
`make check-workflows` validates both the workflows and Dependabot configuration
with strict offline zizmor collection.

## Public Production Smoke

```bash
make production-smoke
# Optional for another reviewed deployment:
make production-smoke PRODUCTION_URL=https://pcep.example.com
```

The standard-library-only check makes bounded, retryable GET requests with normal
TLS certificate verification. It verifies the shell, referenced fingerprinted
JS/CSS entry assets, immutable asset caching, service-worker policy, liveness,
database readiness, separate frontend and backend release markers, request IDs,
aggregate question counts,
module/objective/difficulty matrices, security headers and API no-store behavior.
It also requires the minimal recovery-operations attestation to report `ok` and to
have been refreshed within two hours; a stale publisher therefore fails closed.
It also requires `/admin/login/` and uncached canaries below both retired
`/static/` and `/media/` to remain non-redirecting, cookie-free 404 responses with
a deny-all CSP, so a vhost regression cannot silently republish Django admin or
the retained rollback trees.
The same contract requires every runner path to be 404 on the learner origin,
then verifies the separate runner document, bridge, worker, pinned runtime version,
cookie-free headers, exact CSPs and absence of an API route. It does not execute
arbitrary Python during the read-only probe.
It validates strict answer-safe shapes for random, daily, detail and search
responses, then verifies that a three-question targeted drill preserves the
requested order. It never calls an answer, grade or other write endpoint and does
not send learner state, cookies or identifiers.

Successful output reports `frontend_release` from the static shell metadata and
`backend_release` from the API response headers. This makes an incomplete or stale
frontend publication visible even when the backend is healthy.

`.github/workflows/production-smoke.yml` runs this contract only on manual dispatch,
normally after deployment or during incident response. The smoke job has read-only
repository permissions. A failure gives a separate two-minute job only `issues: write`; that
job opens one deduplicated, sanitized issue containing the workflow-run URL but no
response, learner, host or log data. It assigns and mentions the repository owner as
the named responder; a repeated failure also repairs a missing assignment on the
existing issue. The next completely successful run closes the matching issue. The
push/pull-request CI remains independent of production availability, so a transient
Internet or production outage cannot block code review.

Local hourly health publication remains the machine-readable signal. The GitHub
workflow is an explicit verification tool and no longer claims continuous external
monitoring or a bounded human MTTD. Use manual dispatch for post-deployment and
recovery verification.

The technical alert path was exercised again after named-responder routing was
installed on 2026-10-13: the real contract passed, a synthetic final step opened
sanitized issue #68 assigned to and explicitly mentioning the repository owner, and
the next normal dispatch closed it after the complete contract passed. This proves
GitHub-side creation, assignment, mention and recovery. It still does not prove
delivery through a human-controlled email or mobile channel.

Exercise the complete notification path after installation, then immediately run a
normal dispatch to prove automatic recovery. Confirm that the repository owner's
configured GitHub notification channel actually delivered the issue; issue creation
alone is not evidence of human notification:

```bash
gh workflow run production-smoke.yml -f exercise_alert=true
gh run watch --exit-status
gh issue list --state open --search 'PCEP production smoke failed in:title'
gh workflow run production-smoke.yml -f exercise_alert=false
gh run watch --exit-status
```

## Reviewed Host Patch and Reboot

Host package installation and reboot remain explicit operator actions because this
machine serves projects outside PCEP. The PCEP proof commands are deliberately
read-only except for one private evidence file: they never invoke `apt`, restart a
service, stop a timer or reboot the host. Confirm a provider-console recovery path
and a maintenance window for every co-tenant before starting.

Before package installation, create a fresh verified backup, run the isolated
restore drill and republish healthy operations state. Preserve their private
journals and do not continue on any failure:

```bash
sudo systemctl start pcep-db-backup.service
sudo systemctl start pcep-db-restore-check.service
sudo systemctl start pcep-operations-health.service
make verify-operations-installation verify-container-runtime production-smoke
```

Review the exact package transaction before accepting it. Package installation can
restart Docker, Nginx, Cloudflared or unrelated services even before the host
reboot, so revalidate all co-tenants separately. After installation has completed,
fetch and fast-forward the reviewed PCEP `main`, wait for every PCEP oneshot to be
inactive, and create a unique evidence path in the existing private backup root:

```bash
git fetch origin main
git switch main
git merge --ff-only origin/main
PCEP_MAINTENANCE_STATE=/home/micu/backups/pcep/pcep-host-maintenance-20261019T180000Z.json
make host-maintenance-preflight HOST_MAINTENANCE_STATE="$PCEP_MAINTENANCE_STATE"
```

The preflight refuses a dirty or divergent tracked worktree, a branch other than
`main`, active/failed PCEP work, inactive Nginx/Docker/Cloudflared, installed-policy
drift, unhealthy containers, a failed external production contract, unsafe kernel
image metadata or an existing evidence filename. It records the kernel boot ID,
running and newest installed same-flavour kernels, exact repository revision and
reboot-required flag in a mode-`0600`, owner-controlled, atomically durable JSON
file. Untracked operator files such as `.claude/` do not enter the evidence or block
the check.

Only after the preflight succeeds, perform the separately reviewed reboot from the
provider console or an SSH session with verified recovery access. After SSH returns,
use the exact same evidence path:

```bash
PCEP_MAINTENANCE_STATE=/home/micu/backups/pcep/pcep-host-maintenance-20261019T180000Z.json
make host-maintenance-postflight HOST_MAINTENANCE_STATE="$PCEP_MAINTENANCE_STATE"
```

Postflight reruns every installation, runtime, service and public-contract check. It
also requires a different kernel boot ID, the exact preflight-expected kernel, an
unchanged reviewed commit and no remaining `/var/run/reboot-required`. Only then is
the evidence atomically changed from `preflight` to `complete`. Preserve that file
with the maintenance record; never hand-edit it, reuse its filename or mark an
incomplete run complete.

If postflight fails, stop promotion and preserve the evidence file plus boot,
kernel, Docker, Nginx, Cloudflared and PCEP journals. Use the provider console to
select the preceding kernel if the new kernel cannot boot. Restart only a precisely
identified failed dependency, rerun the exact installation/runtime checks, and run
postflight again. A public response alone is insufficient: boot identity, kernel,
local health and the external answer-secrecy contract must all agree. The tabletop
must cover a boot ID that does not change, the old kernel returning, Docker failing
to recover, a timer starting during the window, an unsafe/replaced state file and a
healthy homepage with degraded operations status.

## Bounded Capacity Smoke

Run the local-origin capacity smoke only during a controlled maintenance window:

```bash
make capacity-smoke
# Explicit, still hard-bounded example:
make capacity-smoke CAPACITY_DURATION=30 CAPACITY_RATE=15 CAPACITY_CONCURRENCY=6
```

The harness structurally accepts only an explicit-port loopback HTTP(S) origin. It
has non-overridable ceilings of 60 seconds, 50 requests/second, 20 concurrent
requests, a ten-second per-request timeout and a 2 MiB response limit. It issues
only GET requests across a fixed mix of liveness, readiness, aggregate statistics
and four-question quiz-set paths. It sends no cookies, credentials, learner state
or write requests, never prints response bodies, avoids catch-up bursts when the
scheduler falls behind, disables environment proxies, refuses redirects before they
can leave loopback, and fails by default on any error, p95 above 750 ms or
throughput below 90% of the requested rate. It cannot be pointed at the public
Cloudflare hostname.

On 2026-10-13, the live three-worker backend and PostgreSQL containers passed a
baseline of 5 requests/second for 10 seconds (50/50 HTTP 200, p95 41.951 ms,
maximum 76.370 ms) and a sustained 15 requests/second for 30 seconds (450/450 HTTP
200, p95 13.777 ms, maximum 24.620 ms). During the sustained run the backend used
about 127 MiB of its 512 MiB limit and PostgreSQL about 23 MiB of its 512 MiB
limit; no 429, 5xx, worker timeout or unhealthy state followed.

These are a controlled readiness floor, not an Internet-scale capacity claim. The
probe bypasses Cloudflare and Nginx, uses a small anonymous read-only workload and
does not model geographic latency, malicious distributed traffic, large exams or
future database growth. Repeat it after material query, worker, database, host or
container-limit changes and preserve the aggregate JSON result with the release
record.

The public Nginx per-source limit is 10 requests/second with a burst of 60. This is
below the sustained backend rate proven above while allowing roughly one classroom
behind a shared NAT to start a two-request flow together. Nginx still emits the
reviewed no-store JSON 429 contract after the burst, and Django retains its
independent anonymous throttles. Do not increase either limit without a new local
capacity result, resource observation and abuse-risk review.

## Daily Database Backup

`make deploy-backend` always creates a verified pre-deploy dump, but deploy cadence
is not a recovery-point policy. `make backup-database` uses the same atomic dump
implementation to create
`/home/micu/backups/pcep/daily/pcep_db_daily_<UTC>.sql.gz`, plus a private SHA-256
sidecar. It validates the gzip stream and PostgreSQL dump header before publication,
fsyncs the completed files, verifies every retained checksum on each run and only
then removes complete daily pairs beyond the newest 30. Failed dumps never trigger
retention. Unpaired files, pre-deploy dumps, role dumps, configuration backups and
frontend snapshots are outside its exact filename pattern and are never removed.
For each selected complete pair, retention unlinks and directory-fsyncs the large
dump before unlinking and flushing its small checksum. An interruption can therefore
leave at most a checksum sidecar; it cannot strand a large dump that future discovery
would deliberately ignore as incomplete.

After dump publication, checksum verification, bounded retention and a final
inventory of every retained pair all succeed, the scheduled service atomically
replaces `/var/lib/pcep-db-backup/last-success.json` with only schema version and UTC
completion time. The marker and its systemd-managed directory are private and
durably flushed. A dump, checksum, retention, inventory or pre-publication marker
failure preserves the prior success marker; no failure path writes `ok` or fabricates
a completion time.

The shared dump implementation accepts only an exact UTC basic timestamp and a
bounded safe filename prefix. It drains `pg_dump` stderr concurrently into a 64 KiB
in-memory tail and includes at most its last 2,000 sanitized characters in a private
failure, rather than creating an unbounded stderr file. If dump creation or any
pre-publication validation fails, the exact mode-0600 partial is unlinked and the
backup directory is fsynced. A process-stop, unlink or directory-flush failure is
attached to and logged separately from the initiating failure instead of replacing
it. A cleanup failure after an otherwise successful dump still blocks deployment.

Pre-deploy dumps have an independent bounded policy because deploy frequency is not
the daily recovery-point policy. After a new dump is fully verified and before any
backend build or cutover, deployment validates every exact modern
`pcep_db_<UTC-basic>.sql.gz` match and durably retains the newest 10. A match must
be a private regular file owned by the invoking user, no more than five minutes in
the future, fully decompressible and contain the PostgreSQL dump header. Any unsafe
or corrupt exact match refuses retention and aborts deployment before it can change
the live service. Deletion reopens and rehashes each reviewed candidate, checks its
device/inode/size/mtime and SHA-256 identity, unlinks oldest first and directory-
`fsync`s after every file. An interruption therefore preserves the newest recovery
set. A candidate with multiple hard links is refused. The private root, shared lock
and immediate identity/content revalidation close accidental and cooperating races;
a process already running as the backup owner is a host-identity compromise, not an
independent trust boundary, and requires the incident playbook rather than cleanup.

Legacy timestamps, role-separation/pre-foundation dumps, daily backup pairs,
configuration backups and every other filename are outside the exact allowlist.
Preview the real plan under the shared backend-maintenance lock with:

```bash
make predeploy-backup-retention
```

After reviewing every exact path and digest, apply it with:

```bash
make predeploy-backup-retention PREDEPLOY_BACKUP_RETENTION_FLAGS=--apply
```

`PREDEPLOY_BACKUP_KEEP` may be set from 2 through 100 for a reviewed exception; the
deploy and standalone command use the same value and lock. Never replace this
command with a wildcard or host-wide cleanup.

Ten pre-deploy copies cover twice the five-image backend rollback window, while the
separate checksummed daily policy retains 30 copies and remains the authoritative
time-based recovery history.

Install the reviewed timer after creating its only writable directory:

```bash
sudo install -d -m 0700 -o micu -g micu /home/micu/backups/pcep/daily
sudo install -m 0644 ops/systemd/pcep-db-backup.service /etc/systemd/system/
sudo install -m 0644 ops/systemd/pcep-db-backup.timer /etc/systemd/system/
sudo install -m 0644 ops/systemd/pcep-db-restore-check.service /etc/systemd/system/
sudo install -m 0644 ops/systemd/pcep-db-restore-check.timer /etc/systemd/system/
sudo install -m 0644 ops/systemd/pcep-database-security.service /etc/systemd/system/
sudo install -m 0644 ops/systemd/pcep-database-security.timer /etc/systemd/system/
sudo install -m 0644 ops/systemd/pcep-operations-health.service /etc/systemd/system/
sudo install -m 0644 ops/systemd/pcep-operations-health.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now pcep-db-backup.timer
sudo systemctl enable --now pcep-db-restore-check.timer
sudo systemctl enable --now pcep-database-security.timer
sudo systemctl start pcep-db-backup.service
sudo systemctl start pcep-db-restore-check.service
sudo systemctl start pcep-database-security.service
sudo systemctl start pcep-operations-health.service
sudo systemctl enable --now pcep-operations-health.timer
systemctl status pcep-db-backup.timer pcep-db-backup.service \
  pcep-db-restore-check.timer pcep-db-restore-check.service \
  pcep-database-security.timer pcep-database-security.service \
  pcep-operations-health.timer pcep-operations-health.service
```

The timer runs daily at 01:17 local time with up to 15 minutes of randomized delay
and catches up after downtime. The oneshot runs as `micu`, receives no database
credential file, reaches PostgreSQL only through the existing Docker Unix socket,
and has a read-only host view except for the daily backup directory and its private
systemd state directory. Inspect recent runs with
`journalctl -u pcep-db-backup.service`, inspect the marker without editing it, and
verify a sidecar from inside the daily directory with
`sha256sum --check <backup>.sha256`.

The restore timer runs each Sunday at 03:17 local time with up to 30 minutes of
randomized delay and catches up after downtime. `make verify-database-restore`
performs the same drill on demand. It verifies the newest private dump and checksum,
uses the exact immutable image ID of the live PostgreSQL container, then restores
into a disposable container with no network, capabilities, writable root or
persistent data volume. The drill uses no production database credential and never
connects to the live database. It verifies the table owner expected by the live
source (legacy `pcep_user` or separated `pcep_owner`), migrations, the
one-correct-choice index and every question's
four-choice/one-answer invariants,
then verifies the source checksum again, atomically records only the successful UTC
completion time under the private mode-`0700`
`/var/lib/pcep-db-restore-check/`, and removes the container. Scheduled and manual
drills share a non-blocking lock in that systemd state directory; a concurrent run
is refused before backup or Docker inspection. Each admitted run adds a new random
128-bit ownership token to the container. Cleanup requires that exact token and
expected image, resolves the immutable container ID, and removes only that ID. The
same ownership-checked, best-effort cleanup runs if `docker run --detach` times out
or is interrupted after the daemon has already created the container; a same-named
container from another restore run, or one without the exact token and image, is
never removed. Failed drills never replace the success marker. If cleanup itself
cannot be confirmed, preserve `docker inspect` and the unit journal before manually
removing anything. Inspect runs with
`journalctl -u pcep-db-restore-check.service`. Repeat the drill directly after
backup-code, PostgreSQL or schema changes; never test a restore over the live
database.

Readiness deliberately does not trust `pg_isready` during first boot. The reviewed
PostgreSQL entrypoint starts a temporary server while initializing the data
directory, then stops it and execs the final server as PID 1; a probe can otherwise
win that transition and the next command can receive `database system is starting
up`. The drill waits until `/proc/1/comm` is exactly `postgres` and then requires a
successful, no-password `SELECT 1` before role preparation or restore begins. Both
checks retry inside the existing 60-second deadline; timeout remains a hard failure
with bounded private container logs.

`pcep-database-security.timer` runs hourly at `:07`, with up to five minutes of
randomized delay. Its networkless, capability-free oneshot uses only the existing
Docker Unix socket to execute the deploy-time, read-only PostgreSQL role audit. The
audit requires exact role attributes, memberships, database/schema/object ownership,
runtime grants and future-object default grants. It atomically refreshes a private
mode-0600 success marker only after the complete posture passes; a failure preserves
the prior marker and logs the detailed reason locally. Like the existing backup
service, it inherits `micu`'s Docker-socket authority, which is equivalent to host
control. It detects accidental or narrower database drift; it cannot independently
attest a host or operator account that is already compromised.

`pcep-operations-health.timer` runs hourly after the scheduled backup/restore and
database-security windows. Its networkless, unprivileged service verifies all
retained local backup checksums, requires the newest verified backup to be at most
26 hours old, independently requires the last fully completed backup job marker to
be private, exact and at most 26 hours old, requires the last successful isolated
restore to be at most 170 hours old and the last successful database-role audit to
be at most two hours old. Thus a newly published dump cannot mask a later retention,
inventory or marker-publication failure. Beginning at
`2026-10-27T00:00:00Z`, it also requires the private offsite success marker to have
the exact reviewed shape, safe ownership/mode and an age of at most 24 hours. A
missing, malformed or stale marker deliberately degrades health; this deadline does
not upload a backup or weaken any activation gate in the offsite runbook. It prevents
the accepted same-host-only recovery risk from expiring silently.

The same hourly run requires the last committed analytics-retention success marker
to be private, owned by the dedicated `umami` account and at most 26 hours old. The
retention service runs at 02:17 local time with up to 15 minutes of jitter, before
the 02:47 health window, so ACL publication cannot race the normal health run. A
missing, unreadable, malformed, wrongly owned or stale marker degrades only the same
generic public status. If persistent timers catch up together after downtime,
systemd also orders operations health after an already queued retention service; the
dependency does not start retention or grant health any database access.

The same run inventories the real, owner-controlled `/var/www/pcep` release parent
read-only. It accepts only exact temporary publisher names for `frontend`, `static`
and `seo`, requires every match to remain a real directory owned by `micu` and not
writable by group or others, and rejects timestamps more than five minutes in the
future. A matching directory may exist for at most two hours so an active atomic
publication is not treated as an incident; anything older degrades health. The age
uses the newer inode change or modification time, so copying an old source mtime
cannot immediately age a live staging operation. This control reports and never
deletes a tree. With the hourly publisher, stale staging reaches machine-visible
`degraded` in at most roughly three hours after creation. No GitHub poll runs
automatically; use the manual production smoke when external verification is needed.

It also inventories `/home/micu/backups/pcep` read-only for exact pre-deploy
`.sql.gz.partial-<32 lowercase hex>` names and legacy
`.sql.gz.stderr-<32 lowercase hex>` names. Each match must be a private regular file
owned by `micu`, use a bounded backup prefix and exact UTC timestamp, and remain no
more than two hours old; unsafe, future-dated or stale entries degrade health. A
fresh match is tolerated so the hourly verifier cannot race a legitimate deployment.
The control reports but never reads or deletes dump/error contents. The same roughly
three-hour machine-detection bound applies; external verification is manual.
Complete backup retention is deliberately outside this temporary-artifact control.
The deploy-time bounded policy above owns only completed exact modern names; this
hourly health inventory remains non-destructive and limited to temporary residue.

The hourly run also inventories finalized frontend snapshots under both roots. Only
exact `.frontend.previous-<UTC-basic>-<8 lowercase hex>` rollback names and
`frontend.<UTC-basic>-<8 lowercase hex>` backup names enter this control; legacy
`frontend.bak.*`, static/SEO copies, database dumps and every other child remain out
of scope. Both parents must be real owner-controlled directories, the backup parent
must remain private, and every traversed entry must be owned by `micu`, a regular file
or directory, and not world-writable. Symlinks, special files and malformed names
using either reserved prefix degrade health. A cooperating retention run may remove
a tree during the read-only walk without producing a false unsafe-entry diagnosis.

Each location permits at most 10 finalized snapshots and at most 512 MiB of allocated
blocks. Crossing either bound becomes machine-visible on the next successful hourly
run; guaranteed external and human acknowledgement remain unbounded. The verifier
never reads file contents and never renames, chmods or deletes an artifact. Preserve
the private journal and exact metadata, run `make release-retention` without apply,
validate the live and retained releases, then use `--apply` only after reviewing every
exact selected path. A healthy rerun must precede incident closure.

The publisher atomically creates only `schema`, `status` and `checked_at` as mode
0600 in its systemd-managed mode-0750 state directory. After both successful and
degraded publications,
systemd grants only the named Nginx user the ACL `user:www-data:r--`; no general
group or other read permission is granted. The service runs as `micu:www-data`, so
only the publisher can write it and Nginx can read it. On any validation failure it
still publishes the generic state
`degraded`, logs the private reason locally and exits nonzero. Verifier exceptions
are retained only in that private journal as one control-character-free line with
the detail bounded to 512 characters; the public JSON remains the same three-field
document. The public exact
route `/.well-known/pcep-operations.json` is GET-only, no-store and deny-all CSP;
it never exposes file names, counts, hashes, ages or error details.
The marker file is fsynced before atomic replacement and its state directory is
fsynced after replacement. If payload creation or any pre-replace step fails, the
mode-0600 random temporary is unlinked and the same directory is fsynced before the
original error returns. A cleanup unlink/open/flush error is attached to, and logged
separately from, that primary error rather than replacing its diagnosis. An existing
public marker is never truncated in place.

The same hourly run also verifies operational installation drift. It requires the
12 reviewed PCEP service/timer files under `/etc/systemd/system` to be root-owned,
mode 0644 and byte-identical to `ops/systemd`; requires all six timers to have
root-owned enablement symlinks pointing at those exact files and to be active;
rejects any other PCEP activation link; and requires the root-owned mode-0755
`/usr/local/sbin/pcep-seo-pages` to match its repository source. The systemd roots,
timer enablement directory, optional drop-in directory and generator directory must
not be symlinks or writable by group/others. Unknown `pcep-*` units or drop-ins fail
closed. The offsite service and backup drop-in are valid only when both are absent
or both are installed exactly; the verifier does not activate offsite replication.

The hourly run also imports the Nginx installation verifier. Both active PCEP
vhosts must remain root-owned mode-0644 regular files that are byte-identical to
the repository, both `sites-enabled` entries must be root-owned symlinks to those
exact files, and all six PCEP snippets must match. Drift degrades the same minimal
public status without publishing a path, hash or policy detail. This detects an
accidental or narrower origin-policy change; like every same-host verifier, it
cannot independently attest an already compromised root account.

All seven repository service definitions use systemd's `@system-service` syscall
allowlist and return `EPERM` for a denied call. This keeps ordinary filesystem,
process, timer, IPC and network I/O needed by Python, Docker and rclone while
excluding debug, module, mount, raw-I/O, reboot and swap syscall classes. Every
`PrivateNetwork=true` service also has `IPAddressDeny=any`, so accidental namespace
weakening does not silently restore IP access. Operations health uses `UMask=0077`;
its explicit mode-0600 marker plus the named Nginx ACL remain the only publication
path. `scripts/check_systemd_units.sh` fails if any service loses the syscall policy
or if a networkless service loses its IP deny.

The installation verifier also rejects a failed state on every installed scheduled
PCEP service except the operations-health service currently executing it. This
prevents an active timer from masking a failed analytics-retention, backup, restore,
database-security, SEO-generation or activated offsite oneshot. The backup success
marker additionally preserves end-to-end evidence across a systemd failed-state
reset or reboot and ages out independently of dump freshness. The private journal
retains the service-specific failure, exact mismatched reviewed path or sanitized
runtime-policy diagnostic; the public status remains only `degraded`.
After a denied syscall, preserve the unit journal, identify the exact `EPERM`, test a
minimal reviewed allowance if it is genuinely required, and never replace the
allowlist with a broad denylist or `SystemCallFilter=` reset.

Run `make verify-operations-installation` after every operational install and
before/after a systemd rollback. When a reviewed unit changes, first preserve the
currently installed file in the restricted release backup, then install the new
file as `root:root` mode 0644, run `systemctl daemon-reload`, execute the verifier
and start `pcep-operations-health.service`. If validation fails, restore the exact
backed-up file, reload systemd and rerun the verifier and health service. The public
status remains deliberately generic; use
`journalctl -u pcep-operations-health.service` for the private failure reason.

The hourly publisher also runs `make verify-container-runtime`. The verifier
requires exactly the reviewed backend and database containers and exactly those two
members on the non-attachable PCEP bridge. It checks healthy/running state, Compose
identity, immutable backend image identity and release, exact environment-name
allowlists, non-root users, entrypoints, healthchecks, read-only roots, dropped
capabilities, `no-new-privileges`, private namespaces, Docker's AppArmor profile,
loopback-only backend publication, absence of a database host port, the single
reviewed PGDATA volume, no unexpected backend mount, bounded/rotated logs and exact
memory, PID and CPU limits. Inspection parses environment values only in memory;
errors and the public health marker never contain those values.

Run the standalone target after any Compose deployment or intentional runtime
update. The declared steady-state CPU quotas are two of the host's ten cores for
each long-running container and one core for the one-shot migrator. Apply the live
long-running limits without a restart, then rerun the verifier and bounded capacity
smoke:

```bash
docker update --cpus 2 pcep_backend pcep_db
make verify-container-runtime
make capacity-smoke
```

A defective CPU limit can be rolled back without restart with
`docker update --cpus 0 <container>`; do not leave that emergency state in place or
remove the declarative Compose limit.
For any other drift, preserve private inspection/journal evidence, isolate the
unexpected container or network member and recreate only from the reviewed Compose
release. The check uses the Docker socket under the existing `micu` identity, which
already has host-equivalent Docker authority; it does not independently attest a
compromised host or operator.

The external GitHub smoke checks both `status` and `checked_at`, so it detects a
reported recovery failure and a publisher that stopped refreshing. The endpoint is
not a signed or independent attestation: a fully compromised production host can
forge `ok`. Its purpose is externally observed operational-failure detection, not
compromise detection. Keep the private journals and the incident-response evidence
path independent of this public signal.

Docker can lose the metadata for an image while a container created from its
layers continues to run. If the exact live ID is no longer runnable, the scheduled
service falls back only to the reviewed `pcep_webapp-postgres:16.16-alpine3.25`
image. The fallback is resolved to an immutable ID and accepted only when it runs
as `postgres`, has the reviewed restore-profile label and entrypoint, embeds no
runtime secret and matches the live server's PostgreSQL major version. Build and
scan that fallback with `bash scripts/check_postgres_container.sh` and
`make audit-db-image` before installing an updated restore unit.

These local logical dumps improve recovery point coverage but remain on the same
physical host; they do not protect against host or disk loss. Replication to
independently controlled storage remains required when an off-host destination and
credentials are available.

## Encrypted Offsite Database Backup

Google Drive replication was activated on this VPS on 2026-11-29. The existing
daily timer creates a local backup at 01:17 local time, with up to 15 minutes of
random delay. Its `OnSuccess` drop-in then starts `pcep-db-offsite.service`.
The explicit `google-drive-existing-account` profile uses the operator-authorized
existing custom OAuth client and `drive` scope, with exactly two configured
remotes and the physical `pcep-offsite/encrypted` prefix. It does not claim
folder-scoped authorization. The separately scoped `google-drive` profile keeps
its original `drive.file` requirement.

The worker receives `/etc/credstore.encrypted/pcep-rclone-config` through
`LoadCredentialEncrypted`; OAuth refreshes update only its private runtime copy.
The encryption password and salt reuse the existing backup recovery material.
Only a successful upload and download/checksum verification updates
`/var/lib/pcep-db-offsite/last-success`. A real copy downloaded from Drive was
restored in an isolated PostgreSQL container: 308 questions, 1,232 choices and
29 migrations. See [`OFFSITE_BACKUP_RUNBOOK.md`](OFFSITE_BACKUP_RUNBOOK.md).

The preflight validates both the requested destination and the backend path wrapped
by the crypt remote. It rejects absolute, empty, repeated or traversal segments and
a crypt remote that references itself. This path validation demonstrates safe
structure only; provider-side least privilege and a PCEP-dedicated bucket or prefix
must still be reviewed independently.

The reviewed Cloudflare R2 candidate profile requires a new private bucket created
with EU jurisdiction, a bucket-scoped Object Read & Write token, and a native Bucket
Lock on the physical encrypted prefix. The existing shared raw R2 remote is not
eligible. Standard S3 versioning/Object Lock APIs are not available on R2, and its
provider logs do not replace the independent 24-hour missed-success alert. Exact
evidence requirements and the secret-free rclone configuration shape are in the
runbook.

The preflight enforces that reviewed local shape: exactly two remotes, the Cloudflare
provider, the jurisdiction-specific EU endpoint, static non-ambient credentials,
disabled bucket-creation checks and a `bucket-name/encrypted` backend path. This does
not attest the token scope, bucket jurisdiction, public-access state or Bucket Lock;
those remain provider-side activation evidence.

The dedicated-account Google Drive validator also permits exactly two remotes. It rejects
rclone's empty/shared client, broad Drive scope, service accounts, Shared Drive or
root-folder options and requires the exact physical path
`pcep-offsite/encrypted`. It cannot prove Google account MFA/recovery, OAuth consent
status, contractual controls or immutability; preserve that evidence separately.

`make offsite-backup-preflight` performs no upload. Both Make targets require an
explicit PCEP-only rclone config; neither deletes or applies remote retention.
The installed VPS service selects `google-drive-existing-account` explicitly.
For a fresh backup and offsite retry, run `sudo systemctl start pcep-db-backup.service`.
For a new dedicated-provider installation, follow the separate activation gates
in the runbook; the existing-account deployment does not attest those controls.

Run `make check-systemd` after changing any file under `ops/systemd`. It verifies all
repository-owned services and timers with the host's `systemd-analyze`, loads
adjacent drop-ins and rejects an orphan or unsafe drop-in name. The validator stages
the exact repository tree inside a mode-0700 temporary filesystem root together with
non-executed placeholders for the fixed production interpreter and host-provided
units. This makes validation independent of a developer or CI runner having
`/home/micu/PCEP_webApp` installed while preserving `systemd-analyze`'s executable,
dependency, directive and sandbox checks. Any diagnostic, including a warning that
would otherwise return success, fails the command. Push/pull-request CI runs this
check on Ubuntu 24.04 as well.

## Backend Deploy

Production deployment is deliberately operator-triggered after the required checks
pass. Keep the repository webhook targeting `https://hooks.micutu.com/hooks/pcep`
disabled. The host's generic webhook path performs an in-place `git pull` followed by
plain `docker compose pull/up`; that conflicts with active worktrees and omits the
PCEP backup, immutable-image scan, migration, rollback and release-verification
gates documented below. It is not an acceptable PCEP release path. Do not re-enable
it as a shortcut; use the reviewed backend and frontend commands in this runbook.

```bash
make deploy-backend
```

Backend deployment, the one-time database-role separation and rollback-image
retention share the non-blocking `backend-maintenance` lock under
`/run/lock/pcep-<uid>/`. The directory must be owned by the invoking user with mode
`0700`; the lock must be a non-symlink regular file owned by that user with mode
`0600`. A concurrent command is refused before Docker, database, backup or tag
mutation begins. The kernel releases the lock if the holder exits or is killed, so
a remaining lock file is normal and must not be deleted to bypass an active
operation.

The deployment command refuses tracked uncommitted changes. Before building, it
verifies the live container and tags its exact image for rollback. While still under
the shared maintenance lock, it validates every exact rollback tag and retains the
newest five. The automatic path can untag only one oldest image, rechecks the exact
immutable ID and all-container use immediately before removal, never uses `--force`
and never selects another repository. Any invalid tag, in-use removal or inventory
requiring more than one deletion is preserved and stops deployment before database
backup, build or cutover; resolve it through the manual preview below.

After the bounded image step, deployment streams a gzip-compressed PostgreSQL dump
into a mode-`0600` file. It validates the dump header and checksum, fsyncs both the
completed file and its parent directory, then builds the candidate with the Git
revision, runs
Django deploy checks and refuses pending migrations. It resolves the candidate's
immutable Docker image ID and runs the blocking Trivy audit against that exact
image. A scan or scanner failure leaves the running container untouched. Only
then does it recreate the backend service, wait for the Compose healthcheck,
audit the live question bank read-only and verify readiness plus `X-PCEP-Release`
through the public domain. The rollback tag and dump are printed as soon as they
are safe.

If a release without migrations fails during service recreation or any local
health, runtime, Django, migration-state or question-bank check, the deploy
automatically retags the exact retained image, recreates the service with
`--no-build`, and verifies its original release through the public endpoint. The
command still exits unsuccessfully and reports both the candidate failure and the
restored release; investigate before retrying. If rollback verification also
fails, both errors plus the retained tag and backup path are reported.

Automatic application rollback is deliberately refused after `--allow-migrations`:
an old image cannot be assumed compatible with a changed schema. In that case the
error identifies the retained image and database dump for the reviewed recovery
procedure below. A failure of the final public edge check after all local checks
also does not trigger application rollback, because replacing healthy backend code
cannot repair a tunnel, DNS or edge-policy failure.

For a reviewed release that intentionally contains migrations, inspect them and
run `make deploy-backend BACKEND_DEPLOY_FLAGS=--allow-migrations`. The deploy first
records the plan and scans the exact candidate image. It then enables
`pcep_migrator` with a cryptographically random password valid for at most ten
minutes, runs the same candidate image as a one-shot hardened migration container
with `SET ROLE pcep_owner`, and disables the login plus password in a `finally`
path before replacing the backend. The password is inherited from the deploy
process rather than placed in command arguments or a file. A failed migration or
failed credential revocation aborts the deployment. Never use the flag merely to
bypass an unexpected pending migration.

`make compose-build`, `make deploy-backend` and `make deploy-frontend` inject the
current Git revision into their artifacts. Override `RELEASE=<bounded-label>`
only for an intentional release label. Use `make deploy-backend` for production;
running `make compose-build` first can displace the untagged live image before a
rollback snapshot exists. API responses expose the backend revision in
`X-PCEP-Release`; the frontend revision appears in the footer, which makes
partial deploys and stale PWA tabs immediately distinguishable. Responses
generated directly by Nginx (for example, an over-limit request) do not carry
the Django release header.

If an earlier local build already displaced the exact live image metadata,
routine deployment stops before backup or service replacement. Do not recover
with `docker commit`: the committed container configuration can embed runtime
secrets. Select an already retained, reviewed rollback image that is compatible
with the current schema, inspect it, and invoke the explicit recovery path:

```bash
make deploy-backend BACKEND_DEPLOY_FLAGS='--fallback-rollback-image <reviewed-tag>'
```

This path is used only when the exact live image cannot be inspected. It requires
the fallback to run as `appuser`, requires matching release environment/label
metadata, rejects baked-in application/database secret keys, runs `pip check`
and the blocking image scan, and only then creates the timestamped rollback tag.
The normal exact-image path remains unchanged.

Never reset/reseed the live bank during routine deployment: question IDs are
referenced by local progress. Backend startup waits for PostgreSQL and runs
`collectstatic`, but deliberately never changes the schema. Migrations occur only
through the reviewed one-shot path above.
The API has three workers, 30-second request/graceful timeouts, a 45-second
container shutdown grace period, and a bounded 60-second database startup probe
(`DB_STARTUP_TIMEOUT_SECONDS`, 1..300). A failed one-shot migration stops the
deployment before backend replacement.
Gunicorn runs the explicit synchronous worker contract over HTTP/1 only. Cleartext
HTTP/2 is disabled, ambiguous underscore-containing headers are dropped, and the
unused administrative control socket is disabled rather than created inside the
read-only container filesystem.
The non-root backend filesystem is read-only except a 64 MB temporary filesystem.
Capabilities are dropped, privilege escalation is disabled, and the backend is
capped at 512 MB, 128 processes and two CPU cores.
PostgreSQL starts directly as its non-root user with a read-only root filesystem,
all capabilities dropped, `no-new-privileges`, 512 MB/128-process/two-core limits
and bounded noexec tmpfs mounts for `/tmp` and its Unix socket. Only the external
PGDATA volume is persistent and writable, and no database port is published to the
host. Its local image extends a digest-pinned PostgreSQL 16.16 Alpine base only to
remove the unused root-only `gosu` switcher and its independently compiled runtime.
Fresh clusters bootstrap `pcep_admin` only for container-local administration,
`pcep_owner` as a non-login database/schema/object owner, `pcep_migrator` as a
normally `NOLOGIN`/passwordless member that can explicitly assume the owner role,
and `pcep_user` as Django's permanent login. The application role receives only
database connect, public-schema usage, table `SELECT`/`INSERT`/`UPDATE`/`DELETE`
and sequence `USAGE`/`SELECT`; it cannot create temporary or persistent objects,
alter/drop tables, own objects, create roles/databases, replicate, bypass row
security or act as a superuser. Default privileges preserve the same boundary for
future migrations. Only the database service receives
`.env.db`, so the administrator credential never enters the backend container.
Healthchecks use the first configured allowed hostname and forwarded HTTPS;
local hostnames are not required in production ALLOWED_HOSTS. `/api/health/`
remains readiness. Successful Compose probes carry an internal marker and are
omitted from Gunicorn's access log only when they arrive from container loopback.
Failed probes and public requests remain visible, including requests that copy
the marker. Gunicorn logs request ID, method, path, status and duration, without
bodies, cookies, authorization or query strings.

### One-time database role separation

Existing clusters created before the owner/migrator split require one explicit
transition. First add the non-secret role names from `.env.db.example` to the
mode-`0600` production `.env.db`, preserving its existing passwords:

```dotenv
PCEP_OWNER_ROLE=pcep_owner
PCEP_MIGRATOR_USER=pcep_migrator
```

Run this only from a clean, reviewed `main` checkout while the current database is
healthy:

```bash
make separate-database-roles CONFIRM_DATABASE_ROLE_SEPARATION=yes
make production-smoke
make verify-database-restore
```

The first command refuses tracked changes. Before changing a role or grant, it
creates a private verified dump and restores that exact dump into a networkless,
disposable PostgreSQL container. It then performs role creation, membership cleanup,
ownership reassignment, privilege revocation and least-privilege grants in one
transaction. Finally it independently checks all role attributes, memberships,
database/schema/table/sequence ownership and grants, and proves `pcep_user` cannot
create a table. Re-running it in the verified target state is a no-op.

Any SQL failure rolls the transaction back. If a post-commit application check
fails, do not grant broad privileges or rerun a dump over the live database. Keep
the printed `pcep_db_before_role_separation_*.sql.gz` backup immutable, inspect the
specific missing runtime privilege, and apply the narrowest reviewed correction.
A full restore is the last-resort recovery path because it discards writes made
after the snapshot; validate it in isolation again and schedule downtime before
using the documented recovery procedure. Ownership-only rollback to `pcep_user`
also deliberately restores the original security weakness and therefore requires
the same review as a production migration.

## Frontend Deploy

```bash
make deploy-frontend
curl -fsS https://pcep.micutu.com/ >/dev/null
```

The target checks the pinned runtime, completes the build and validates required
files and referenced HTML assets. It copies to a staging directory on the live
filesystem, backs up the current root under BACKUP_ROOT, retains hashed assets
from the last seven days for open tabs, then uses Linux renameat2 directory
exchange. Before that exchange, it fsyncs every staged regular file and every
directory from the leaves upward. It separately fsyncs the complete external
backup and its parent, then fsyncs the live parent after the exchange and after
renaming the rollback root. A flush failure before exchange leaves the live root
unchanged; a failure after exchange preserves the previous root and makes the
command report that publication did not complete durably. The complete immediately
previous asset generation is always retained,
even after a longer deployment gap. Older generations are omitted only from the
new staging root; the complete previous root and external backup remain available.
If any pre-exchange step fails, the staging tree is removed and its parent directory
is fsynced before the publisher returns the original error. A separate cleanup
warning is emitted if that removal or flush fails; cleanup never replaces the
primary publication diagnosis.
Publication and retention for the same canonical live root share a target-derived,
non-blocking lock in `/run/lock/pcep-<uid>/`. Parent-directory aliases resolve to
the same lock. A second publisher or retention run is refused before it can copy,
swap or remove a snapshot; operations for an unrelated release root remain
independent.
Copy, validation and exchange failures leave the live root intact. The previous
root is retained beside it as `.frontend.previous-<timestamp>-<id>`.
`FRONTEND_ROOT`, `BACKUP_ROOT`, `PYTHON` and `ASSET_RETENTION_DAYS` can be
overridden; asset retention accepts 1 through 365 days. Python accepts relative
paths, absolute paths or executables from PATH. Linux atomic exchange support is
required; the script refuses to fall back to delete-then-copy.
No automatic snapshot deletion is performed. Preview bounded retention with
`make release-retention` (five newest rollback roots and five newest backup
copies by default). The preview recognizes only exact `frontend`/`static`
release names, validates every candidate against the current release contract
and reports allocated space without following symlinks. Invalid or obsolete
snapshots are selected for removal rather than consuming the rollback floor; the
command refuses all pruning unless at least two valid snapshots remain in each
location. It cannot select database dumps, `security-*` directories or other
backup files. After each selected tree is removed, the utility fsyncs that exact
parent directory before advancing. A flush failure stops the run before the next
snapshot, so a completed removal cannot be reported while its namespace change is
still only in volatile cache. After reviewing every listed path, apply the exact
plan explicitly with:

```bash
backend/.venv/bin/python scripts/release_retention.py \
  /var/www/pcep/frontend --backup-root /home/micu/backups/pcep \
  --keep 5 --apply
```

Keep at least two complete snapshots; the utility rejects a lower value. Run the
dry-run again after cleanup and verify a retained rollback directory before the
next deployment.
The prior stale backend virtualenv was archived under security-20260918; local
checks now use a separate Python 3.12.14 environment without changing host Python.
Node 24 LTS is used in CI and the non-root frontend builder because Node 20 is EOL
([Node release status](https://nodejs.org/en/about/previous-releases)).

### In-browser Python runner (Pyodide)

`make build-frontend` depends on `fetch-pyodide`, which downloads the self-hosted
Pyodide runtime into `frontend/public/pyodide/` (git-ignored, ~12 MB) whenever it
is missing or fails the pinned per-file SHA-256 inventory. Fresh downloads must
also match the pinned npm archive SHA-512 before selected runtime files are
extracted, and the staged runtime is rechecked before atomic replacement. This
prevents an altered CI cache or persistent builder cache from being silently
published merely because its version marker and filenames are present. A single
tracked manifest supplies both the fetcher and release publisher; the publisher
rechecks the final `dist/pyodide` bytes and refuses unexpected runtime/cache
entries before touching the live root. During cache repair the invalid generation
is moved outside `public/`, restored on replacement failure, and removed only
after the verified generation is installed. `vite build` copies the reviewed
bridge, worker and runtime into one release root, but Nginx exposes them only
through `pcep-runner.micutu.com`.
The learner vhost explicitly returns 404 for `/runner.html`, `/runner-bridge.js`,
`/py-worker.js` and `/pyodide/*`.

The SPA creates a hidden credentialless iframe on the runner origin. After exact
parent-origin validation, the iframe transfers one private `MessagePort` to a
minimal bridge. The bridge never gives that capability to the Python worker and
bounds every request/result independently. The runner has no API proxy, admin,
authentication, uploads, SPA fallback or cookies. Its worker CSP permits only
self-hosted scripts, WASM compilation and same-origin connections. The learner
origin has no `wasm-unsafe-eval`; its only new capability is
`frame-src https://pcep-runner.micutu.com`.

The runner vhost uses the existing `pcep.micutu.com` certificate lineage, whose
SAN set must contain both hostnames. Bootstrap a new host only after the runner's
port-80 ACME block is installed and reachable through the tunnel:

```bash
sudo certbot certonly --webroot -w /var/www/letsencrypt \
  --cert-name pcep.micutu.com --expand --non-interactive \
  -d pcep.micutu.com -d pcep-runner.micutu.com
sudo certbot renew --dry-run --cert-name pcep.micutu.com
```

Add an explicit tunnel rule before the learner rule and catch-all. This prevents
the global `noTLSVerify` fallback from weakening runner transport:

```yaml
- hostname: pcep-runner.micutu.com
  service: https://127.0.0.1:443
  originRequest:
    originServerName: pcep-runner.micutu.com
    httpHostHeader: pcep-runner.micutu.com
    noTLSVerify: false
    connectTimeout: 10s
```

Keep Nginx and cloudflared backups outside parsed configuration directories.
Validate both before reload/restart, then run the full public smoke contract.

Smoke-test after deploy:

```bash
curl -fsS https://pcep-runner.micutu.com/runner.html -o /dev/null
curl -fsS https://pcep-runner.micutu.com/py-worker.js -o /dev/null
curl -fsS https://pcep-runner.micutu.com/pyodide/pyodide.asm.wasm -o /dev/null
curl -fsS -o /dev/null -w '%{http_code}\n' https://pcep.micutu.com/py-worker.js # 404
make production-smoke
```

## Rollback

Frontend rollback:

```bash
backend/.venv/bin/python scripts/publish_release.py \
  /var/www/pcep/.frontend.previous-<timestamp>-<id> /var/www/pcep/frontend \
  --backup-root /home/micu/backups/pcep
```

Backend rollback uses the retained image: tag the chosen
`pcep-backend-rollback:<timestamp>` as `pcep_webapp-backend:latest`, then
`docker compose up -d --no-deps --no-build backend` and verify readiness/public
API. The 2026-09-18 pre-change image is `pcep-backend-rollback:20260918`.
It contains old vulnerable dependencies and predates the current release metadata
contract, so it is not a valid recovery image and should be retired by the bounded
retention process.
Preview bounded backend-image retention with `make backend-image-retention`.
The dry run considers only the exact `pcep-backend-rollback` repository, validates
the generated tag against the embedded `PCEP_RELEASE` and OCI revision, requires
`appuser`, rejects embedded runtime-secret names and refuses to select an image
used by any container. Invalid legacy images do not consume the minimum floor of
two contract-valid rollbacks. Before applying retention, vulnerability-scan the
retained image IDs and test the selected rollback procedure. After reviewing every
exact tag and immutable image ID, apply with:

```bash
backend/.venv/bin/python scripts/backend_image_retention.py --keep 5 --apply
```

The apply path rechecks tag identity and container use before each ordinary
`docker image rm`; it never invokes host-wide prune or force removal. Images in
other repositories, PostgreSQL images, build cache and other applications are
outside its allowlist. The dry-run and apply paths both take the same
`backend-maintenance` lock as deployment, so their inventory cannot overlap a
cooperating deploy/tag/rollback operation.

Routine deploys use the same validator automatically after creating the new rollback
tag. They preserve five images and may remove at most one tag, the normal one-in/
one-out transition. If a failed older run left more than one excess tag, or any exact
tag is invalid, deploy fails closed and preserves the inventory. Run the preview,
preserve incident evidence, scan and test the five retained immutable IDs, then use
the explicit reviewed apply command above before retrying. `--backend-image-keep`
accepts 2 through 100 for a reviewed exception; lowering the current bound must be a
manual reviewed cleanup whenever it would select more than one tag.
Question-content migrations 0003 through 0006 update existing rows in place,
preserve question/choice IDs and are reversible; they need no database restore
for an application rollback. Database restoration is a separate planned
maintenance operation into a suitable database, never an automatic pipe into the
running production database.

PostgreSQL runtime changes require a fresh verified logical backup, a successful
`scripts/check_postgres_container.sh` run and a clean `make audit-db-image` result.
Build and recreate only the database service, then wait for both database and backend
readiness before public smoke testing:

```bash
docker compose build db
make audit-db-image
docker compose up -d --no-deps --no-build db
docker compose ps
make production-smoke
```

Tag the previous database image before replacement. To roll back the image while
preserving the named PGDATA volume, retag it as
`pcep_webapp-postgres:16.16-alpine3.25`, recreate only `db` with `--no-build`, and
repeat the readiness and public smoke checks. Restoring a logical dump remains a
separate planned data operation and is not part of an image rollback.

When rotating the Django database password, update `POSTGRES_PASSWORD` in `.env`
and `PCEP_APP_PASSWORD` in `.env.db` atomically with the role password, then
recreate only `backend`. Rotating the administrator password updates the
`pcep_admin` role and `POSTGRES_PASSWORD` in `.env.db`; never add that value to
`.env` or the backend service.

## Public study pages

`/usr/local/sbin/pcep-seo-pages` is deployed from `scripts/pcep-seo-pages.py`.
`pcep-seo-pages.timer` regenerates the host pages weekly. It extracts questions
through the public API serializer: static pages must never contain the bank's
correct-answer flags, answer IDs or per-option explanations. Answers are obtained
only after interactive submission.

Each syllabus objective also has a page with study notes and worked questions that
do show their answers. They come from `backend/quiz/study_notes.py`, are written for
publication and are not bank questions. The backend tests run every worked snippet,
compare its real output with the published answer and reject near copies of a bank
snippet. After editing the notes, change `STUDY_NOTES_UPDATED`, deploy the backend
image and then start `pcep-seo-pages.service`: the generator reads the notes from
the running container. A generator newer than that image refuses to publish and
leaves the live pages in place. Study pages open the quiz through
`/?objective=<number>` or `/?module=<module>`, which only preselects the setup form.

The generator validates that contract, builds a complete
release beside the live tree and uses an atomic directory exchange; extraction,
validation or rendering failures leave the prior release untouched. Concurrent
publishers are rejected by a private lock. Before exchange, every generated file
and directory is fsynced from the leaves upward; the live parent is fsynced after
exchange. The prior tree is removed only after that durable cutover, and its
directory-entry removal is flushed separately. Failed pre-exchange staging is also
removed and parent-fsynced. If cleanup fails, the service journal retains both a
cleanup warning and the original generation error.

Validate and deploy the non-root, filesystem- and network-sandboxed service with:

```bash
pytest backend/quiz/tests/test_seo_pages.py
make check-systemd
sudo test -d /var/www/pcep/seo
sudo test ! -L /var/www/pcep/seo
sudo chown -R --no-dereference micu:micu /var/www/pcep/seo
sudo install -o root -g root -m 0755 scripts/pcep-seo-pages.py /usr/local/sbin/pcep-seo-pages
sudo install -o root -g root -m 0644 ops/systemd/pcep-seo-pages.service /etc/systemd/system/
sudo install -o root -g root -m 0644 ops/systemd/pcep-seo-pages.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now pcep-seo-pages.timer
sudo systemctl start pcep-seo-pages.service
sudo systemctl status pcep-seo-pages.service pcep-seo-pages.timer --no-pager
```

The one-time ownership change aligns the live directory with `User=micu`; its
parent is already owned by that account and is not writable by group or others.
The service has no IP networking and can write only below `/var/www/pcep`; it
reaches Docker only through the local Unix socket. That socket still grants broad
Docker-daemon authority, so the installed generator and unit must remain
root-owned and non-writable by `micu`. Back up the prior script, units and SEO
tree before deployment. Roll back by restoring all four together, reloading
systemd and regenerating the pages.
The 2026-09-18 security remediation backed up the previous generator and pages
under `/home/micu/backups/pcep/security-20260918`. Do not restore the vulnerable
pages. Search engines or third-party caches may retain historical answer content.

## API contracts and probes

`GET /api/live/` checks process liveness without accessing PostgreSQL.
`GET /api/health/` remains database readiness (200/up or 503/down); existing
container/monitor checks keep using it. All API responses carry `no-store`.
Grading accepts at most 100 unique question IDs and preserves submitted order.
IDs must be positive JSON integers within signed 64-bit range. Omitted/null
choices count as wrong; foreign choices and duplicate questions return 400 with
no answer feedback. Retrying the same valid submission is safe and stateless.
An invalid answer key returns 503 instead of an ambiguous score.
The frontend treats feedback as an untrusted API boundary: Practice, Exam and
Flashcards bind it to the requested question and selected choice, verify that the
correctness flag agrees with the returned correct choice, require both explanation
strings, reject fields outside the documented response contract and retain only the
four canonical feedback fields. A rejected Practice response leaves the current
question answerable so the learner can retry without recording a false result.
Exam review keeps each picked choice from the validated local grading payload; it
does not depend on identifiers being copied into the canonical feedback object.
`GET /api/search/` accepts a required 2–80 character `q`, optional valid module,
PCEP-30-02 objective and difficulty filters, and a `limit` from 1 to 20. It
performs one bounded query and returns only question ID, text, code, module,
objective and difficulty. Choices,
explanations and answer metadata are deliberately absent. A selected drill sends
only unique IDs to `quiz-set`, which returns fresh public choices under the
existing answer-leakage contract. ID-targeted requests preserve the requested order
after optional scope filters and apply `count` to that order; only ordinary unlisted
quiz sets are randomized. The learner may launch those selected IDs as Practice or
Flashcards; Flashcards use the same validated recovery format and never persist
answer metadata for an unrevealed question.
Editing the search term immediately aborts an in-flight request and clears its
results and selection. A late response for an older term therefore cannot appear
under the new query or launch a stale drill. Changing module, objective or difficulty
remounts the search boundary and provides the same cancellation behavior.
`GET /api/stats/` reports counts for all 15 objectives, and `quiz-set` accepts the
same objective filter. A module/objective mismatch is rejected instead of silently
returning an empty set. The full-mock preset rejects objective filters because its
distribution is fixed at module level.
`GET /api/quiz-set/?preset=pcep-30-02&count=30` returns an exact 7/8/7/8
module distribution for the 30-question, 40-minute full-mock flow. Preset
requests reject `ids`, module, objective or difficulty combinations, fail closed with 503
if any module lacks enough questions, and use the same public serializer as
other question reads. The preset models PCEP-30-02 timing and syllabus item
counts; the product discloses that its questions are single-choice while the
official exam also has multiple-select and interactive formats.
Custom Practice, Exam and Flashcard setup offers 5, 10, 20, 30 and 50 questions.
The five-question option remains random and filter-aware; it is separate from the
deterministic, syllabus-balanced daily challenge. If a selected scope contains fewer
questions than the chosen size, the API returns every available match and the active
session/timer use that actual count. The chosen size remains the setup preference for
the next quiz instead of being replaced by the temporary smaller result.
If the initial question request fails, the error screen offers a direct Retry with the
exact saved mode, filters, preset or targeted IDs. Back to setup remains available.
The normal loading guard prevents a second concurrent start while either request is in
flight; no active recovery record is created until a valid public question set arrives.
While that request is in flight, Cancel loading aborts it and returns to setup with the
chosen preferences intact. A late response cannot start a session or create recovery.
`GET /api/daily/` returns five public questions for the current
`Europe/Bucharest` date. Selection is deterministic for the date and production
secret, covers every populated syllabus module before filling the fifth slot, and
reads only IDs/modules during ranking. The returned questions use the same public
serializer as `quiz-set`; correctness and explanations remain server-side until
submission. Rotating `DJANGO_SECRET_KEY` can change that day's set. The browser
stores only the challenge date on the bounded attempt record, so completion and
score remain local and portable; replaying the challenge is allowed.
Django ignores X-Forwarded-Host; the origin proxy must overwrite Host and
X-Forwarded-For and supply X-Forwarded-Proto. NUM_PROXIES remains exactly 1.

## Question integrity

Audit the seed with `python manage.py audit_questions --fail-on-warnings` and
live data with `docker compose exec backend python manage.py audit_questions --database --fail-on-warnings`.
The database audit is read-only and reports affected database IDs. Questions
require four unique non-empty options, one boolean correct flag, an explanation
per option, valid module/difficulty and a non-empty prompt. The question admin
validates the complete inline set with the same snippet, syllabus, explanation
quality and exact-duplicate rules as the audit command. Its question list shows
the correct option (or an invalid-count warning) from one prefetched choice set;
the separate choice admin is view-only.
Migration `0011_choice_one_correct_choice_per_question` adds a partial unique
constraint that rejects a second correct choice for the same question even when
a write bypasses Django validation. PostgreSQL cannot express the complementary
cross-row requirement that a question has at least one correct choice with a
simple check constraint, so Admin, seed preflight, deployment audit and the API's
fail-closed 503 response continue to enforce and detect that half of the invariant.
Seed validation runs before any writes, including an explicitly requested reset.
Every question has one reviewed primary syllabus objective. The audit rejects
unknown or cross-module objectives and warns if any of the 15 objectives is empty.
The curated position table is protected by a content digest for each module, so a
question edit or reorder requires an explicit taxonomy review. The syllabus audit
also parses valid snippets and rejects set literals, set
comprehensions and `set()` calls because PCEP-30-02 defines its data-collection
scope as lists, tuples, dictionaries and strings. Invalid snippets used for syntax
questions retain the existing normalized-source fallback.
Migration `0003_label_empty_output_choice` changes only the empty wrong option
for `print(0 or "" or "x" or "y")` to `(empty output)`, preserving all IDs and
explanations. It is reversible and does not recreate the question bank.

## Local progress and portability

Progress now uses the versioned `pcep.progress` record. Valid legacy
`pcep.history`/`pcep.mistakes` records are read and migrate only after a complete
successful write. A failed import leaves the previous record intact. Each list
for history, mistakes, bookmarks and personal notes is bounded to 100 records;
each note is limited to 2,000 characters. The per-question review schedule is
bounded to 1,000 compact records. The progress screen exports backup format v4,
previews and merges strictly validated imports up to 8 MB, and still accepts
existing v1, v2 and v3 backups. If multiple files are selected while reads are in
flight, only the most recent selection can update the preview or error state.
History, mistakes, bookmarks, notes and the review schedule can be reset
independently. Backups contain public question options,
aggregate performance, optional confidence ratings, daily challenge dates,
bounded response-time totals, the optional `pcep-30-02` full-mock marker, review
dates and user-written notes, never answer keys or explanations. Keep backups
private if you want to keep your study history and notes private; nothing is
uploaded by these features.

Quiz setup accepts only the supported 5, 10, 20, 30 and 50 question preferences.
Older `pcep.settings` records that contain an actual short-scope result such as 1
are normalized to the 30-question default when setup reads them. This read is
non-destructive; storage changes only after the learner explicitly starts another
session. Active Practice, Exam and Flashcard recovery records continue to accept
their validated actual lengths from 1 through 100, so a short saved session is not
discarded by the preference migration.

Bookmarks are available on question cards. Bookmark and mistake drills fetch
current public question data using the bounded `ids` quiz-set filter, avoiding
stale choice IDs after admin edits. Targeted lists retain their intent order and
include up to 100 unique questions, matching the API and recovery limits instead
of silently truncating longer saved lists. Module/difficulty accuracy includes mixed
sessions completed in this version. Flashcard self-ratings are excluded from
graded accuracy. Older mixed attempts lack detailed breakdowns and remain visible
in history without invented module performance.

Personal notes are available during practice and in the completed-session review,
but hidden during exam simulation. They are rendered as plain React text, merged
by their last-updated timestamp during import and stored by question ID without
choices, correctness flags or explanations.

Completed practice, exam and flashcard sessions update an explainable local review
schedule. Consecutive successful reviews use 1, 3, 7 days and then double up to a
60-day cap. A missed or skipped question becomes due immediately. Due drills send
at most 20 question IDs to the existing quiz-set endpoint and receive fresh public
question data. The learner can answer that set in Practice or self-rate it as
Flashcards; the latter uses the same answer-safe reveal and crash-recovery path as a
custom deck. The schedule stores no choices, selected choice IDs, explanations or
correctness key. An optional per-question confidence value (`low`, `medium` or `high`)
is stored with the latest review. Dashboard mastery combines observed accuracy,
repetition and the achieved interval, and should be treated as a study signal rather
than an exam credential.

Adaptive study is also local and rule based. It ranks at most 20 unique question
IDs using a documented score: +100 when due, +60 while in the mistakes list, up to
+40 from observed error rate, up to +30 from the mastery gap, +20 when the latest
confidence is low, and a small +5/+10 medium/hard bonus. Questions at or above 80%
mastery are omitted unless currently due, missed or their latest recorded confidence
is low. Equal scores prefer the least recently attempted question, then its numeric
ID, so the plan is deterministic and testable. The ranked set can launch graded
Practice or self-rated Flashcards. Only the selected IDs are sent to `quiz-set`;
fresh public questions come back in the ranked priority order without answer metadata,
and Flashcards use the same validated answer-safe recovery path as every other custom
deck.

Dashboard momentum is derived only from the bounded local attempt history. Study
streaks count unique local calendar days and remain current through the day after
the latest session. Score trends compare up to five recent graded sessions with
an equally sized preceding window using question-weighted accuracy. Average pace
prefers measured time to the first answer for sessions created by this version;
legacy sessions fall back to total elapsed time divided by graded questions.
Confidence calibration compares aggregate high-confidence misses and
low-confidence successes. Flashcards count as study activity but are excluded from
performance, confidence calibration and pace because their result is self-rated.

## Active session recovery

Completion uses the active recovery record's ownership ID as the durable attempt ID
for Exam, Practice and Flashcards. The report opens only after the combined progress
snapshot is written and the matching recovery record is removed. If cleanup is blocked,
the last screen remains available for retry; finding that attempt ID in history makes the
retry idempotent, so history, mistakes and spaced-repetition counters are not applied a
second time. A recovery record owned by another tab is never removed.

### Exams

An in-progress exam is stored separately under the versioned
`pcep.activeExam` key. It contains only sanitized public questions, the learner's
selected choice IDs, optional confidence ratings, bounded time-to-first-answer
values, flags, current index, start time and original deadline. It never contains
correctness flags, explanations or a correct-choice ID, and it is not included in
progress exports. Only one active exam is retained. A failed grading request keeps
the exact answer, confidence and timing snapshot for a safe retry.

Each active exam also has an opaque local session ID. Resuming it rotates that
ID and transfers write ownership to the current tab. Other open tabs detect the
storage change, leave their stale in-memory exam and show the newly saved copy;
their later saves, completion cleanup or Quit action cannot overwrite or delete
the current owner's recovery data. An in-flight grading request is aborted on the
same conflict, and ownership is checked again before a result is persisted.
Recovery snapshots created before session IDs were introduced receive a
deterministic legacy ID when read and remain resumable.

On reload the setup screen requires an explicit choice: resume the saved exam or
discard it before starting any quiz or dashboard drill. The recovery countdown
uses the original wall-clock deadline and refreshes after timer suspension, focus
or visibility changes. Discard requires a second explicit confirmation. If the
deadline passes, the action changes to grading the locked saved answers; a network
failure keeps the recovery copy for retry. Successful grading, Quit and confirmed
Discard remove it. Strict schema validation rejects unknown questions/choices,
duplicate flags, invalid timestamps and extra top-level fields. Abandoned data
expires 24 hours after its deadline. Storage failure uses the existing persistence
warning and never blocks the live in-memory exam.

### Practice

An in-progress Practice session is stored separately under the versioned
`pcep.activePractice` key. The snapshot contains sanitized public questions,
current position, confidence, start time and an opaque ownership ID. Completed
items may contain feedback because the learner has already submitted those exact
answers. Every unanswered question passes through the public-question whitelist,
so its correct choice, explanations and correctness flags are never stored.
Practice recovery is local to the browser and is excluded from progress exports.

The snapshot is updated after a confidence change, successful submission or move
to the next question. Reload offers an explicit Resume or confirmed Discard;
resuming submitted feedback does not repeat the API request. Successful completion
records one normal attempt and removes the snapshot, while Quit discards it. Strict
validation binds every completed item to the corresponding question and choice,
checks correctness against the returned correct choice, bounds explanations and
response times, rejects unknown fields and expires snapshots after 24 hours.

Resuming rotates the Practice session ID. A stale tab detects the ownership change,
aborts an answer request in flight, returns to the recovery screen and cannot
overwrite or clear the new owner's copy. Browser storage failure raises the normal
persistence warning but does not block the in-memory session.

### Flashcards

Flashcards obtain the answer through the same rate-limited submission endpoint as
Practice, so the initial deck remains answer-safe. The reveal request carries an
AbortSignal and is cancelled on Quit or component teardown. Late responses cannot
update a different card. Returned feedback passes the shared strict validator before
rendering: the question and correct-choice relationship, booleans and bounded
explanation strings must all be valid. A malformed or failed response leaves the card
unrevealed and offers the normal retry path; it cannot be self-rated until valid
feedback arrives.

After a successful reveal, focus moves to **Review later** so the removed Reveal
button never leaves keyboard focus stranded. `1` selects **Review later** and `2`
selects **Got it**; Space or Enter reveals an unrevealed card. The controls expose
the same bindings through `aria-keyshortcuts`, the footer lists them, and the shared
shortcut guard suppresses them in editable fields, during composition, on key repeat
and with browser modifier keys.

An in-progress deck is stored under the versioned `pcep.activeFlashcards` key and
expires after 24 hours. The snapshot contains the sanitized public deck, current
position, completed self-ratings, start time and an opaque ownership ID. It may retain
the answer for the current card only after that learner has revealed it; all later
cards still pass through the public-question whitelist and contain no answer metadata.
The snapshot is local to the browser and excluded from progress exports.

Due reviews, saved mistakes and bookmarks may all start Flashcard decks. Each path
sends only bounded question IDs, fetches the current public question representation
from the API and then uses the same recovery boundary described above. A Flashcard
self-rating updates the existing local mistake and review schedule semantics; saved
bookmarks remain explicitly managed by the learner.

Reload offers explicit Resume or confirmed Discard. A revealed current card resumes
without repeating its answer request, while an unrevealed card returns cleanly.
Successful completion records one attempt and clears the snapshot; Quit discards it.
Strict validation binds completed ratings to their positional questions and correct
choices, bounds explanations, rejects unknown fields and enforces the deck/config
size. Resume rotates the session ID. A stale tab detects that ownership transfer,
aborts any reveal in flight, returns to the recovery screen and cannot overwrite or
delete the new owner's copy.

Practice, Exam and Flashcards now enter the completed report only after the combined
history, mistakes and study snapshot is stored successfully. If quota, permissions or
a newer schema prevents that write, the current mode and its active recovery record
remain intact. Practice exposes **Retry saving results**, Exam exposes **Retry
submission**, and the final Flashcard rating becomes selectable again. A successful
retry records the attempt once and only then clears the active recovery record.
The global persistence warning clears after a later storage write succeeds, so a
recovered browser does not continue reporting a stale failure. Failure and recovery
signals are tracked per storage key: saving a smaller active-session record cannot
hide a failed `pcep.progress` snapshot.

Progress, settings and active-session writes refuse to replace a storage schema
with a higher version number. A stale tab also leaves newer recovery data untouched
on read and clear, and shows a reload warning immediately or after a cross-tab
storage change. This prevents an older cached bundle from deleting data written by
a newer release.

Current-version progress writes emit an in-tab change signal, while other tabs use
the browser's `storage` event. Setup counters, the open dashboard and bookmark
controls therefore refresh without polling or a page reload. A personal note that
changes elsewhere refreshes while it is only being viewed. If the learner already
has that note open for editing, Save preserves the draft and reports the conflict;
a second deliberate Save may replace the newer stored note.

The Python runner limits source to 20,000 characters, output/tracebacks to
10,000 characters, queued/running jobs to four, startup to 30 seconds and each
execution to eight seconds. Timeout removes the complete runner iframe and worker;
later Run recreates both. Failed startup/crash also permits retry. The worker,
cross-origin bridge and learner-origin manager each enforce output bounds. Arbitrary
Python can reach its worker's JavaScript bridge, but the dedicated origin and CSP
deny access to the learner API, DOM, storage and cookies. CPU timeout is enforced;
browser memory exhaustion remains possible before termination.

The question audit canonicalizes valid Python snippets through the standard AST
before duplicate comparison. This catches semantically identical questions that
differ only in quote style or harmless formatting. Intentionally invalid teaching
snippets fall back to normalized source comparison and are not rejected merely for
being invalid Python. Every explanation must also contain at least 20 non-whitespace
characters. Strong editorial markers such as TODO/FIXME text, self-correction notes,
"original intent" or a failed-distractor remark are integrity errors in both seed and
database audit modes, so drafting artifacts cannot silently reach answer feedback.

Migration `0004_replace_duplicate_exception_question` replaces one duplicate
exception question with a distinct `try/except/else` exercise. It updates the
existing question and its four choices in place, preserving every database ID and
avoiding stale local bookmarks or interrupted exam selections.

Use `audit_questions --show-similar` to list conservative near-duplicate
candidates within the same module. These are informational because deliberate
contrast pairs can be very similar; `--fail-on-warnings` continues to fail only
on definite duplicates, coverage warnings and integrity errors. Migration
`0005_replace_equivalent_comprehension` replaces one logically equivalent list
comprehension while preserving its question and choice IDs.
Migration `0006_replace_out_of_syllabus_sets` replaces two equivalent set
questions with distinct `dict.values()` and dynamic `dict.items()` exercises from
objective 3.3. It updates rows and choices in place so local bookmarks and saved
exam selections keep valid IDs.
Migration `0007_add_question_objective` assigns the reviewed objective to existing
rows through frozen question signatures, then adds a database constraint requiring
the objective to belong to its module. It refuses unknown production questions
instead of assigning a guess. After migration, run `python manage.py seed_questions`
without `--update` or `--reset`; this safely creates only the four new questions
covering objectives 1.1 and 1.2 and preserves all existing question and choice IDs.

`seed_questions --update` is reserved for restoring reviewed fields on rows that
already have the expected four choices. It updates those choices in ID order and
preserves every question and choice ID. If a matching question has a structural
difference, such as a missing choice, the entire transaction is refused; repair
that case with a reviewed data migration rather than deleting and recreating rows.

Migrations `0008_replace_out_of_scope_constructs` and
`0009_replace_near_duplicate_questions` revise reviewed rows in place while
preserving their IDs and correct-option positions. Migration
`0010_add_foundations_coverage` adds three medium questions for the previously
thin lexis, keyword and instruction topics under objectives 1.1 and 1.2. It is a
no-op on an empty database because a later `seed_questions` run installs the
complete bank; on an existing bank it validates any matching row and refuses to
overwrite divergent content.

## Nginx production topology and hardening

The tracked vhost now matches the existing TLS deployment, including SEO,
ACME, sitemap and robots routes. It requires the installed Let's Encrypt
certificate, shared `block-dotfiles.conf`, and host Cloudflare real-IP and
`$from_cloudflare_origin` definitions. The shared tunnel connects to HTTPS
loopback; Nginx restores CF-Connecting-IP only for trusted peers and overwrites
X-Forwarded-For with that verified address. Django still trusts one proxy hop.

PCEP has an explicit ingress rule before the shared HTTPS catch-all. It fixes the
origin Host and SNI to the reviewed hostname and verifies the local Let's Encrypt
certificate, overriding the legacy global `noTLSVerify` only for PCEP:

```yaml
- hostname: pcep.micutu.com
  service: https://127.0.0.1:443
  originRequest:
    originServerName: pcep.micutu.com
    httpHostHeader: pcep.micutu.com
    noTLSVerify: false
    connectTimeout: 10s
```

Keep this rule after path/special-service rules and before the catch-all. Validate
the file and selected route, verify the origin certificate independently, then
restart because this systemd service has no reload action:

```bash
sudo cloudflared tunnel --config /etc/cloudflared/config.yml ingress validate
sudo cloudflared tunnel --config /etc/cloudflared/config.yml ingress rule \
  https://pcep.micutu.com/api/health/
openssl s_client -connect 127.0.0.1:443 -servername pcep.micutu.com \
  -verify_return_error -brief </dev/null
sudo systemctl restart cloudflared
make production-smoke
```

The pre-change mode-0600 backup is
`/home/micu/backups/pcep/cloudflared.config.20261004T123936Z.yml`. To roll back,
install it over `/etc/cloudflared/config.yml` as `root:root` mode 0600, validate,
restart only cloudflared and rerun the smoke. The restart reconnects the tunnel and
can briefly return an edge 530; it does not require an Nginx, Docker or database
restart.

Install `nginx/snippets/pcep-*.conf` as root-owned mode-0644 regular files under
`/etc/nginx/snippets/`, and install each tracked PCEP vhost as its mode-0644
regular file under `/etc/nginx/sites-available/`. Both entries under
`sites-enabled/` must be root-owned symlinks to those exact files, never copied
configurations; otherwise a deploy can update an inactive copy while Nginx keeps
serving stale security policy. Back up all replaced files outside
`sites-enabled/`, run `bash scripts/check_nginx.sh` before installation, then run
`sudo nginx -t`, `sudo systemctl reload nginx`, and
`make verify-nginx-installation`. The verifier fails on content drift, regular
enabled copies, wrong symlink targets, non-root ownership or modes other than 0644. The 2026-09-18 vhost backup is in
`/home/micu/backups/pcep/security-20260918/nginx.before`.

The public vhost deliberately returns 404 for both `/admin` and `/admin/`, and the
production Django settings neither install the admin application nor register its
URL route. The validated editor remains available only with `DEBUG=True` for local
maintenance. Compose pins `DJANGO_PRODUCTION=True` independently of the env file;
production startup is refused if `DJANGO_DEBUG=True`, and the deployer rechecks both
values on the live container after cutover. Do not restore the Django admin proxy
on the learner origin. A future operator interface requires a separate origin
protected by Cloudflare Access (or
equivalent), phishing-resistant MFA, explicit operator enrollment and a tested
emergency access procedure before its Nginx route is enabled.
The API has a shared 10 requests/second IP limit with a burst of 60, 64 KB body
limit, short connection timeout and JSON 413/429 errors. Both public vhosts declare
a 1 KiB normal client-header buffer and at most two 8 KiB large-header buffers on
HTTP and HTTPS; a single header larger than 8 KiB is rejected before it consumes a
Python worker, and version tokens stay disabled on both listeners. Those
Nginx-generated
errors carry `Cache-Control: no-store` and the same restrictive API CSP
(`default-src 'none'; frame-ancestors 'none'`) as proxied API responses. The analytics proxy exposes only
GET tracker script and POST event collection; its dashboard is not routed.
Hashed assets get immutable caching and real 404s for missing files; shell,
worker, Pyodide and study pages send no-cache/no-store/must-revalidate.
The exact `/manifest.webmanifest` location supplies
`application/manifest+json`; the stock Nginx MIME table otherwise serves that
extension as `application/octet-stream` and browsers may ignore installation
metadata.

The exact `/.well-known/security.txt` location publishes the RFC 9116 pointer to
GitHub private vulnerability reporting and must never use the SPA fallback. The
release publisher permits only `.well-known/security.txt` beneath a hidden path;
all other dotfiles remain rejected. Before its atomic directory swap, the publisher
copies the reviewed file atomically into the currently live release. The external
backup and immediate rollback therefore retain the disclosure channel even on the
first deployment; an unsafe live `.well-known` symlink or non-directory aborts the
publication. The temporary disclosure file and `.well-known` directory are fsynced
before publication continues, so a crash cannot silently remove that pointer from
the immediate rollback generation. Its `Expires` value is an intentional renewal gate: update it to a UTC
timestamp less than 365 days ahead, review that the private-advisory form and policy
links still work, and deploy before the smoke's 30-day renewal window begins ahead
of `2027-10-01T00:00:00Z`. The manually dispatched production smoke treats an expiry
inside that window, a cacheable or non-canonical document, a public-issue contact or
an HTML response as a production incident.
Cloudflare initially imposed its four-hour default TTL on plain no-cache
JavaScript responses. Public GET/HEAD requests now report BYPASS with the stronger
policy; verify both origin and public cache headers after each deployment. Common headers cover worker, SEO,
API and errors. The learner CSP permits scripts and telemetry only from the
same origin; Umami remains available through `/u/`, while Cloudflare beacon
origins are deliberately excluded. WASM compilation is limited to the separate
runner origin and neither origin grants unsafe-eval. COEP is deliberately not added: runner operation does
not require shared memory or cross-origin isolation.
Cloudflare may inject beacon or JavaScript-detection markup at the edge. The
strict CSP blocks both inline code and third-party script delivery, and Chromium
can report the expected violations; the origin response does not contain that
markup. Disable the corresponding Cloudflare features if they are unnecessary.
Do not broaden `script-src` or add dynamic hashes to accommodate injected code.
Structured PCEP Nginx logs at `/var/log/nginx/pcep_access.log` carry generated
request IDs, the original pre-SPA-fallback path, status, timing and the kind of
referring page (`search`, `study`, `site`, `other` or `none`), without client IPs,
referrer addresses, query strings, cookies or authorization headers. The isolated Nginx contract
proves that an unknown application path remains distinguishable from `/index.html`
while a canary query value never reaches the log. Existing Nginx log rotation
covers these files.

Nginx's fixed rate-limit diagnostic includes the client address and original
request, so the learner vhost emits routine `limit_req` messages at `notice`, below
its `warn` error-log threshold. Rejected requests remain observable as `429` entries
in the structured, redacted access log. The `/api/` location also raises its error-log
threshold to `crit`: request-level upstream failures remain visible as 5xx access-log
entries and through external health checks without copying learner query strings.
The isolated contract forces both a query-bearing `429` and an upstream failure and
rejects either canary in the error log. Other unexpected Nginx failures outside the
API can still include request context; all four PCEP access and error logs are
therefore operationally sensitive `www-data:adm` mode-0640 files and must not be
exported as public CI artifacts.

## Usage report

`make usage-report` prints weekly visits from search engines, quiz openings, started
quizzes and submitted answers, with the pages that search engines led to. The figures
come from the access log above, so they exist without analytics consent and contain
no visitor data. Study-page views include crawlers; quiz activity needs JavaScript and
is mostly people, including the operator. Use Google Search Console for impressions
and positions.

Access logs last 15 days. `pcep-usage-report.timer` therefore merges daily totals into
`/var/lib/pcep-usage-report/daily.json` every night; re-running it never counts a day
twice. The service runs as `micu` with the `adm` group for read access to the logs.
Install it together with the Nginx vhost that logs `source`:

```bash
make check-systemd
sudo install -o root -g root -m 0644 ops/systemd/pcep-usage-report.service /etc/systemd/system/
sudo install -o root -g root -m 0644 ops/systemd/pcep-usage-report.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now pcep-usage-report.timer
sudo systemctl start pcep-usage-report.service
make usage-report
```

Roll back by disabling the timer and removing both units and their state directory.

## Study interface and recovery

The exam navigator collapses initially on small screens, uses five mobile
columns with 44 px targets, and offers next-unanswered/next-flagged jumps.
The timer stays visible while scrolling, announces the one-minute warning
without reading every tick, and uses a real deadline. Submit confirmation wraps
and manages focus; quitting Practice, Exam or Flashcards asks before clearing the
recoverable session.
Question/result headings receive focus on navigation; answer options and
workspace navigation use native buttons. A skip link, visible focus, scrollable
keyboard-accessible code and reduced-motion styles apply throughout.
Keyboard help is available in the footer. Shortcuts ignore typing, modifiers,
composition and repeated keys. Offline and persistence warnings explain recovery.
A completed report can immediately refetch its ordered misses and low-confidence
correct answers as answer-safe Practice or Flashcards; the saved active session
still contains only public question fields until each answer is submitted/revealed.
A failed screen/chunk load offers reload and states the unsubmitted-session risk.
Axe and overflow checks run through the study screens in both themes at
360/390/430/768/1024/1280/1440 px; they supplement manual inspection, not a claim
of complete accessibility certification.

## PWA update and cache policy

`frontend/pwa.config.js` contains the tested cache policy. Only the public shell
is precached. The learner service worker never fetches or caches the runner bridge,
worker or Pyodide runtime; those files belong exclusively to the isolated origin.
On first load after migration, the app also deletes the retired
`pyodide-runtime-0.29.4` learner-origin cache; failure is harmless because no new
code requests those same-origin paths.
API/admin/static/media, study pages, analytics, asset/runtime paths and
robots/sitemap are exempt from offline SPA navigation fallback. A newly installed
worker remains waiting and shows a notice; the Reload action sends the worker's
`SKIP_WAITING` message after the learner finishes the session. The worker claims
the page only after that explicit activation, then the page reloads under the new
shell. Active tabs are not automatically reloaded. The download script validates
every pinned core file and stages downloads before replacing build inputs,
preserving an older runtime on failure. No answer database is downloaded for
offline use.
Umami is off by default. The shell contains inert tracker configuration and React
creates the same-origin script only after an explicit opt-in. Refusal does not
change quiz behavior, withdrawal records the choice and reloads the page to stop
the tracker, and browser Do Not Track always wins. The tracker excludes URL
query/hash data and is restricted to `pcep.micutu.com`
([tracker configuration](https://docs.umami.is/docs/tracker-configuration)); no
distinct ID, custom learner event or cookie is configured. Its script is pinned
with SHA-384 SRI, and the production smoke hashes the served bytes before declaring
the site healthy. The analytics proxy strips request credentials and response
cookies, authentication challenges, redirects and upstream CSP, and it ignores all
response-controlled `X-Accel-*` behavior. Collection responses are always
`no-store` with a deny-all document CSP.

An Umami upgrade is therefore fail-closed: changed tracker bytes stop analytics
but cannot execute. Fetch the candidate directly from loopback and through the
public proxy, prove the bytes match, review the script diff, then update the single
`integrity` value in `frontend/index.html` in a normal reviewed frontend release.
Never bypass this gate by removing SRI or weakening the learner CSP.

## Privacy notice and analytics retention

`/privacy/` is a first-class application route linked from every page. It documents
the controller and contact address, browser-local learner state, transient grading,
infrastructure logs, optional analytics, processors, retention, legal bases and data
subject rights. Update and review it before introducing accounts, payments, sync,
new telemetry or a provider. The contact address must remain monitored.

Self-hosted Umami retains data indefinitely by default, so
`scripts/analytics_retention.py` applies a separate 180-day limit to PCEP. It
requires the canonical PCEP website UUID and expected domain to match the Umami
database before deleting anything. It scopes every statement by website ID, removes
dependent rows before sessions, preserves a session referenced by recent data,
uses bounded lock/statement timeouts and rolls back unless `--apply` is explicit.
Output contains only deletion counts and the cutoff, never events or session data.
A preview is forbidden from writing success state. Only after the applied database
transaction commits does the service atomically publish a private two-field UTC
success marker in its systemd state directory; pre-replacement failure preserves
the prior marker.

Preview the exact current effect through a transient systemd unit. Omitting
`--apply` is intentional:

```bash
sudo systemd-run --quiet --wait --pipe --collect \
  --unit=pcep-analytics-retention-preview \
  --property=User=umami --property=Group=umami \
  --property=EnvironmentFile=/etc/umami/umami.env \
  /home/micu/PCEP_webApp/backend/.venv/bin/python \
  /home/micu/PCEP_webApp/scripts/analytics_retention.py \
  --website-id b37781f1-2c12-4d98-88f7-48cf10f000fd \
  --expected-domain pcep.micutu.com --retention-days 180
```

After the preview identifies only PCEP and the expected counts, install and run the
reviewed daily timer:

```bash
make check-systemd
sudo install -o root -g root -m 0644 \
  ops/systemd/pcep-analytics-retention.service /etc/systemd/system/
sudo install -o root -g root -m 0644 \
  ops/systemd/pcep-analytics-retention.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start pcep-analytics-retention.service
sudo systemctl enable --now pcep-analytics-retention.timer
systemctl status pcep-analytics-retention.service \
  pcep-analytics-retention.timer --no-pager
journalctl -u pcep-analytics-retention.service -n 20 --no-pager
```

The service runs daily at 02:17 local time as the existing unprivileged `umami`
account, receives its database URL from the root-managed Umami environment file,
can connect only to localhost and can write only its private systemd state directory.
After a successful applied run it grants `micu` traverse-only access to that
directory and read-only access to the marker; it does not grant access to the Umami
environment or database. Operations health independently validates the marker's
`umami` ownership, mode, exact shape and age. Its private mount namespace hides the
rest of every home
directory and exposes only the exact retention script, virtual environment and the
read-only uv-managed Python runtime to which that environment's interpreter symlink
resolves. Roll back by disabling the timer and removing these two units; if
analytics continues, update the public notice with the replacement retention control
rather than silently returning to indefinite storage.

## Static assets and CI

Production serves the Vite/SEO trees directly from their atomic host releases.
The learner API has no Django templates, admin route, uploads or dynamic static
assets, so the backend neither runs `collectstatic` nor receives static/media
volumes. This keeps its read-only filesystem guarantee meaningful. The publisher
still supports a separately reviewed static source if an operator surface is ever
reintroduced; that surface must remain on an access-controlled origin.

The public learner origin retires both the bare and descendant `/static` and
`/media` routes with a hardened `404`, `Cache-Control: no-store`, deny-all document
CSP and the shared security/request-ID headers. The old host trees are retained only
as rollback evidence and are not Nginx aliases. The isolated Nginx check mounts
sentinel files at the old alias paths and proves that none is served. The external
smoke uses previously nonexistent canary objects to verify the origin policy without
being confused by a legacy Cloudflare cache entry.

Cloudflare may continue serving a previously cached `200` for a legacy static URL
until that object's original 30-day lifetime ends. The origin can no longer refill
it, and a zone-wide purge is not justified. Treat 2026-11-12 as the cache-exhaustion
deadline based on the last 2026-10-13 cache fill observed during review. On or after
that date, the public smoke automatically adds the known legacy
`/static/admin/css/base.css` object to its strict `404` contract. No code or operator
action is needed to activate the deadline. A separately reviewed,
hostname-and-prefix-scoped purge may close the phase earlier; keep the dated check in
place as a regression guard before considering deletion of either retained host tree.

Do not run the destructive `seed-reset` target as deployment; it now requires
explicit `ALLOW_QUESTION_RESET=yes`.
CI cancels obsolete runs, caches npm/Python/Pyodide downloads, bounds Playwright
to two workers, uploads HTML reports/traces, validates the vhost with disposable
certificates in an isolated Nginx container, and builds the hardened backend.
`scripts/check_nginx.sh` first performs `nginx -t`, then boots that temporary TLS
vhost on a random loopback port. It verifies the complete Nginx-generated 413 and
429 API contracts: status, exact JSON body, no-store policy, restrictive CSP,
request ID and `Retry-After` on throttling. It also proves that a 7 KiB request
header reaches the fixture while a header larger than the declared 8 KiB field
limit is rejected at Nginx. The script uses a digest-pinned Nginx
image, gives the long-running fixture a fresh 128-bit ownership label, and removes
only full container IDs that still carry that exact token. Its generated files live
under a fixed `/tmp/pcep-nginx-check.*` prefix; cleanup requires that shape, a real
directory and no symlink before recursive removal. A client interruption after
daemon-side creation is therefore still found by label even before the shell assigns
the returned ID. The contract fails if it cannot prove both zero labelled containers
and removal of the exact temporary tree. The check never contacts the production
hostname.
Browser tests use mocked APIs; Python execution uses the real self-hosted runtime.
The push/pull-request CI never calls production. The manually dispatched dependency
audit only reads manifests and advisory services; the manually dispatched smoke
workflow performs only the bounded public checks documented above.

CI also supports an explicit manual dispatch so an operator can validate the exact
current `main` commit if GitHub misses a push event. This does not replace PR checks
or bypass branch protection:

```bash
gh workflow run ci.yml --ref main
gh run list --workflow ci.yml --branch main --event workflow_dispatch --limit 1
gh run watch <run-id> --exit-status
```
