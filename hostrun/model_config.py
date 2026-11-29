"""Private pipe endpoint for the bundled Node agent's configuration reader."""
import json
import sys
from pathlib import Path

from hostrun.embedded_agent import load_model_config
from hostrun.cleanup import InstanceBusy, InstanceInvalid, control_directory


def main():
    try:
        home = Path(sys.argv[1])
        if sys.platform == "win32" and home.parent.parent == control_directory():
            raise InstanceInvalid("Select a regular source workspace")
        data = load_model_config(home)
        if data is not None and not isinstance(data, dict):
            raise ValueError('Model configuration must be an object')
        model = {key: value for key, value in (data or {}).items()
                 if key in {'provider', 'model', 'apiKey', 'baseUrl', 'models'}}
    except (OSError, ValueError, RuntimeError) as error:
        message = ('Model configuration identity validation failed' if isinstance(error, InstanceInvalid)
                   else 'Model configuration instance busy' if isinstance(error, InstanceBusy)
                   else 'Model configuration unavailable')
        print(message, file=sys.stderr)
        return 2
    # The parent consumes this pipe in memory; credentials never enter argv/env.
    sys.stdout.write(json.dumps({'config': model}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
