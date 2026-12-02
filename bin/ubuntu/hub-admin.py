#!/usr/bin/python3 -I
"""Fixed-purpose Linux hub maintenance. Installed root-owned; no paths from callers."""
import datetime
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile

CONFIG = '/etc/centrifugo/config.json'
BINARY = '/usr/local/bin/centrifugo'
REQUIRED = {
    'data': {'allow_subscribe_for_client': True, 'allow_subscribe_for_anonymous': True},
    'user': {'allow_subscribe_for_client': True, 'allow_user_limited_channels': True},
    'device': {'allow_subscribe_for_client': True},
}


def missing(config):
    namespaces = config.get('channel', {}).get('namespaces', [])
    if not isinstance(namespaces, list):
        raise ValueError('Invalid namespaces')
    result = []
    for name, options in REQUIRED.items():
        matches = [item for item in namespaces if isinstance(item, dict) and item.get('name') == name]
        if len(matches) > 1:
            raise ValueError('Duplicate namespace')
        if not matches or any(matches[0].get(key) is not value for key, value in options.items()):
            result.append(name)
    return result


def run(args):
    return subprocess.run(args, capture_output=True, timeout=15, check=False)


def status(config):
    return {'configured': True, 'running': run(['/usr/bin/systemctl', 'is-active', '--quiet', 'centrifugo']).returncode == 0,
            'missing': missing(config)}


def replace_config(config, metadata):
    fd, path = tempfile.mkstemp(prefix='.fluxo-hub-', dir=os.path.dirname(CONFIG))
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(config, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(path, metadata.st_uid, metadata.st_gid)
        os.chmod(path, metadata.st_mode & 0o777)
        if run([BINARY, 'checkconfig', '-c', path]).returncode != 0:
            raise ValueError('Hub configuration validation failed')
        os.replace(path, CONFIG)
    finally:
        if os.path.exists(path):
            os.unlink(path)


def repair(config):
    needs = missing(config)
    if not needs:
        return status(config) | {'changed': False}
    # Do not silently relax an existing, intentionally restrictive namespace.
    existing = {item.get('name') for item in config.get('channel', {}).get('namespaces', [])}
    if any(name in existing for name in needs):
        raise ValueError('Existing namespace permissions need administrator review')
    metadata = os.stat(CONFIG, follow_symlinks=False)
    if not __import__('stat').S_ISREG(metadata.st_mode):
        raise ValueError('Config must be a regular file')
    backup = CONFIG + '.bak-fluxo-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    shutil.copy2(CONFIG, backup)
    os.chmod(backup, 0o600)
    original = json.loads(json.dumps(config))
    for name in needs:
        config.setdefault('channel', {}).setdefault('namespaces', []).append({'name': name, **REQUIRED[name]})
    replace_config(config, metadata)
    try:
        if run(['/usr/bin/systemctl', 'restart', 'centrifugo']).returncode or not status(config)['running']:
            raise ValueError('Hub restart failed')
    except Exception:
        replace_config(original, metadata)
        run(['/usr/bin/systemctl', 'restart', 'centrifugo'])
        raise ValueError('Hub restart failed; original configuration restored')
    return status(config) | {'changed': True}


def main():
    if os.geteuid() != 0 or len(sys.argv) != 2 or sys.argv[1] not in ('status', 'repair'):
        raise ValueError('Only status or repair is supported; root required')
    with open('/etc/centrifugo/.fluxo-hub.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with open(CONFIG) as stream:
            config = json.load(stream)
        return repair(config) if sys.argv[1] == 'repair' else status(config)


if __name__ == '__main__':
    try:
        print(json.dumps(main()))
    except Exception:
        # Never disclose config contents, credentials or command output to PHP.
        print(json.dumps({'error': 'Hub maintenance failed; administrator review required'}))
        sys.exit(1)
