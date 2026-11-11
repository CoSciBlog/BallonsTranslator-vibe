from __future__ import annotations

import copy
import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from ballontranslator.utils import shared
from ballontranslator.utils.config import (
    ProgramConfig,
    json_dump_program_config,
)
from ballontranslator.utils.llm_profiles import profile_to_dict


SETTINGS_EXPORT_FORMAT = 'ballonstranslator-settings-v1'


def _is_credential_key(key: object) -> bool:
    normalized = str(key).strip().lower()
    return normalized in {
        'api_key',
        'access_token',
        'refresh_token',
        'id_token',
        'auth_token',
        'password',
        'secret',
        'client_secret',
        'credentials',
    } or normalized.endswith(('_api_key', '_password', '_secret'))


def _remove_credentials(value: Any) -> None:
    if isinstance(value, dict):
        for key in list(value):
            if _is_credential_key(key):
                value.pop(key, None)
            else:
                _remove_credentials(value[key])
    elif isinstance(value, list):
        for item in value:
            _remove_credentials(item)


def _restore_missing_credentials(target: Any, source: Any) -> None:
    if isinstance(target, dict) and isinstance(source, Mapping):
        for key, source_value in source.items():
            if _is_credential_key(key):
                if key not in target:
                    target[key] = copy.deepcopy(source_value)
            elif key in target:
                _restore_missing_credentials(target[key], source_value)
    elif isinstance(target, list) and isinstance(source, list):
        source_by_id = {
            item.get('id'): item
            for item in source
            if isinstance(item, Mapping) and item.get('id')
        }
        for index, target_item in enumerate(target):
            source_item = None
            if isinstance(target_item, Mapping):
                source_item = source_by_id.get(target_item.get('id'))
            if source_item is None and index < len(source):
                source_item = source[index]
            if source_item is not None:
                _restore_missing_credentials(target_item, source_item)


def settings_export_payload(
    config: ProgramConfig,
    *,
    include_api_keys: bool = False,
) -> dict[str, Any]:
    """Return all program settings in a versioned portable envelope.

    API keys use the application's portable obfuscation only when explicitly
    requested. Codex sign-in credentials are stored elsewhere and are never
    part of this payload.

    >>> payload = settings_export_payload(ProgramConfig())
    >>> payload['format']
    'ballonstranslator-settings-v1'
    """

    settings = json.loads(json_dump_program_config(config))
    if not include_api_keys:
        _remove_credentials(settings)
    return {
        'format': SETTINGS_EXPORT_FORMAT,
        'settings': settings,
    }


def config_from_settings_payload(
    payload: Mapping[str, Any],
    *,
    current_config: ProgramConfig | None = None,
) -> ProgramConfig:
    """Validate an exported settings envelope without mutating live config.

    Missing API keys preserve same-ID keys from ``current_config``. This lets a
    safe export update settings without silently clearing local credentials.
    """

    if not isinstance(payload, Mapping):
        raise ValueError('Settings export must contain a JSON object.')
    if payload.get('format') != SETTINGS_EXPORT_FORMAT:
        raise ValueError('Unsupported settings export format.')
    settings = payload.get('settings')
    if not isinstance(settings, Mapping):
        raise ValueError('Settings export does not contain valid settings.')
    normalized = copy.deepcopy(dict(settings))
    module = normalized.get('module')
    if not isinstance(module, dict):
        raise ValueError('Settings export does not contain module settings.')
    profiles = module.get('llm_profiles')
    if not isinstance(profiles, list):
        raise ValueError('Settings export does not contain LLM profiles.')

    if current_config is not None:
        missing_profile_keys = {
            profile.get('id')
            for profile in profiles
            if isinstance(profile, dict) and 'api_key' not in profile
        }
        current_settings = json.loads(json_dump_program_config(current_config))
        _restore_missing_credentials(normalized, current_settings)
        local_keys = {
            profile.id: profile_to_dict(profile).get('api_key', '')
            for profile in current_config.module.llm_profiles
        }
        for profile in profiles:
            if not isinstance(profile, dict):
                continue
            profile_id = profile.get('id')
            if profile_id in missing_profile_keys and profile_id in local_keys:
                profile['api_key'] = copy.deepcopy(local_keys[profile_id])

    with tempfile.TemporaryDirectory() as directory:
        path = os.path.join(directory, 'settings.json')
        with open(path, 'w', encoding='utf8') as stream:
            json.dump(normalized, stream, ensure_ascii=False)
        return ProgramConfig.load(path)


def read_json_file(path: str) -> Any:
    with open(path, 'r', encoding='utf8') as stream:
        return json.load(stream)


def write_json_file(path: str, payload: Mapping[str, Any]) -> None:
    """Publish one JSON export atomically beside its requested destination."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(
        prefix=f'.{target.name}.',
        suffix='.tmp',
        dir=target.parent,
    )
    try:
        with os.fdopen(handle, 'w', encoding='utf8') as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def backup_current_config(reason: str = 'settings-import') -> str:
    """Copy the active config before a destructive whole-settings import."""

    if not os.path.isfile(shared.CONFIG_PATH):
        return ''
    directory = os.path.dirname(shared.CONFIG_PATH) or '.'
    timestamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    destination = os.path.join(
        directory,
        f'config.before-{reason}-{timestamp}.json',
    )
    shutil.copy2(shared.CONFIG_PATH, destination)
    return destination
