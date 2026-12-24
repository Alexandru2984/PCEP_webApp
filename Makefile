PYTHON ?= backend/.venv/bin/python
PIP ?= backend/.venv/bin/pip
LOCK_COMPILER ?= backend/.venv/bin/pip-compile
PYTHON_BIN := $(if $(findstring /,$(PYTHON)),$(abspath $(PYTHON)),$(PYTHON))
PIP_BIN := $(if $(findstring /,$(PIP)),$(abspath $(PIP)),$(PIP))
LOCK_COMPILER_BIN := $(if $(findstring /,$(LOCK_COMPILER)),$(abspath $(LOCK_COMPILER)),$(LOCK_COMPILER))
NPM ?= npm
COMPOSE ?= docker compose
FRONTEND_ROOT ?= /var/www/pcep/frontend
BACKUP_ROOT ?= /home/micu/backups/pcep
DATABASE_BACKUP_ROOT ?= $(BACKUP_ROOT)/daily
DATABASE_BACKUP_KEEP ?= 30
PREDEPLOY_BACKUP_KEEP ?= 10
PREDEPLOY_BACKUP_RETENTION_FLAGS ?=
DATABASE_CONTAINER ?= pcep_db
DATABASE_RESTORE_CONTAINER ?= pcep_db_restore_check
DATABASE_RESTORE_FALLBACK_IMAGE ?= pcep_webapp-postgres:16.16-alpine3.25
PCEP_OFFSITE_REMOTE ?=
OFFSITE_RCLONE_CONFIG ?=
OFFSITE_BACKEND_PROFILE ?= cloudflare-r2-eu
OFFSITE_BACKUP_MAX_AGE_HOURS ?= 48
RELEASE_KEEP ?= 5
USAGE_HISTORY ?= /var/lib/pcep-usage-report/daily.json
ASSET_RETENTION_DAYS ?= 7
RELEASE ?= $(shell git describe --always --dirty --abbrev=12 --match '__pcep_no_matching_tag__' 2>/dev/null || printf development)
BACKEND_DEPLOY_FLAGS ?=
TRIVY_IMAGE ?= ghcr.io/aquasecurity/trivy:0.76.0@sha256:2416d1f74045b57274df1a340eee6b510cacd73c66a6ccb8da092b117eb7d222
TRIVY_CACHE ?= $(HOME)/.cache/pcep-trivy
BACKEND_IMAGE ?= pcep_webapp-backend:latest
DATABASE_IMAGE ?= pcep_webapp-postgres:16.16-alpine3.25
PRODUCTION_URL ?= https://pcep.micutu.com
PYTHON_RUNNER_ORIGIN ?= https://pcep-runner.micutu.com
CAPACITY_ORIGIN ?= http://127.0.0.1:8001
CAPACITY_HOST_HEADER ?= pcep.micutu.com
CAPACITY_DURATION ?= 20
CAPACITY_RATE ?= 15
CAPACITY_CONCURRENCY ?= 6

.PHONY: help install install-backend install-frontend lock-backend test test-backend test-frontend audit audit-backend audit-frontend audit-secrets audit-misconfig audit-image audit-db-image check-workflows check-systemd verify-nginx-installation verify-operations-installation verify-container-runtime host-maintenance-preflight host-maintenance-postflight build build-frontend compose-build-frontend fetch-pyodide django-check production-smoke capacity-smoke compose-up compose-build deploy-backend predeploy-backup-retention backup-database verify-database-restore separate-database-roles offsite-backup-preflight offsite-backup seed-reset deploy-frontend release-retention backend-image-retention usage-report status

help:
	@printf '%s\n' \
		'Targets:' \
		'  install          Install backend dev deps and frontend deps' \
		'  lock-backend     Regenerate hashed Python dependency locks' \
		'  test             Run backend and frontend checks' \
		'  audit            Run dependency, question, secret and config audits' \
		'  audit-secrets    Scan tracked files and complete Git history for secrets' \
		'  audit-misconfig  Scan tracked infrastructure for high/critical misconfigurations' \
		'  audit-image      Fail on fixable high/critical backend image CVEs' \
		'  audit-db-image   Fail on fixable high/critical PostgreSQL image CVEs' \
		'  check-workflows  Validate GitHub Actions syntax, shell and security' \
		'  check-systemd    Validate every operational systemd unit and drop-in' \
		'  verify-nginx-installation Verify active PCEP vhosts and snippets' \
		'  verify-operations-installation Verify installed systemd/SEO policy' \
		'  verify-container-runtime Verify live Docker isolation and topology' \
		'  host-maintenance-preflight Prove readiness and record private pre-reboot evidence' \
		'  host-maintenance-postflight Prove reboot, kernel activation and full recovery' \
		'  build            Build the frontend production bundle' \
		'  compose-build-frontend Build frontend through the pinned container' \
		'  django-check     Run Django production deploy checks' \
		'  production-smoke Check the read-only public production contract' \
		'  capacity-smoke   Run a bounded read-only test against local origin only' \
		'  compose-build    Rebuild the backend image with its release revision' \
		'  deploy-backend   Backup, validate and deploy one backend release' \
		'  predeploy-backup-retention Preview obsolete pre-deploy DB backups' \
		'  backup-database  Create and retain a verified daily-style DB backup' \
		'  verify-database-restore Restore the newest daily backup in isolation' \
		'  separate-database-roles One-time, backup-gated least-privilege migration' \
		'  offsite-backup-preflight Validate encrypted offsite config without upload' \
		'  offsite-backup   Upload and round-trip verify the newest daily backup' \
		'  compose-up       Start db + backend' \
		'  seed-reset       Reset and seed production DB in backend container' \
		'  deploy-frontend  Backup and publish frontend/dist to FRONTEND_ROOT' \
		'  release-retention Preview old release snapshots; never deletes' \
		'  backend-image-retention Preview obsolete PCEP rollback image tags' \
		'  usage-report     Show weekly visits and quiz activity' \
		'  status           Show git and docker compose status'

install: install-backend install-frontend

install-backend:
	"$(PIP_BIN)" install --require-hashes --only-binary=:all: -r backend/requirements-dev.txt

lock-backend:
	CUSTOM_COMPILE_COMMAND="make lock-backend" "$(LOCK_COMPILER_BIN)" --quiet --allow-unsafe --generate-hashes --resolver=backtracking --strip-extras --pip-args="--only-binary=:all:" --output-file backend/requirements.txt backend/requirements.in
	CUSTOM_COMPILE_COMMAND="make lock-backend" "$(LOCK_COMPILER_BIN)" --quiet --allow-unsafe --generate-hashes --resolver=backtracking --strip-extras --pip-args="--only-binary=:all:" --output-file backend/requirements-dev.txt backend/requirements-dev.in

install-frontend:
	NPM="$(NPM)" bash frontend/scripts/install-dependencies.sh

test: test-backend test-frontend

test-backend:
	cd backend && "$(PYTHON_BIN)" -m pytest -q

test-frontend: fetch-pyodide
	cd frontend && $(NPM) run test:pyodide-integrity && $(NPM) run test && $(NPM) run lint && $(NPM) run format:check && VITE_PCEP_RELEASE="$(RELEASE)" VITE_PYTHON_RUNNER_ORIGIN="$(PYTHON_RUNNER_ORIGIN)" $(NPM) run build

audit: audit-backend audit-frontend audit-secrets audit-misconfig

audit-backend:
	cd backend && DJANGO_SETTINGS_MODULE=pcep_project.test_settings "$(PYTHON_BIN)" manage.py audit_questions --fail-on-warnings
	cd backend && "$(PYTHON_BIN)" -m pip_audit -r requirements.txt
	cd backend && "$(PYTHON_BIN)" -m pip_audit -r requirements-dev.txt

audit-frontend:
	cd frontend && $(NPM) audit --audit-level=moderate
	cd frontend && $(NPM) audit signatures

audit-secrets:
	TRIVY_IMAGE="$(TRIVY_IMAGE)" bash scripts/check_tracked_secrets.sh

audit-misconfig:
	TRIVY_IMAGE="$(TRIVY_IMAGE)" bash scripts/check_tracked_misconfigurations.sh

audit-image:
	TRIVY_IMAGE="$(TRIVY_IMAGE)" TRIVY_CACHE="$(TRIVY_CACHE)" \
		bash scripts/audit_docker_image.sh "$(BACKEND_IMAGE)"

audit-db-image:
	TRIVY_IMAGE="$(TRIVY_IMAGE)" TRIVY_CACHE="$(TRIVY_CACHE)" \
		bash scripts/audit_docker_image.sh "$(DATABASE_IMAGE)"

check-workflows:
	bash scripts/check_github_workflows.sh

check-systemd:
	bash scripts/check_systemd_units.sh

verify-nginx-installation:
	"$(PYTHON_BIN)" scripts/verify_nginx_installation.py

verify-operations-installation:
	"$(PYTHON_BIN)" scripts/verify_operations_installation.py

verify-container-runtime:
	"$(PYTHON_BIN)" scripts/verify_container_runtime.py

host-maintenance-preflight:
	@test -n "$(HOST_MAINTENANCE_STATE)" || { printf '%s\n' 'HOST_MAINTENANCE_STATE is required.'; exit 1; }
	"$(PYTHON_BIN)" scripts/host_maintenance_check.py preflight --state-file "$(HOST_MAINTENANCE_STATE)"

host-maintenance-postflight:
	@test -n "$(HOST_MAINTENANCE_STATE)" || { printf '%s\n' 'HOST_MAINTENANCE_STATE is required.'; exit 1; }
	"$(PYTHON_BIN)" scripts/host_maintenance_check.py postflight --state-file "$(HOST_MAINTENANCE_STATE)"

build: build-frontend

build-frontend: fetch-pyodide
	cd frontend && VITE_PCEP_RELEASE="$(RELEASE)" VITE_PYTHON_RUNNER_ORIGIN="$(PYTHON_RUNNER_ORIGIN)" $(NPM) run build

# Match the bind-mounted source/output ownership instead of assuming host UID 1000.
# HOME/cache stay on the disposable container filesystem for arbitrary host UIDs.
compose-build-frontend:
	$(COMPOSE) --profile build run --rm --user "$$(id -u):$$(id -g)" --env HOME=/tmp --env NPM_CONFIG_CACHE=/tmp/npm-cache --env VITE_PYTHON_RUNNER_ORIGIN="$(PYTHON_RUNNER_ORIGIN)" frontend-builder

# Self-hosted Python runtime for the in-browser code runner (git-ignored, ~12 MB).
# Reused only when every pinned runtime hash matches, so repeat builds stay fast.
fetch-pyodide:
	cd frontend && $(NPM) run fetch-pyodide

django-check:
	cd backend && DJANGO_SETTINGS_MODULE=pcep_project.settings DJANGO_DEBUG=False DJANGO_SECRET_KEY=a-sufficiently-long-production-secret-key-for-local-check DJANGO_ALLOWED_HOSTS=pcep.micutu.com POSTGRES_DB=pcep_db POSTGRES_USER=pcep_user POSTGRES_PASSWORD=dummy POSTGRES_HOST=localhost POSTGRES_PORT=5432 "$(PYTHON_BIN)" manage.py check --deploy --fail-level WARNING

production-smoke:
	"$(PYTHON_BIN)" scripts/production_smoke.py --base-url "$(PRODUCTION_URL)" --runner-url "$(PYTHON_RUNNER_ORIGIN)"

capacity-smoke:
	"$(PYTHON_BIN)" scripts/capacity_smoke.py --origin "$(CAPACITY_ORIGIN)" --host-header "$(CAPACITY_HOST_HEADER)" --duration "$(CAPACITY_DURATION)" --rate "$(CAPACITY_RATE)" --concurrency "$(CAPACITY_CONCURRENCY)"

compose-build:
	PCEP_RELEASE="$(RELEASE)" $(COMPOSE) build backend

deploy-backend:
	"$(PYTHON_BIN)" scripts/deploy_backend.py --backup-root "$(BACKUP_ROOT)" --database-backup-keep "$(PREDEPLOY_BACKUP_KEEP)" --release "$(RELEASE)" $(BACKEND_DEPLOY_FLAGS)

predeploy-backup-retention:
	"$(PYTHON_BIN)" scripts/deployment_backup_retention.py --backup-root "$(BACKUP_ROOT)" --keep "$(PREDEPLOY_BACKUP_KEEP)" $(PREDEPLOY_BACKUP_RETENTION_FLAGS)

backup-database:
	"$(PYTHON_BIN)" scripts/database_backup.py --backup-root "$(DATABASE_BACKUP_ROOT)" --keep "$(DATABASE_BACKUP_KEEP)"

verify-database-restore:
	"$(PYTHON_BIN)" scripts/database_restore_check.py --backup-root "$(DATABASE_BACKUP_ROOT)" --source-container "$(DATABASE_CONTAINER)" --restore-container "$(DATABASE_RESTORE_CONTAINER)" --fallback-image "$(DATABASE_RESTORE_FALLBACK_IMAGE)"

separate-database-roles:
	@test "$(CONFIRM_DATABASE_ROLE_SEPARATION)" = "yes" || { printf '%s\n' 'Set CONFIRM_DATABASE_ROLE_SEPARATION=yes after reviewing the role-separation runbook.'; exit 1; }
	"$(PYTHON_BIN)" scripts/separate_database_roles.py --apply --backup-root "$(BACKUP_ROOT)" --database-container "$(DATABASE_CONTAINER)" --fallback-image "$(DATABASE_RESTORE_FALLBACK_IMAGE)"

offsite-backup-preflight:
	@test -n "$(PCEP_OFFSITE_REMOTE)" || { printf '%s\n' 'PCEP_OFFSITE_REMOTE is required.'; exit 1; }
	@test -n "$(OFFSITE_RCLONE_CONFIG)" || { printf '%s\n' 'OFFSITE_RCLONE_CONFIG is required.'; exit 1; }
	"$(PYTHON_BIN)" scripts/database_offsite_backup.py --backup-root "$(DATABASE_BACKUP_ROOT)" --remote "$(PCEP_OFFSITE_REMOTE)" --rclone-config "$(OFFSITE_RCLONE_CONFIG)" --backend-profile "$(OFFSITE_BACKEND_PROFILE)" --max-age-hours "$(OFFSITE_BACKUP_MAX_AGE_HOURS)" --preflight-only

offsite-backup:
	@test -n "$(PCEP_OFFSITE_REMOTE)" || { printf '%s\n' 'PCEP_OFFSITE_REMOTE is required.'; exit 1; }
	@test -n "$(OFFSITE_RCLONE_CONFIG)" || { printf '%s\n' 'OFFSITE_RCLONE_CONFIG is required.'; exit 1; }
	"$(PYTHON_BIN)" scripts/database_offsite_backup.py --backup-root "$(DATABASE_BACKUP_ROOT)" --remote "$(PCEP_OFFSITE_REMOTE)" --rclone-config "$(OFFSITE_RCLONE_CONFIG)" --backend-profile "$(OFFSITE_BACKEND_PROFILE)" --max-age-hours "$(OFFSITE_BACKUP_MAX_AGE_HOURS)"

compose-up:
	$(COMPOSE) up -d

seed-reset:
	@test "$(ALLOW_QUESTION_RESET)" = "yes" || { printf "%s\n" "Reset changes live question IDs. Explicitly set ALLOW_QUESTION_RESET=yes to proceed."; exit 1; }
	$(COMPOSE) exec backend python manage.py audit_questions --fail-on-warnings
	$(COMPOSE) exec backend python manage.py seed_questions --reset

deploy-frontend: build-frontend
	"$(PYTHON_BIN)" scripts/publish_release.py frontend/dist "$(FRONTEND_ROOT)" --backup-root "$(BACKUP_ROOT)" --asset-retention-days "$(ASSET_RETENTION_DAYS)"

release-retention:
	"$(PYTHON_BIN)" scripts/release_retention.py "$(FRONTEND_ROOT)" --backup-root "$(BACKUP_ROOT)" --keep "$(RELEASE_KEEP)"

backend-image-retention:
	"$(PYTHON_BIN)" scripts/backend_image_retention.py --keep "$(RELEASE_KEEP)"

usage-report:
	"$(PYTHON_BIN)" scripts/usage_report.py show --history "$(USAGE_HISTORY)"

status:
	git status --short --branch
	$(COMPOSE) ps
