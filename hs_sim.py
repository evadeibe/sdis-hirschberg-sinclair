"""
hs_sim.py - Discrete-event simulation of the Hirschberg-Sinclair (HS) leader
election algorithm on a bidirectional ring.

Reference (course source): "Hirschberg-Sinclair", https://algorithm.tamnd.com/hirschberg-sinclair/
  (pseudocode, bounds and an MIT-licensed Python simulator). Secondary reference:
  M. Bampi, "hs-algorithm" (Go), https://github.com/mbampi/hs-algorithm, which follows
  N. A. Lynch, "Distributed Algorithms" (1996), sec. 3.4.

The message-handling rules below are the ones stated in the reference pseudocode
(out token forwarded / turned back / discarded, in token relayed, two replies
start the next phase, own out token = leader, optional <leader> announcement).
Validated against the reference's worked example (IDs 3,7,1,5,2): 55 election
messages, 5 announcement messages, leader at index 1, 19 synchronous rounds. The protocol
itself is NOT modified. What this file adds around it is the instrumentation
the assignment needs and the Go version lacks:
  * a seeded, deterministic discrete-event engine (instead of goroutines and
    wall-clock scheduling), so every run is reproducible;
  * control of ring size and of the ID order around the ring;
  * counting of sent / delivered messages and completion time in simulated
    time units (1 unit = one hop delay);
  * a correctness check over the whole execution (unique leader = max ID).

Usage (single run with trace):
  python3 hs_sim.py --n 8 --order random --seed 1 --trace
"""

from __future__ import annotations

import argparse
import heapq
import math
import random
from dataclasses import dataclass, field

LEFT, RIGHT = "L", "R"          # side a message arrives FROM / is sent TO
OUT, IN = "out", "in"           # outbound probe / inbound reply


def opposite(side: str) -> str:
    return RIGHT if side == LEFT else LEFT


@dataclass
class Message:
    uid: int        # UID of the process that created the token
    hops: int       # hops still to travel outbound
    way: str        # OUT or IN
    phase: int      # phase of the originator (for statistics only)


@dataclass
class Process:
    pos: int
    uid: int
    phase: int = 0
    got_left: bool = False
    got_right: bool = False
    leader: bool = False
    known_leader: int | None = None
    last_phase_started: int = 0


# --------------------------------------------------------------------------
# ID orders around the ring (position i -> uid)
# --------------------------------------------------------------------------
def bit_reversal(n: int) -> list[int]:
    """Bit-reversal permutation (n power of 2): exactly n/2^k processes start
    phase k, the most survivors per phase. It is NOT the order with the most
    messages: for n=8 it gives 88, while the worst order gives 89."""
    bits = max(1, int(math.log2(n)))
    if 2 ** bits != n:
        raise ValueError("bitrev order needs n to be a power of 2")
    return [int(format(i, f"0{bits}b")[::-1], 2) for i in range(n)]


def make_ids(n: int, order: str, rng: random.Random) -> list[int]:
    if order == "random":
        ids = list(range(n))
        rng.shuffle(ids)
        return ids
    if order == "ascending":            # 0,1,2,...,n-1 clockwise
        return list(range(n))
    if order == "descending":
        return list(range(n - 1, -1, -1))
    if order == "bitrev":
        return bit_reversal(n)
    raise ValueError(f"unknown order {order}")


# --------------------------------------------------------------------------
# Simulator
# --------------------------------------------------------------------------
@dataclass
class Result:
    n: int
    order: str
    seed: int
    ids: list[int]
    leader_uid: int | None
    leaders_declared: list[int]
    t_leader: float | None
    msgs_at_leader: int            # messages SENT up to leader declaration
    in_flight_at_leader: int       # sent but not yet delivered at that moment
    msgs_total: int                # messages sent in the whole execution
    msgs_announce: int             # 'elected' messages (only with --announce)
    t_all_know: float | None
    phases: int                    # highest phase started by any process
    msgs_per_phase: dict = field(default_factory=dict)
    starters_per_phase: dict = field(default_factory=dict)
    correct: bool = False
    check_detail: str = ""


class HSRing:
    def __init__(self, ids, delay=1.0, jitter=0.0, seed=0, announce=False,
                 trace=False):
        self.n = len(ids)
        self.procs = [Process(pos=i, uid=u) for i, u in enumerate(ids)]
        self.delay, self.jitter = delay, jitter
        self.rng = random.Random(seed + 10_000)  # delay RNG (independent of IDs)
        self.announce, self.trace = announce, trace
        self.now = 0.0
        self.queue: list = []
        self.seq = 0
        self.last_arrival: dict = {}             # FIFO per directed channel
        self.sent = 0
        self.delivered = 0
        self.sent_announce = 0
        self.msgs_per_phase: dict[int, int] = {}
        self.starters_per_phase: dict[int, int] = {}
        self.leaders: list[int] = []
        self.t_leader = None
        self.msgs_at_leader = None
        self.in_flight_at_leader = None
        self.t_all_know = None

    # -- network -----------------------------------------------------------
    def _send(self, src: int, to_side: str, msg) -> None:
        dst = (src + 1) % self.n if to_side == RIGHT else (src - 1) % self.n
        arrives_from = LEFT if to_side == RIGHT else RIGHT
        d = self.delay
        if self.jitter:
            d = self.delay * (1 + self.rng.uniform(-self.jitter, self.jitter))
        t = self.now + d
        ch = (src, dst)
        # Channels are kept FIFO. HS does not need it; it only matters with
        # jitter > 0 (with fixed delays the order is FIFO anyway).
        t = max(t, self.last_arrival.get(ch, -1) + 1e-9)
        self.last_arrival[ch] = t
        self.seq += 1
        heapq.heappush(self.queue, (t, self.seq, dst, arrives_from, msg))
        if isinstance(msg, Message):
            self.sent += 1
            self.msgs_per_phase[msg.phase] = self.msgs_per_phase.get(msg.phase, 0) + 1
        else:
            self.sent_announce += 1
        if self.trace:
            p = self.procs[src]
            print(f"  t={self.now:5.1f}  {p.uid:>3} -> {self.procs[dst].uid:<3} {msg}")

    def _start_phase(self, p: Process) -> None:
        p.last_phase_started = p.phase
        self.starters_per_phase[p.phase] = self.starters_per_phase.get(p.phase, 0) + 1
        hops = 2 ** p.phase
        if self.trace:
            print(f"t={self.now:5.1f}  process {p.uid} starts phase {p.phase} (distance {hops})")
        self._send(p.pos, LEFT, Message(p.uid, hops, OUT, p.phase))
        self._send(p.pos, RIGHT, Message(p.uid, hops, OUT, p.phase))

    # -- protocol (port of reference handleMessage) ------------------------
    def _handle(self, p: Process, msg: Message, from_side: str) -> None:
        if msg.uid == p.uid and msg.way == OUT:
            # own outbound token travelled all the way round: p is the leader.
            # Both tokens (left and right) eventually come round; the reference
            # stops at the first one, so the second is just absorbed here.
            if p.leader:
                return
            p.leader = True
            self.leaders.append(p.uid)
            if self.t_leader is None:
                self.t_leader = self.now
                self.msgs_at_leader = self.sent
                self.in_flight_at_leader = self.sent - self.delivered
                if self.trace:
                    print(f"t={self.now:5.1f}  *** process {p.uid} declares itself LEADER ***")
                if self.announce:
                    p.known_leader = p.uid
                    self._send(p.pos, RIGHT, ("elected", p.uid))
            return
        if msg.uid == p.uid:                         # own inbound token back
            if from_side == LEFT:
                p.got_left = True
            else:
                p.got_right = True
            if p.got_left and p.got_right:
                p.got_left = p.got_right = False
                p.phase += 1
                self._start_phase(p)
            return
        if msg.way == OUT:
            if msg.uid < p.uid:
                if self.trace:
                    print(f"t={self.now:5.1f}  process {p.uid} discards token of {msg.uid}")
                return                               # swallow smaller UID
            msg = Message(msg.uid, msg.hops - 1, msg.way, msg.phase)
            if msg.hops == 0:                        # end of range: bounce back
                msg.way = IN
                self._send(p.pos, from_side, msg)
            else:                                    # keep going outwards
                self._send(p.pos, opposite(from_side), msg)
            return
        # inbound token of somebody else: relay towards its owner
        self._send(p.pos, opposite(from_side), msg)

    def _handle_announce(self, p: Process, payload) -> None:
        _, uid = payload
        if p.uid == uid:                             # announcement went round
            self.t_all_know = self.now
            return
        p.known_leader = uid
        self._send(p.pos, RIGHT, payload)

    # -- main loop -----------------------------------------------------------
    def run(self) -> None:
        for p in self.procs:                         # every process is an initiator
            self._start_phase(p)
        while self.queue:
            t, _, dst, from_side, msg = heapq.heappop(self.queue)
            self.now = t
            self.delivered += 1
            p = self.procs[dst]
            if isinstance(msg, Message):
                self._handle(p, msg, from_side)
            else:
                self._handle_announce(p, msg)


def simulate(n: int, order: str = "random", seed: int = 1, delay: float = 1.0,
             jitter: float = 0.0, announce: bool = False, trace: bool = False,
             ids: list[int] | None = None) -> Result:
    rng = random.Random(seed)
    if ids is None:
        ids = make_ids(n, order, rng)
    else:
        order = "explicit"
    ring = HSRing(ids, delay=delay, jitter=jitter, seed=seed,
                  announce=announce, trace=trace)
    ring.run()

    # ---- correctness check over the whole execution ----------------------
    max_uid = max(ids)
    problems = []
    if len(ring.leaders) != 1:
        problems.append(f"{len(ring.leaders)} leaders declared: {ring.leaders}")
    elif ring.leaders[0] != max_uid:
        problems.append(f"leader {ring.leaders[0]} != max uid {max_uid}")
    if announce and any(p.known_leader != max_uid for p in ring.procs):
        problems.append("some process does not know the leader")
    correct = not problems

    return Result(
        n=n, order=order, seed=seed, ids=list(ids),
        leader_uid=ring.leaders[0] if ring.leaders else None,
        leaders_declared=list(ring.leaders),
        t_leader=ring.t_leader,
        msgs_at_leader=ring.msgs_at_leader or 0,
        in_flight_at_leader=ring.in_flight_at_leader or 0,
        msgs_total=ring.sent,
        msgs_announce=ring.sent_announce,
        t_all_know=ring.t_all_know,
        phases=max(p.last_phase_started for p in ring.procs),
        msgs_per_phase=dict(sorted(ring.msgs_per_phase.items())),
        starters_per_phase=dict(sorted(ring.starters_per_phase.items())),
        correct=correct,
        check_detail="OK" if correct else "; ".join(problems),
    )


# --------------------------------------------------------------------------
# Theory (Lynch 1996, sec. 3.4)
# --------------------------------------------------------------------------
def lynch_msg_bound(n: int) -> int:
    """Lynch (1996) bound on election messages: 8n(1 + ceil(log2 n))."""
    return 8 * n * (1 + math.ceil(math.log2(n)))


def theory_msg_bound(n: int) -> int:
    """Tighter bound given by the course source (algorithm.tamnd.com):
    8n*ceil(log2 n) - 2n election messages, n >= 2."""
    return 8 * n * math.ceil(math.log2(n)) - 2 * n


def theory_time_bound(n: int) -> int:
    """Synchronous time until the leader knows: 2(2^L - 1) + n, L = ceil(log2 n)
    (= 3n - 2 when n is a power of 2, always < 5n)."""
    L = math.ceil(math.log2(n))
    return 2 * (2 ** L - 1) + n


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--order", default="random",
                    choices=["random", "ascending", "descending", "bitrev"])
    ap.add_argument("--ids", type=str, default=None,
                    help="explicit clockwise ID list, e.g. 3,7,1,5")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--jitter", type=float, default=0.0)
    ap.add_argument("--announce", action="store_true",
                    help="leader circulates an 'elected' message so all know it")
    ap.add_argument("--trace", action="store_true")
    a = ap.parse_args()
    ids = [int(x) for x in a.ids.split(",")] if a.ids else None
    n = len(ids) if ids else a.n
    r = simulate(n, a.order, a.seed, jitter=a.jitter, announce=a.announce,
                 trace=a.trace, ids=ids)
    print()
    print(f"Ring (clockwise): {r.ids}")
    print(f"Leader: {r.leader_uid}   correctness: {r.check_detail}")
    print(f"Messages until leader declared: {r.msgs_at_leader} "
          f"(in flight at that moment: {r.in_flight_at_leader}; whole run: {r.msgs_total})")
    if a.announce:
        print(f"'elected' messages: {r.msgs_announce}; all know leader at t={r.t_all_know}")
    print(f"Completion time: {r.t_leader} time units; last phase started: {r.phases}")
    print(f"Processes starting each phase: {r.starters_per_phase}")
    print(f"Messages per phase: {r.msgs_per_phase}")
    print(f"Theory: messages <= {theory_msg_bound(n)} (Lynch: {lynch_msg_bound(n)}), "
          f"synchronous time = {theory_time_bound(n)}")