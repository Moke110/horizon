"""Desktop scheduler runtime. Persistent claims own task identity; workers own processes."""
import queue
import threading
import time
from automation import agent_scheduling as schedules
from hostrun.desktop_worker import DesktopWorker
from hostrun.agent_service import CommandError

class ScheduleRuntime:
    def __init__(self, service, token, resolved, version_provider, *, library_locations=None, conversations=None):
        self.service,self.token,self.resolved,self.version_provider=service,token,resolved,version_provider
        self.library_locations = library_locations
        self.conversations = conversations or service
        self.workers={}
        self.stopped=False

    def task_ids(self):
        scheduled = {p['active_run'].get('task_id') for p in schedules.list_schedules(self.service,token=self.token) if p['active_run']}
        scheduled.update(turn['task_id'] for turn in self.conversations.list_turns(token=self.token)
                         if turn.get('trigger', {}).get('kind') == 'schedule')
        return scheduled

    def step(self, *, now=None):
        changed=False
        for identity,(worker,thread) in list(self.workers.items()):
            while not worker.events.empty():
                worker.events.get_nowait();changed=True
            if thread.is_alive():continue
            del self.workers[identity];changed=True
        plans=schedules.list_schedules(self.service,token=self.token)
        turns={t['turn_id']:t for t in self.conversations.list_turns(token=self.token)}
        for plan in plans:
            run=plan['active_run']
            if not run or run.get('status')=='coverage_pending':continue
            turn=turns.get(run.get('turn_id'))
            if turn and turn['status']=='completed':
                coverage=schedules.execution_coverage(run,turn['result'])
                if coverage is None or coverage==run['from_at']:
                    schedules.hold_coverage(self.service,run['run_id'],token=self.token)
                    changed |= run.get('status')!='coverage_pending'
                else:
                    schedules.finish_run(self.service,run['run_id'],covered_until=coverage,token=self.token,defer_remainder=coverage<run['until_at'])
                    changed=True
            elif turn and turn['status']=='cancelled':
                schedules.hold_coverage(self.service,run['run_id'],token=self.token)
                changed |= run.get('status')!='coverage_pending'
        if self.stopped:return changed
        schedules.tick(self.service,now=int(time.time()) if now is None else now,token=self.token)
        for plan in schedules.list_schedules(self.service,token=self.token):
            run=plan['active_run']
            if not run or run.get('status')=='coverage_pending' or run['run_id'] in self.workers:continue
            turn=turns.get(run.get('turn_id'))
            if turn is None and plan['status']!='active':continue
            if turn is None:
                try:
                    turn = schedules.bind_run(self.service, run, token=self.token, conversations=self.conversations)
                except CommandError as error:
                    if error.code not in ('invalid_workspace', 'invalid_cache_path'):
                        raise
                    # A disconnected drive can return without redirecting its claimed run.
                    continue
            if turn['status']!='running':continue
            identity = turn['turn_id'] if turn.get('trigger', {}).get('kind') == 'schedule' else run['run_id']
            self._start_worker(identity, turn)
            changed = True
        for turn in turns.values():
            if (turn.get('trigger', {}).get('kind') == 'schedule' and turn['status'] == 'running'
                    and turn['turn_id'] not in self.workers):
                self._start_worker(turn['turn_id'], turn)
                changed = True
        return changed

    def _start_worker(self, identity, turn):
        worker=DesktopWorker();worker.library_locations=self.library_locations;worker.home=self.service.home;worker.resolved=self.resolved
        worker.events=queue.Queue();worker.answers=queue.Queue();worker.closed=False;worker.cancelled=threading.Event();worker.process=None
        worker.service=self.conversations;worker.service_token=self.token;worker.version_provider=self.version_provider
        worker.task_id=turn['task_id'];worker.input_version=turn['input_version'];worker.turn=turn
        thread=threading.Thread(target=worker.run_agent,args=(turn['text'],turn['session_id']),daemon=True)
        self.workers[identity]=(worker,thread);thread.start()

    def stop(self):
        self.stopped=True
        for worker,thread in list(self.workers.values()):worker.stop()
