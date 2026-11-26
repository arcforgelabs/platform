"""Print the slowest tasks of a playbook run: task names and seconds only.

ansible-core has no task timer of its own (profile_tasks is in the
ansible.posix collection, which the gateway does not install). This one is
on for every run from ansible/ (ansible.cfg, callbacks_enabled). At the end
of a run it prints up to TOP lines, slowest first:

    task-time:  83.4s  openclaw-gateway : Install Homebrew, first time only

The order runner copies these lines to the order's Deploy record at stage 8
(platform-order-runner, task_times), so each build shows where its time
went. A line holds the task's name as written in the role, never a value:
the name is read raw, before templating.
"""
import time

from ansible.plugins.callback import CallbackBase

TOP = 12


class CallbackModule(CallbackBase):
    CALLBACK_VERSION = 2.0
    CALLBACK_TYPE = "aggregate"
    CALLBACK_NAME = "task_time"
    CALLBACK_NEEDS_ENABLED = True

    def __init__(self):
        super().__init__()
        self._times = {}
        self._current = None

    def _close(self):
        if self._current is not None:
            name, started = self._current
            self._times[name] = self._times.get(name, 0.0) + time.monotonic() - started
            self._current = None

    def _start(self, task):
        self._close()
        # The name as written in the role (task._ds), before templating: a
        # templated name could hold a value. A name that we cannot read raw
        # is shown by its action only.
        raw = getattr(task, "_ds", None)
        name = raw.get("name") if isinstance(raw, dict) else None
        if not isinstance(name, str):
            name = f"({getattr(task, 'action', 'task')})"
        role = getattr(getattr(task, "_role", None), "_role_name", None)
        if role:
            name = f"{role} : {name}"
        # One line each: a name never carries a newline into the record.
        self._current = (" ".join(name.split())[:160] or "(no name)", time.monotonic())

    def v2_playbook_on_task_start(self, task, is_conditional):
        self._start(task)

    def v2_playbook_on_handler_task_start(self, task):
        self._start(task)

    def v2_playbook_on_stats(self, stats):
        self._close()
        slowest = sorted(self._times.items(), key=lambda item: item[1], reverse=True)[:TOP]
        for name, seconds in slowest:
            self._display.display(f"task-time: {seconds:6.1f}s  {name}")
