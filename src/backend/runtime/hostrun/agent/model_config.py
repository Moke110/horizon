"""Private pipe endpoint for the bundled Node agent's configuration reader."""
import json
import sys
from pathlib import Path

from hostrun.embedded_agent import load_model_config


def main():
    try:
        home = Path(sys.argv[1])
        data = load_model_config(home)
        if data is not None and not isinstance(data, dict):
            raise ValueError('Model configuration must be an object')
        model = {key: value for key, value in (data or {}).items()
                 if key in {'provider', 'model', 'apiKey', 'baseUrl', 'models', 'imageInputs'}}
    except (OSError, ValueError, RuntimeError):
        print('Model configuration unavailable', file=sys.stderr)
        return 2
    # The parent consumes this pipe in memory; credentials never enter argv/env.
    sys.stdout.write(json.dumps({'config': model}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
