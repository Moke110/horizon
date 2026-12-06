"""Horizon-owned Pi runtime and model configuration (no external agent)."""
from __future__ import annotations

import base64
import json
import os
import shutil
from pathlib import Path

from common import ensure_dir, file_lock, read_json
from hostrun.base import HostRunError, load_config


class ModelConfigurationMissing(HostRunError):
    """No usable model credentials were configured; no provider request ran."""


def config_path(home: Path) -> Path:
    return Path(home) / "agent" / "model.json"


def load_model_config(home):
    data = _model_snapshot(home)[0]
    return {key: value for key, value in data.items() if key not in ('sourceKeys','voyagerKeys','services')}


def _services(data):
    services = dict(data.get('services', {}))
    if data.get('provider') and data.get('apiKey'):
        services[data['provider']] = {key: data[key] for key in
            ('provider', 'model', 'apiKey', 'baseUrl', 'models', 'imageInputs') if key in data}
    return services


def model_services(home):
    return [{'provider': name, 'url': entry.get('baseUrl', '')}
            for name, entry in sorted(_services(_model_snapshot(home)[0]).items())]


def service_key(home, provider, url, key):
    if key:
        return key
    saved = _services(_model_snapshot(home)[0]).get(provider, {})
    if not saved.get('apiKey') or saved.get('baseUrl', '').rstrip('/') != url.strip().rstrip('/'):
        raise HostRunError('请输入当前服务地址的 API Key')
    return saved['apiKey']


def _registered_keys(data):
    # Older installs kept the shared Retriever credentials under the previous field name.
    keys = data.get("sourceKeys", data.get("voyagerKeys", {}))
    return {name: value for name, value in keys.items()
            if name in {"openalex","ncbi","semanticscholar","serpapi","tavily","brave","exa","searxng"}}


def load_source_configuration(home):
    keys = _registered_keys(_model_snapshot(home)[0])
    tavily = keys.get('tavily')
    if isinstance(tavily, dict):
        keys['tavily'] = tavily['key']
        return keys, tavily['monthlyLimit']
    return keys, None


def save_source_key(home, source, key):
    snapshot = _model_snapshot(home)
    data = dict(snapshot[0])
    source_keys = _registered_keys(data)
    if key is None:
        source_keys.pop(source, None)
    else:
        previous = source_keys.get(source)
        if not isinstance(previous, dict) or key != previous.get('key'):
            source_keys[source] = key
    data.pop('voyagerKeys', None)
    if source_keys:
        data['sourceKeys'] = source_keys
    else:
        data.pop('sourceKeys', None)
    if data != snapshot[0]:
        _save_model_config(home, data, expected=snapshot)


def save_tavily_budget(home, monthly_limit):
    snapshot = _model_snapshot(home)
    data = dict(snapshot[0])
    keys = _registered_keys(data)
    current = keys.get('tavily')
    key = current['key'] if isinstance(current, dict) else current
    if not key:
        return False
    keys['tavily'] = key if monthly_limit is None else {'key': key, 'monthlyLimit': monthly_limit}
    if keys != data.get('sourceKeys'):
        data.pop('voyagerKeys', None)
        data['sourceKeys'] = keys
        _save_model_config(home, data, expected=snapshot)
    return True


def _read_legacy_credentials(path, *, repair=False, migrate_home=None):
    try:
        data = read_json(path) or {}
        if not isinstance(data, dict):
            raise ValueError("model configuration must be an object")
        if 'dpapi' in data:
            from hostrun.windows_protection import protect
            payload = protect(base64.b64decode(data['dpapi']), b'Horizon model services v1', decrypt=True)
            data.pop('dpapi')
            data.update(json.loads(payload))
        elif migrate_home is not None and os.name == 'nt' and data.get('apiKey'):
            try:
                _save_model_config(migrate_home, data, expected=(data, None))
            except OSError:
                # Keep the existing file readable until user-level protection is available.
                return data
            except HostRunError:
                return _read_legacy_credentials(path, repair=repair)
        return data
    except ValueError:
        if repair:
            return {}
        raise


def _model_snapshot(home, *, repair_legacy=False):
    from hostrun.workspace_home import source_home
    home = source_home(home)
    data = _read_legacy_credentials(config_path(home), repair=repair_legacy, migrate_home=home)
    if not isinstance(data, dict):
        raise ValueError("model configuration must be an object")
    return data, None


def configure(home: Path, *, provider: str, model: str, api_key: str, base_url: str = "") -> dict:
    provider, model, api_key = provider.strip(), model.strip(), api_key.strip()
    if not provider or not model or not api_key:
        raise HostRunError("模型服务、模型名称和 API Key 均不能为空")
    if base_url and not base_url.startswith(("https://", "http://localhost:", "http://127.0.0.1:")):
        raise HostRunError("模型地址必须使用 HTTPS（本机服务可以使用 HTTP）")
    snapshot = _model_snapshot(home, repair_legacy=True)
    data = dict(snapshot[0], services=_services(snapshot[0]))
    data['services'].pop(provider, None)
    data.pop('models', None)
    data.pop('imageInputs', None)
    data.update(provider=provider, model=model, apiKey=api_key, baseUrl=base_url.strip())
    _save_model_config(home, data, expected=snapshot, repair_legacy=True)
    return {"provider": provider, "model": model, "configured": True}


def runtime(home: Path, *, code: Path | None = None) -> dict:
    cfg = load_config(home)
    code = Path(code or cfg["paths"]["repo"]).resolve()
    bundled = code / "runtime" / "node.exe"
    node = str(bundled) if bundled.is_file() else shutil.which("node") or ""
    entry = code / "src/agent/pi" / "dist" / "main.js"
    problems = []
    try:
        model = load_model_config(home)
    except (ValueError, OSError):
        model = {}
        problems.append("模型配置无法读取，请在 Horizon 内重新配置")
    if not node:
        problems.append("内置 Node.js 运行时缺失；开发环境需要 Node.js >=22.19")
    if not entry.is_file():
        problems.append("内置 Agent 未构建；开发环境请在 src/agent/pi 目录运行 npm ci 和 npm run build")
    return {"ok": not problems, "node": node, "entry": str(entry),
            "problems": problems, "configured": bool(model.get("apiKey") and model.get("model")),
            "provider": model.get("provider", ""), "model": model.get("model", ""), "models": model.get("models", [model["model"]] if model.get("model") else [])}


def argv(home: Path, task: str, *, kind: str, code: Path | None = None, session_id: str | None = None) -> list[str]:
    facts = runtime(home, code=code)
    if not facts["ok"]:
        raise HostRunError("；".join(facts["problems"]))
    if not facts["configured"]:
        raise ModelConfigurationMissing("请在 Horizon 初始化流程中配置模型 API Key")
    args = [facts["node"], facts["entry"], "--home", str(Path(home).resolve()),
            "--kind", kind, "--task", task]
    if session_id is not None:
        import uuid
        if str(uuid.UUID(session_id)) != session_id:
            raise HostRunError("Invalid session identity")
        args.extend(["--session-id", session_id])
    return args

def discover_and_configure(home, *, provider, api_key, base_url='', expected=None):
    from hostrun.model_catalog import discover
    snapshot = expected if expected is not None else _model_snapshot(home)
    previous = snapshot[0]
    base, models, image_inputs = discover(provider, api_key, base_url)
    saved_model = _services(previous).get(provider, {}).get('model')
    selected = saved_model if saved_model in models else models[0]
    data = dict(previous, services=_services(previous), provider=provider, model=selected, apiKey=api_key.strip(), baseUrl=base, models=models, imageInputs=image_inputs)
    data['services'].pop(provider, None)
    _save_model_config(home, data, expected=snapshot)
    return models

def _save_model_config(home, data, *, expected=None, repair_legacy=False):
    from hostrun.workspace_home import source_home
    home = source_home(home)
    import tempfile
    path = config_path(home)
    ensure_dir(path.parent)
    with file_lock(path.with_suffix('.lock')):
        if expected is not None and _read_legacy_credentials(path, repair=repair_legacy) != expected[0]:
            raise HostRunError('凭据配置已更改，请重试')
        fd, name = tempfile.mkstemp(dir=path.parent, prefix='model-', suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                if os.name == 'nt' and (data.get('apiKey') or data.get('services')):
                    from hostrun.windows_protection import protect
                    data = data.copy()
                    secrets = {key: data.pop(key) for key in ('apiKey', 'services') if key in data}
                    protected = protect(json.dumps(secrets).encode(), b'Horizon model services v1')
                    data['dpapi'] = base64.b64encode(protected).decode('ascii')
                json.dump(data, stream, ensure_ascii=False)
            os.replace(name, path)
        finally:
            Path(name).unlink(missing_ok=True)

def refresh_models(home):
    snapshot = _model_snapshot(home)
    data = snapshot[0]
    return discover_and_configure(home, provider=data.get('provider', ''), api_key=data.get('apiKey', ''), base_url=data.get('baseUrl', ''), expected=snapshot)

def select_service(home, provider):
    snapshot = _model_snapshot(home)
    data = dict(snapshot[0])
    services = _services(data)
    if provider not in services:
        raise HostRunError('请选择已配置的服务商')
    entry = services.pop(provider)
    for field in ('models', 'imageInputs', 'baseUrl'):
        data.pop(field, None)
    data.update(entry, services=services)
    _save_model_config(home, data, expected=snapshot)


def select_model(home, model):
    snapshot = _model_snapshot(home)
    data = dict(snapshot[0])
    if model not in data.get('models', []):
        raise HostRunError('请先刷新模型列表并选择其中的模型')
    data['model'] = model
    _save_model_config(home, data, expected=snapshot)
