"""Single Electron desktop entry point; Python owns the process job."""
import argparse
import ctypes
import os
import sys
from pathlib import Path
from hostrun.managed_desktop import desktop_lock, signal_activation
from hostrun import console, desktop_processes, layout
from common import checkout_root
from hostrun.desktop_bridge import serve
from hostrun.agent_service import desktop_home
from hostrun.diagnostics import record_event
from hostrun.legacy_feedback import retire_legacy_feedback

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--code', required=True)
    parser.add_argument('--sample', action='store_true', help='Open the isolated development sample')
    parser.add_argument('--archive', help=argparse.SUPPRESS)
    args = parser.parse_args()
    from hostrun.workspace_home import source_home
    if args.sample:
        home = Path(args.code).resolve() / "tmp" / "development-sample" / "runtime"
    else:
        home = desktop_home()
    _run(args, source_home(home))


def _run(args, home):
    os.environ['HORIZON_HOME'] = str(home)
    resolved = {'code': str(Path(args.code).resolve()), 'runtime': str(home)}
    desktop_processes.install()
    with desktop_lock(home) as acquired:
        if not acquired:
            signal_activation(home)
            return
        record_event(home,'desktop_started',pid=os.getpid())
        try:
            if getattr(args, "sample", False):
                retire_legacy_feedback(home)
                from hostrun.development_sample import prepare_sample
                prepare_sample(home.parent)
                from hostrun.desktop_services.workspace_upgrade import prepare_workspaces
                prepare_workspaces(home.parent, home)
                resolved["sample_project"] = str(home.parent)
            else:
                resolved["production_upgrade"] = True
            serve(resolved)
        except Exception as exc:
            record_event(home,'error',code=type(exc).__name__,pid=os.getpid())
            raise
        finally:
            record_event(home,'desktop_exit',pid=os.getpid())

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        record_event(desktop_home(),'error',code=type(exc).__name__,pid=os.getpid())
        import traceback
        path = checkout_root() / '.horizon/desktop-error.log'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(traceback.format_exc(), encoding='utf-8')
        if os.name == 'nt':
            ctypes.windll.user32.MessageBoxW(None, '错误详情：\n' + str(path), 'Horizon 启动失败', 0x10)
        raise
