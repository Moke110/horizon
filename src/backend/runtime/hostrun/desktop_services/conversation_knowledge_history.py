"""Read-only conversation Knowledge timeline assembled from committed answers."""
from collections import defaultdict


def _version(change):
    # Deletion removes the snapshot, but still advances the permanent identity.
    if change['after'] is not None:
        return change['after']['version']
    return change['before']['version'] + 1


def _rounds(task):
    return [*task.get('question_round_history', ()), *task.get('automatic_knowledge_rounds', {}).values()]


def conversation_history(tasks, selected_task_id):
    selected = next((task for task in tasks if task['task_id'] == selected_task_id), None)
    if not selected:
        return []
    groups = defaultdict(list)
    selected_keys = dict.fromkeys(
        (change['owner'], change['kind'], change['id'])
        for round_record in _rounds(selected)
        for change in round_record.get('applied_knowledge_changes', ())
    )
    if not selected_keys:
        return []

    for task in tasks:
        same_session = task['task_id'] == selected_task_id
        for round_record in _rounds(task):
            for change in round_record.get('applied_knowledge_changes', ()):
                key = change['owner'], change['kind'], change['id']
                if key not in selected_keys:
                    continue
                step = {'source': 'session' if same_session else 'other_session',
                        'before': change['before'], 'after': change['after'],
                        'round_id': round_record['id']}
                if change.get('evidence'):
                    step['evidence'] = change['evidence']
                if not same_session:
                    step['source_title'] = task.get('title') or task['task_id']
                groups[key].append((_version(change), step))

    result = []
    for owner, kind, identity in selected_keys:
        ordered = [step for _, step in sorted(groups[(owner, kind, identity)], key=lambda record: record[0])]
        owned = [index for index, step in enumerate(ordered) if step['source'] == 'session']
        selected_steps = ordered[owned[0]:owned[-1] + 1]
        steps = []
        previous = selected_steps[0]['before']
        for step in selected_steps:
            if step['before'] != previous:
                steps.append({'source': 'manual', 'before': previous, 'after': step['before']})
            steps.append(step)
            previous = step['after']
        before, after = selected_steps[0]['before'], selected_steps[-1]['after']
        card = after or before or next(step['after'] for step in selected_steps if step['after'] is not None)
        result.append({
            'owner': owner, 'kind': kind, 'id': identity,
            'title': card.get('title') or card.get('question') or identity,
            'before': before, 'after': after, 'steps': steps,
            'round_ids': [ordered[index]['round_id'] for index in owned],
        })
    return result
