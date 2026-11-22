"""Reduce bounded, normalized guest event windows. Pure Python; no collector or I/O."""
import json
import re


PHASES = ('baseline', 'candidate', 'apply', 'final')
CUTS = ('initial',) + tuple(f'{phase}:{edge}' for phase in PHASES
                            for edge in ('before', 'enter', 'exit', 'after')) + ('seal',)
WORKLOADS = frozenset('platform-' + name + '.service' for name in (
    'batch', 'batch-status', 'box-users-sync', 'secret-register', 'backup-runner',
    'billing-watch', 'clawrouter-meter', *(f'order-runner@{i}' for i in range(1, 9))))
REGISTER = 'platform-secret-register.timer'
SYNC = 'platform-box-users-sync.timer'
MAX_BYTES = 512 * 1024
MAX_ROWS = 2048
MAX_LINE = 512
MAX_GAP_US = 5_000_000  # draft framing budget, NOT a role launch timeout


def _need(condition, reason):
    if not condition:
        raise ValueError(reason)


def _id(value):
    return type(value) is str and len(value) == 32 and re.fullmatch('[0-9a-f]{32}', value)


def _uint(value):
    return type(value) is int and 0 <= value < 2**63


def _row(line):
    _need(0 < len(line) <= MAX_LINE and line.isascii(), 'invalid frame')
    try:
        value = json.loads(line.decode('ascii'))
    except (ValueError, RecursionError):
        raise ValueError('invalid frame') from None
    _need(type(value) is list and len(value) == 6, 'invalid frame')
    return value


class SystemdEvents:
    """One serial, in-memory session. Any rejected cut invalidates the session."""

    def __init__(self, run, boot, arm_us):
        _need(_id(run) and _id(boot) and _uint(arm_us), 'invalid admission anchor')
        self._run, self._boot = run, boot
        self._seq = self._cut = 0
        self._last = self._received = arm_us
        self._nonces = set()
        self._valid = True
        self._register = self._sync = self._reload = 0
        self._starts = dict.fromkeys(sorted(WORKLOADS), 0)

    def checkpoint(self, cut, nonce, requested_us, received_us, batch):
        """Consume exactly through this independently requested cut. Return counters only."""
        _need(self._valid, 'invalidated observation')
        # A failed read cannot be replaced with a cleaner batch, even on interruption.
        self._valid = False
        _need(self._cut < len(CUTS) and cut == CUTS[self._cut], 'unexpected checkpoint')
        _need(_id(nonce) and nonce not in self._nonces, 'invalid barrier nonce')
        _need(_uint(requested_us) and _uint(received_us) and
              self._received <= requested_us <= received_us <= requested_us + MAX_GAP_US,
              'invalid barrier timing')
        _need(type(batch) is bytes and 0 < len(batch) <= MAX_BYTES and batch.endswith(b'\n'),
              'incomplete or oversized batch')
        count = batch.count(b'\n')
        _need(0 < count <= MAX_ROWS, 'too many frames')
        pending = None
        old_register = self._register
        for i, line in enumerate(batch[:-1].split(b'\n')):
            run, boot, seq, at, kind, data = _row(line)
            _need((run, boot) == (self._run, self._boot), 'source identity changed')
            _need(_uint(seq) and seq == self._seq, 'sequence discontinuity')
            _need(_uint(at) and self._last <= at <= min(received_us, self._last + MAX_GAP_US),
                  'clock discontinuity')
            self._last, self._seq = at, seq + 1
            if seq == 0:
                _need(kind == 'armed' and data is None, 'missing subscription start')
            if i == count - 1:
                _need(kind == 'barrier' and data == [cut, nonce] and requested_us <= at,
                      'missing or stale terminal barrier')
            elif (kind == 'armed' and seq == 0) or kind == 'heartbeat':
                _need(data is None, 'invalid liveness record')
            elif kind in ('restart-begin', 'restart-done'):
                _need(type(data) is list and len(data) == 2 and data[0] in (REGISTER, SYNC)
                      and _uint(data[1]) and 0 < data[1] < 2**32, 'unknown timer job')
                _need(self._received <= at <= requested_us, 'timer job in barrier handshake')
                if kind == 'restart-begin':
                    _need(pending is None, 'overlapping timer jobs')
                    pending = data
                else:
                    _need(pending == data, 'unmatched timer completion')
                    pending = None
                    if data[0] == REGISTER:
                        self._register += 1
                    else:
                        self._sync += 1
            elif kind == 'service-exec':
                _need(type(data) is str and data in WORKLOADS, 'unknown workload')
                self._starts[data] += 1
            elif kind == 'manager-reload' and data is None:
                self._reload += 1
            else:
                raise ValueError('unknown, misplaced or unhealthy source record')
        _need(pending is None, 'incomplete timer job at barrier')
        _need(not (self._sync or self._reload or any(self._starts.values())), 'forbidden systemd effect')
        _need(self._register - old_register == int(cut == 'apply:exit'), 'unexpected timer restart delta')
        self._nonces.add(nonce)
        self._cut += 1
        self._received = received_us
        self._valid = True
        return {'register_restarts': self._register, 'sync_restarts': self._sync,
                'reloads': self._reload, 'workload_starts': self._starts.copy()}

    def finish(self):
        """Require every cut, including the tail through cleanup. Not a full-role verdict."""
        valid = self._valid and self._cut == len(CUTS)
        self._valid = False
        _need(valid, 'incomplete observation')
