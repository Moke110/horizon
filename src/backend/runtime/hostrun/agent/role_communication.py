"""Validate role assignments and returns against the embedded communication contract."""
import json
from functools import lru_cache

from hostrun.layout import repo_root


@lru_cache
def contract():
    agent = repo_root() / 'src/agent'
    path = agent / 'skills/horizon-run/communication.json'
    declaration = json.loads(path.read_text(encoding='utf-8'))
    characters = agent / 'characters'
    declaration['roles'] = {
        'char-' + name: json.loads((characters / name / 'role.json').read_text(encoding='utf-8'))
        for name in declaration.pop('characters')
    }
    return declaration


def assignment(text):
    if not text.lstrip().startswith('{'):
        return {'prompt': text, 'instances': [], 'requiredTypes': []}
    envelope = json.loads(text)
    if not isinstance(envelope, dict) or not isinstance(envelope.get('prompt'), str):
        raise ValueError('Invalid assignment prompt')
    required = envelope.get('requiredTypes', [])
    if not isinstance(required, list) or any(t not in contract()['roles']['char-main']['accept'] for t in required):
        raise ValueError('Unsupported required delivery type')
    return envelope


def matches(value, schema):
    if isinstance(schema, str):
        return schema == 'string' and isinstance(value, str)
    if isinstance(schema, list):
        return isinstance(value, list) and all(matches(item, schema[0]) for item in value)
    return isinstance(value, dict) and value.keys() == schema.keys() and all(
        matches(value[key], child) for key, child in schema.items())


def validate_delivery(role, instances, required=()):
    if not isinstance(instances, list) or len(json.dumps(instances)) > 100000:
        raise ValueError('Invalid or oversized delivery')
    accepted = contract()['roles'][role]['accept']
    present = set()
    for item in instances:
        if not isinstance(item, dict) or item.keys() != {'type', 'value'}:
            raise ValueError('Invalid instance')
        name = item['type']
        if name not in accepted or not matches(item['value'], contract()['types'][name]):
            raise ValueError('Invalid instance for recipient')
        present.add(name)
    if not present.issuperset(required):
        raise ValueError('Required structured delivery missing')


def assignment_profile(role, envelope):
    profiles = contract()["roles"][role].get("assignments", {})
    selected = [profiles[item["type"]] for item in envelope.get("instances", []) if item["type"] in profiles]
    if len(selected) > 1:
        raise ValueError("Assignment requires exactly one context")
    return selected[0] if selected else {}


def validate_assignment(role, envelope):
    validate_delivery(role, envelope.get("instances", []))
    profile = assignment_profile(role, envelope)
    required = set(envelope.get("requiredTypes", []))
    permitted = set(profile.get("reservedTypes", profile.get("requiredTypes", [])))
    for recipient, declaration in contract()["roles"].items():
        for input_type, context in declaration.get("assignments", {}).items():
            missing = (required - permitted).intersection(context.get("reservedTypes", context["requiredTypes"]))
            if missing:
                raise ValueError(f"To request {sorted(missing)[0]}, assign {recipient} with a {input_type} instance.")
    alternatives = profile.get("alternativeTypes")
    if alternatives and (len(required) > 1 or not required.issubset(alternatives)):
        raise ValueError("Choose one of " + " or ".join(alternatives)
                         + ", or omit requiredTypes to let the child decide.")
    if profile and not alternatives and not required.issubset(profile["requiredTypes"]):
        raise ValueError("This assignment returns only " + ", ".join(profile["requiredTypes"])
                         + ". Remove the extra required types.")


def validate_child_delivery(role, envelope, instances):
    profile = assignment_profile(role, envelope)
    required = set(profile.get("requiredTypes", []))
    interrupted = (isinstance(instances,list) and len(instances) == 1 and isinstance(instances[0],dict)
                   and "interruptType" in profile and instances[0].get("type") == profile["interruptType"])
    validate_delivery("char-main", instances, () if interrupted else required | set(envelope.get("requiredTypes", [])))
    reserved = {name for declaration in contract()["roles"].values()
                for context in declaration.get("assignments", {}).values() for name in context.get("reservedTypes", context["requiredTypes"])}
    permitted = set(profile.get("reservedTypes", required))
    if any(item["type"] in reserved - permitted for item in instances):
        raise ValueError("Delivery requires an explicitly assigned context")


def bind_context(home, token, role, envelope, *, child=None, library_locations=None, task=None):
    from importlib import import_module
    profile = assignment_profile(role, envelope)
    if not profile:
        return None
    module, name = profile["handler"].rsplit(".", 1)
    metadata = {"child":child} if profile.get("bindChildIdentity") else {}
    if library_locations is not None:
        metadata["locations"] = library_locations
    handler = getattr(import_module(module), name)
    from hostrun.article_work import ArticleMaterials
    if task and issubclass(handler, ArticleMaterials):
        metadata["task"] = task
    return handler(home, token, envelope["instances"], **metadata)


def record_child_delivery(db, role, envelope, instances, child_id):
    from importlib import import_module
    target = assignment_profile(role, envelope).get("recordDelivery")
    if target:
        module, name = target.rsplit(".", 1)
        getattr(import_module(module), name)(db, envelope, instances, child_id)
