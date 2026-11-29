import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest


spec = importlib.util.spec_from_file_location(
    'database_offsite_backup',
    Path(__file__).resolve().parents[3] / 'scripts/database_offsite_backup.py',
)
offsite = importlib.util.module_from_spec(spec)
spec.loader.exec_module(offsite)


def complete_backup(root, stamp='20261005T010000Z'):
    backup = root / f'pcep_db_daily_{stamp}.sql.gz'
    backup.write_bytes(b'compressed database backup')
    backup.chmod(0o600)
    checksum = backup.with_name(f'{backup.name}.sha256')
    checksum.write_text(
        f'{hashlib.sha256(backup.read_bytes()).hexdigest()}  {backup.name}\n'
    )
    checksum.chmod(0o600)
    return backup, checksum


def crypt_config(name='pcep-crypt'):
    return f"""
[r2]
type = s3
provider = Cloudflare
access_key_id = dedicated-access-key
secret_access_key = XXX
endpoint = https://0123456789abcdef0123456789abcdef.eu.r2.cloudflarestorage.com
region = auto
no_check_bucket = true

[{name}]
type = crypt
remote = r2:pcep-backups/encrypted
password = XXX
password2 = XXX
filename_encryption = standard
directory_name_encryption = true
"""


def google_drive_config(name='pcep-drive-crypt'):
    return f"""
[pcep-drive]
type = drive
client_id = dedicated-client-id.apps.googleusercontent.com
client_secret = XXX
scope = drive.file
token = XXX

[{name}]
type = crypt
remote = pcep-drive:pcep-offsite/encrypted
password = XXX
password2 = XXX
filename_encryption = standard
directory_name_encryption = true
"""


@pytest.mark.parametrize(
    'value',
    ['', 'remote:', 'remote', 'remote:/root', 'remote:path/', 'remote:a//b', 'remote:a/../b', '-bad:path'],
)
def test_rejects_unsafe_or_non_dedicated_remote_paths(value):
    with pytest.raises(offsite.OffsiteBackupError):
        offsite.parse_remote(value)


def test_accepts_a_dedicated_encrypted_remote_path():
    assert offsite.parse_remote('pcep-crypt:pcep/database/daily') == (
        'pcep-crypt',
        'pcep/database/daily',
    )


def test_backup_freshness_rejects_stale_and_future_timestamps(tmp_path):
    current = datetime(2026, 10, 5, 3, tzinfo=timezone.utc)
    fresh = tmp_path / 'pcep_db_daily_20261005T010000Z.sql.gz'
    offsite.verify_backup_freshness(fresh, 6, current)

    stale = tmp_path / 'pcep_db_daily_20261004T010000Z.sql.gz'
    with pytest.raises(offsite.OffsiteBackupError, match='older than 6 hours'):
        offsite.verify_backup_freshness(stale, 6, current)

    future = tmp_path / 'pcep_db_daily_20261005T040000Z.sql.gz'
    with pytest.raises(offsite.OffsiteBackupError, match='in the future'):
        offsite.verify_backup_freshness(future, 6, current)


@pytest.mark.parametrize('value', [0, 169, 'invalid'])
def test_backup_freshness_window_is_bounded(value):
    with pytest.raises(Exception, match='hours'):
        offsite.bounded_hours(value)


@pytest.mark.parametrize(
    'replacement,message',
    [
        ('type = s3', 'crypt remote'),
        ('filename_encryption = off', 'filename mode'),
        ('directory_name_encryption = false', 'Directory-name'),
        ('password2 =', 'second salt'),
        ('remote = r2:', 'non-root'),
    ],
)
def test_crypt_configuration_is_fail_closed(replacement, message):
    lines = crypt_config().splitlines()
    key = replacement.split('=', 1)[0].strip()
    changed = '\n'.join(
        replacement if line.startswith(f'{key} =') else line for line in lines
    )
    with pytest.raises(offsite.OffsiteBackupError, match=message):
        offsite.parse_redacted_remote(changed, 'pcep-crypt')


@pytest.mark.parametrize(
    'wrapped',
    [
        'r2:/bucket/pcep',
        'r2:bucket/pcep/',
        'r2:bucket//pcep',
        'r2:bucket/../pcep',
        '-bad:bucket/pcep',
    ],
)
def test_crypt_configuration_rejects_unsafe_wrapped_paths(wrapped):
    changed = crypt_config().replace(
        'remote = r2:pcep-backups/encrypted', f'remote = {wrapped}'
    )
    with pytest.raises(offsite.OffsiteBackupError, match='safe segments'):
        offsite.parse_redacted_remote(changed, 'pcep-crypt')


def test_crypt_configuration_rejects_self_wrapping_remote():
    changed = crypt_config().replace(
        'remote = r2:pcep-backups/encrypted',
        'remote = pcep-crypt:pcep-backups/encrypted',
    )
    with pytest.raises(offsite.OffsiteBackupError, match='must not wrap itself'):
        offsite.parse_redacted_remote(changed, 'pcep-crypt')


def test_backend_diagnostics_fail_preflight():
    calls = []

    def runner(rclone, config, arguments, **_kwargs):
        calls.append((rclone, config, arguments))
        if arguments == ['config', 'redacted']:
            return SimpleNamespace(stdout=crypt_config(), stderr='', returncode=0)
        raise offsite.OffsiteBackupError(
            'rclone backend emitted a diagnostic: retiring shared client'
        )

    with pytest.raises(offsite.OffsiteBackupError, match='retiring shared client'):
        offsite.validate_crypt_remote(
            'pcep-crypt', 'rclone', Path('/config'), runner
        )
    assert len(calls) == 2


def test_cloudflare_r2_eu_profile_accepts_minimal_dedicated_config():
    backend_name, backend_path = offsite.parse_redacted_remote(
        crypt_config(), 'pcep-crypt'
    )

    offsite.validate_cloudflare_r2_eu_backend(
        crypt_config(), 'pcep-crypt', backend_name, backend_path
    )


@pytest.mark.parametrize(
    'original,replacement,message',
    [
        ('provider = Cloudflare', 'provider = AWS', 'Cloudflare S3'),
        (
            'endpoint = https://0123456789abcdef0123456789abcdef.eu.r2.cloudflarestorage.com',
            'endpoint = https://0123456789abcdef0123456789abcdef.r2.cloudflarestorage.com',
            'EU endpoint',
        ),
        ('region = auto', 'region = us-east-1', 'region'),
        ('no_check_bucket = true', 'no_check_bucket = false', 'bucket creation'),
        ('access_key_id = dedicated-access-key', 'access_key_id =', 'static token'),
        ('secret_access_key = XXX', 'secret_access_key =', 'static token'),
        ('no_check_bucket = true', 'no_check_bucket = true\nenv_auth = true', 'ambient'),
        ('no_check_bucket = true', 'no_check_bucket = true\nsession_token = XXX', 'session token'),
        (
            'remote = r2:pcep-backups/encrypted',
            'remote = r2:pcep-backups/other',
            'bucket-name/encrypted',
        ),
        (
            'no_check_bucket = true',
            'no_check_bucket = true\nacl = public-read',
            'outside the approved profile',
        ),
    ],
)
def test_cloudflare_r2_eu_profile_rejects_unsafe_backend(
    original, replacement, message
):
    changed = crypt_config().replace(original, replacement)
    backend_name, backend_path = offsite.parse_redacted_remote(
        changed, 'pcep-crypt'
    )

    with pytest.raises(offsite.OffsiteBackupError, match=message):
        offsite.validate_cloudflare_r2_eu_backend(
            changed, 'pcep-crypt', backend_name, backend_path
        )


def test_cloudflare_r2_eu_profile_rejects_extra_remote():
    changed = f'{crypt_config()}\n[shared]\ntype = drive\n'
    backend_name, backend_path = offsite.parse_redacted_remote(
        changed, 'pcep-crypt'
    )

    with pytest.raises(offsite.OffsiteBackupError, match='only the crypt and backend'):
        offsite.validate_cloudflare_r2_eu_backend(
            changed, 'pcep-crypt', backend_name, backend_path
        )


def test_google_drive_profile_accepts_dedicated_drive_file_config():
    backend_name, backend_path = offsite.parse_redacted_remote(
        google_drive_config(), 'pcep-drive-crypt'
    )

    offsite.validate_google_drive_backend(
        google_drive_config(), 'pcep-drive-crypt', backend_name, backend_path
    )


@pytest.mark.parametrize(
    'profile,scope',
    [('google-drive', 'drive.file'), ('google-drive-existing-account', 'drive')],
)
def test_google_drive_profile_dispatch_instantiates_the_encrypted_backend(profile, scope):
    calls = []

    def runner(_rclone, _config, arguments, **_kwargs):
        calls.append(arguments)
        if arguments == ['config', 'redacted']:
            return SimpleNamespace(
                stdout=google_drive_config().replace('scope = drive.file', f'scope = {scope}'),
                stderr='', returncode=0,
            )
        return SimpleNamespace(
            stdout=json.dumps({'String': 'Encrypted drive root'}),
            stderr='',
            returncode=0,
        )

    offsite.validate_crypt_remote(
        'pcep-drive-crypt',
        'rclone',
        Path('/config'),
        runner,
        backend_profile=profile,
    )

    assert calls == [
        ['config', 'redacted'],
        ['backend', 'features', 'pcep-drive-crypt:', '--json'],
    ]


@pytest.mark.parametrize(
    'original,replacement,message',
    [
        ('type = drive', 'type = dropbox', 'Google Drive backend'),
        ('client_id = dedicated-client-id.apps.googleusercontent.com', 'client_id =', 'OAuth client'),
        ('client_secret = XXX', 'client_secret =', 'OAuth client'),
        ('scope = drive.file', 'scope = drive', 'exactly drive.file'),
        ('token = XXX', 'token =', 'interactive OAuth token'),
        (
            'remote = pcep-drive:pcep-offsite/encrypted',
            'remote = pcep-drive:other/encrypted',
            'pcep-offsite/encrypted',
        ),
        (
            'scope = drive.file',
            'scope = drive.file\nservice_account_file = /secret.json',
            'outside the approved profile',
        ),
        (
            'scope = drive.file',
            'scope = drive.file\nroot_folder_id = shared-folder',
            'outside the approved profile',
        ),
    ],
)
def test_google_drive_profile_rejects_broad_or_ambient_access(
    original, replacement, message
):
    changed = google_drive_config().replace(original, replacement)
    backend_name, backend_path = offsite.parse_redacted_remote(
        changed, 'pcep-drive-crypt'
    )

    with pytest.raises(offsite.OffsiteBackupError, match=message):
        offsite.validate_google_drive_backend(
            changed, 'pcep-drive-crypt', backend_name, backend_path
        )


def test_google_drive_profile_rejects_an_extra_remote():
    changed = f'{google_drive_config()}\n[shared]\ntype = drive\n'
    backend_name, backend_path = offsite.parse_redacted_remote(
        changed, 'pcep-drive-crypt'
    )

    with pytest.raises(offsite.OffsiteBackupError, match='only the crypt and backend'):
        offsite.validate_google_drive_backend(
            changed, 'pcep-drive-crypt', backend_name, backend_path
        )


@pytest.mark.parametrize(
    'original,replacement,message',
    [
        ('scope = drive', 'scope = drive.readonly', 'exactly drive'),
        ('client_secret = XXX', 'client_secret =', 'OAuth client'),
        ('token = XXX', 'token =', 'interactive OAuth token'),
        ('pcep-offsite/encrypted', 'other/encrypted', 'pcep-offsite/encrypted'),
        ('scope = drive', 'scope = drive\nservice_account_file = /secret.json', 'approved profile'),
    ],
)
def test_existing_account_profile_preserves_backend_boundaries(original, replacement, message):
    config = google_drive_config().replace('scope = drive.file', 'scope = drive')
    config = config.replace(original, replacement)
    backend_name, backend_path = offsite.parse_redacted_remote(config, 'pcep-drive-crypt')
    with pytest.raises(offsite.OffsiteBackupError, match=message):
        offsite.validate_google_drive_backend(
            config, 'pcep-drive-crypt', backend_name, backend_path,
            existing_account=True,
        )


def test_existing_account_profile_rejects_unrelated_remotes():
    config = google_drive_config().replace('scope = drive.file', 'scope = drive')
    config += '\n[unrelated]\ntype = drive\n'
    with pytest.raises(offsite.OffsiteBackupError, match='only the crypt and backend'):
        offsite.validate_google_drive_backend(
            config, 'pcep-drive-crypt', 'pcep-drive', 'pcep-offsite/encrypted',
            existing_account=True,
        )


def test_crypt_profile_rejects_unapproved_options():
    changed = crypt_config().replace(
        'directory_name_encryption = true',
        'directory_name_encryption = true\npass_bad_blocks = true',
    )

    with pytest.raises(offsite.OffsiteBackupError, match='approved profile'):
        offsite.parse_redacted_remote(changed, 'pcep-crypt')


def test_round_trip_uploads_only_verified_pair_without_deleting(tmp_path, monkeypatch):
    backup_root = tmp_path / 'daily'
    backup_root.mkdir(mode=0o700)
    backup, checksum = complete_backup(backup_root)
    config = tmp_path / 'rclone.conf'
    config.write_text(crypt_config())
    config.chmod(0o600)
    remote_objects = {}
    commands = []
    status_root = tmp_path / 'status'
    status_root.mkdir(mode=0o700)
    status = status_root / 'last-success'

    monkeypatch.setattr(
        offsite,
        'validate_crypt_remote',
        lambda *_args, **_kwargs: None,
    )

    def runner(_rclone, _config, arguments, **_kwargs):
        commands.append(arguments)
        assert arguments[0] == 'copyto'
        source, destination = arguments[-2:]
        if source.startswith('pcep-crypt:'):
            Path(destination).write_bytes(remote_objects[source])
        else:
            remote_objects[destination] = Path(source).read_bytes()
        return SimpleNamespace(stdout='', stderr='', returncode=0)

    result = offsite.execute(
        backup_root,
        'pcep-crypt:pcep/database/daily',
        config,
        status_file=status,
        now=datetime(2026, 10, 5, 2, tzinfo=timezone.utc),
        runner=runner,
    )

    assert result == backup
    assert set(remote_objects) == {
        f'pcep-crypt:pcep/database/daily/{backup.name}',
        f'pcep-crypt:pcep/database/daily/{checksum.name}',
    }
    assert len(commands) == 4
    assert all(command[0] == 'copyto' for command in commands)
    assert all(command[0] not in {'delete', 'deletefile', 'purge', 'sync'} for command in commands)
    assert status.stat().st_mode & 0o777 == 0o600
    assert status.read_text() == (
        'timestamp=2026-10-05T02:00:00Z\n'
        f'backup={backup.name}\n'
        'remote=pcep-crypt\n'
        f'sha256={hashlib.sha256(backup.read_bytes()).hexdigest()}\n'
    )


def test_round_trip_rejects_remote_corruption(tmp_path, monkeypatch):
    backup_root = tmp_path / 'daily'
    backup_root.mkdir(mode=0o700)
    complete_backup(backup_root)
    config = tmp_path / 'rclone.conf'
    config.write_text(crypt_config())
    config.chmod(0o600)
    remote_objects = {}
    status_root = tmp_path / 'status'
    status_root.mkdir(mode=0o700)
    status = status_root / 'last-success'
    status.write_text('previous-success\n')

    monkeypatch.setattr(
        offsite,
        'validate_crypt_remote',
        lambda *_args, **_kwargs: None,
    )

    def runner(_rclone, _config, arguments, **_kwargs):
        source, destination = arguments[-2:]
        if source.startswith('pcep-crypt:'):
            content = remote_objects[source]
            if source.endswith('.sql.gz'):
                content = b'tampered remotely'
            Path(destination).write_bytes(content)
        else:
            remote_objects[destination] = Path(source).read_bytes()
        return SimpleNamespace(stdout='', stderr='', returncode=0)

    with pytest.raises(offsite.OffsiteBackupError, match='round-trip checksum'):
        offsite.execute(
            backup_root,
            'pcep-crypt:pcep/database/daily',
            config,
            status_file=status,
            now=datetime(2026, 10, 5, 2, tzinfo=timezone.utc),
            runner=runner,
        )
    assert status.read_text() == 'previous-success\n'


@pytest.mark.parametrize('mode', [0o640, 0o606])
def test_config_requires_private_real_file(tmp_path, mode):
    config = tmp_path / 'rclone.conf'
    config.write_text(crypt_config())
    config.chmod(mode)
    with pytest.raises(offsite.OffsiteBackupError, match='mode 0600'):
        offsite.validate_rclone_config(config)

    target = tmp_path / 'real.conf'
    shutil.copyfile(config, target)
    config.unlink()
    config.symlink_to(target)
    with pytest.raises(offsite.OffsiteBackupError, match='real file'):
        offsite.validate_rclone_config(config)


def test_success_status_rejects_unsafe_directory_and_symlink(tmp_path):
    backup = tmp_path / 'pcep_db_daily_20261005T010000Z.sql.gz'
    status_root = tmp_path / 'status'
    status_root.mkdir(mode=0o770)
    # mkdir applies the process umask; force the unsafe mode so this assertion
    # behaves identically on developer machines and hosted CI runners.
    status_root.chmod(0o770)
    status = status_root / 'last-success'
    current = datetime(2026, 10, 5, 2, tzinfo=timezone.utc)

    with pytest.raises(offsite.OffsiteBackupError, match='not writable'):
        offsite.write_success_status(
            status, backup, 'pcep-crypt', 'a' * 64, current
        )

    status_root.chmod(0o700)
    target = status_root / 'target'
    target.write_text('old status')
    status.symlink_to(target)
    with pytest.raises(offsite.OffsiteBackupError, match='real file'):
        offsite.write_success_status(
            status, backup, 'pcep-crypt', 'a' * 64, current
        )


def test_preflight_does_not_transfer_data(tmp_path, monkeypatch):
    backup_root = tmp_path / 'daily'
    backup_root.mkdir(mode=0o700)
    backup, _checksum = complete_backup(backup_root)
    config = tmp_path / 'rclone.conf'
    config.write_text(crypt_config())
    config.chmod(0o600)
    validated = []

    monkeypatch.setattr(
        offsite,
        'validate_crypt_remote',
        lambda name, *_args, **_kwargs: validated.append(name),
    )

    assert offsite.execute(
        backup_root,
        'pcep-crypt:pcep/database/daily',
        config,
        preflight_only=True,
        now=datetime(2026, 10, 5, 2, tzinfo=timezone.utc),
        runner=lambda *_args, **_kwargs: pytest.fail('no transfer expected'),
    ) == backup
    assert validated == ['pcep-crypt']
