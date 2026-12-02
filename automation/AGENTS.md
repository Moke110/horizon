# Scheduled tasks

agent_scheduling.py owns persisted plans, command receipts and trigger claims. schedule_runtime.py admits due work through the desktop worker used by interactive main-agent sessions. Verify scheduling, restart and duplicate handling through tests/agent/test_agent_scheduling.py.
