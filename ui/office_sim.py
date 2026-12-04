"""Deterministic office choreography. This module has no Qt or wall-clock dependencies."""

from dataclasses import dataclass, field
from itertools import combinations
from math import ceil, cos, hypot, pi, sin
from random import Random

from ui.office_skits import PARTNER_SKITS, ShuffleDeck, Skit, skits_for_character

DESKS = ((.16, .20), (.35, .20), (.54, .20), (.73, .20))
LOUNGE = ((.18, .55), (.44, .54), (.69, .57), (.88, .54), (.42, .92), (.88, .86))
INBOX = (.13, .86)
PLANT = (.075, .45)
COFFEE = (.94, .35)
MIN_X, MAX_X, MIN_Y, MAX_Y = .025, .98, .085, 1
CHAT_LINES = {
    "antigravity": "심심해~ 뭐 재밌는 일 없어?",
    "claude": "검토할 항목은 늘 있습니다.",
    "codex": "확인했어. 지금은 조용해.",
}
CHAT_REPLIES = {
    "antigravity": "그럼 커피 한 잔 할래?",
    "claude": "잠깐 쉬었다 가시죠.",
    "codex": "좋아. 다음 건 들어오면 알려줄게.",
}
CONTEXTS = {"working": {"coding", "terminal"}, "research": {"research"},
            "done": {"done"}, "alert": {"alert"}, "idle": {"idle", "collab"}}


@dataclass(slots=True)
class SkitRun:
    skit: Skit
    direction: int
    mark: tuple[float, float]
    partner: str | None = None
    receiver: bool = False
    phase: int = 0
    started: float = 0.0
    play_start: float = 0.0

    @property
    def steps(self):
        return self.skit.partner_steps if self.receiver else self.skit.steps

    @property
    def step(self):
        return self.steps[self.phase]

    def progress(self, now):
        return min(1.0, max(0.0, (now - self.started) / self.step.seconds))

    def chase_point(self, now):
        u = self.progress(now)
        return (self.mark[0] + self.direction * .19 * sin(u * 2.5 * pi),
                self.mark[1] + .045 * sin(u * 4 * pi))

    def pose(self, now):
        u = self.progress(now)
        move = self.step.move
        if move == "hop_arc":
            return 13 * sin(pi * u), 3 * self.direction * sin(2 * pi * u), 1.0
        if move == "spin_flip":
            return 4 * sin(pi * u), 0.0, max(.20, abs(cos(2 * pi * u)))
        if move == "wobble_trip":
            return 2 * sin(pi * u), self.direction * 13 * sin(3 * pi * u) * (1 - u), 1.0
        return 0.0, 0.0, 1.0


@dataclass
class OfficeAgent:
    actor: dict
    slot: int
    x: float
    y: float
    tx: float = field(init=False)
    ty: float = field(init=False)
    state: str = ""
    motion: str = "idle"
    state_since: float = 0.0
    next_action: float = 0.0
    facing_left: bool = False
    moving: bool = False
    carrying: bool = False
    delivered_at: float = -1000.0
    hop_at: float = -1000.0
    speech: str = ""
    speech_started: float = 0.0
    speech_until: float = 0.0
    chat_partner: str | None = None
    chat_ready: float = 0.0
    resume_at: float = 0.0
    skit: SkitRun | None = None
    deck: ShuffleDeck | None = None
    next_skit: float = 0.0

    def __post_init__(self):
        self.tx, self.ty = self.x, self.y

    @property
    def actor_id(self):
        return self.actor["actor_id"]

    @property
    def desk(self):
        if self.slot >= len(DESKS):
            return LOUNGE[self.slot - len(DESKS)]
        return DESKS[self.slot]

    def enter(self, state, motion, now, target=None, carrying=False):
        self.state, self.motion, self.state_since = state, motion, now
        self.tx, self.ty = target if target is not None else (self.x, self.y)
        self.tx = min(MAX_X, max(MIN_X, self.tx))
        self.ty = min(MAX_Y, max(MIN_Y, self.ty))
        self.carrying = carrying
        self.moving = target is not None

    def say(self, speech, now, duration=4):
        self.speech, self.speech_started, self.speech_until = speech, now, now + duration

    @property
    def behavior(self):
        return self.actor["motion"]


class OfficeSimulation:
    def __init__(self, seed=42):
        self.agents = {}
        self.random = Random(seed)
        self.skit_random = Random(None if seed is None else seed + 1)
        self.pair_deck = ShuffleDeck(self.skit_random)
        self.next_chat = None
        self.next_pair = None
        self.calm = False

    def set_calm(self, calm, now):
        self.calm = calm
        for agent in self.agents.values():
            if calm:
                agent.next_skit = max(agent.next_skit, now + 10)
            elif agent.next_skit > now + 5:
                agent.next_skit = now + self.skit_random.uniform(2, 5)
        if self.next_pair is not None:
            self.next_pair = max(self.next_pair, now + 23) if calm else min(self.next_pair, now + 12)

    def sync(self, actors, now):
        for actor_id in self.agents.keys() - {actor["actor_id"] for actor in actors}:
            self.stop_skit(self.agents[actor_id], now)
            self._end_chat(self.agents[actor_id], now)
            del self.agents[actor_id]
        used = {agent.slot for agent in self.agents.values()}
        for actor in actors:
            actor_id = actor["actor_id"]
            agent = self.agents.get(actor_id)
            if agent is None:
                slot = next(index for index in range(10) if index not in used)
                used.add(slot)
                x, y = (DESKS + LOUNGE)[slot]
                agent = self.agents[actor_id] = OfficeAgent(actor, slot, x, y)
                agent.deck = ShuffleDeck(self.skit_random)
                self._assign(agent, now)
            else:
                previous = (agent.behavior, agent.actor.get("mood_started_at"), agent.actor["session_id"])
                previous_speech = agent.actor["speech"]
                agent.actor = actor
                if previous != (agent.behavior, actor.get("mood_started_at"), actor["session_id"]):
                    self.stop_skit(agent, now)
                    self._end_chat(agent, now)
                    self._assign(agent, now)
                elif actor["speech"] and actor["speech"] != previous_speech:
                    agent.say(actor["speech"], now)
        if self.next_chat is None:
            self.next_chat = now + 9.0
            self.next_pair = now + 22.0

    def _assign(self, agent, now):
        behavior = agent.behavior
        agent.next_skit = now + self.skit_random.uniform(9, 16)
        agent.say("", now, 0)
        if behavior == "done":
            agent.enter("delivering_done", "carry", now, self._delivery_stop(agent), carrying=True)
        elif behavior == "alert":
            # The front row is split into standing points so multiple alerts stay legible.
            points = ((.92, .89), (.62, .97), (.80, .94), (.43, .89), (.56, .80),
                      (.94, .76), (.75, .73), (.33, .96), (.68, .86), (.48, .71))
            agent.enter("stepping_forward", "alert", now, points[agent.slot])
            if agent.actor["speech"]:
                agent.say(agent.actor["speech"], now)
        elif behavior == "research":
            self._visit_inbox(agent, "fetching_files", now)
        elif behavior == "working":
            self._at_desk(agent, now)
        elif behavior == "sleep":
            rest = LOUNGE[agent.slot % len(LOUNGE)]
            agent.enter("heading_to_nap", "idle", now, rest)
        else:
            agent.enter("idle", "idle", now)
            agent.next_action = now + self.random.uniform(1.5, 5)
        if behavior not in {"alert", "done"} and agent.actor["speech"]:
            agent.say(agent.actor["speech"], now)

    def _delivery_stop(self, agent):
        lane = sum(other.slot < agent.slot and other.behavior == "done" for other in self.agents.values())
        return INBOX[0] + .075 + (lane % 4) * .125, INBOX[1] + (lane // 4) * .085

    def _at_desk(self, agent, now):
        if hypot(agent.x - agent.desk[0], agent.y - agent.desk[1]) > .045:
            agent.enter("returning_to_desk", "carry", now, agent.desk, carrying=True)
        else:
            self._work(agent, now)

    def _work(self, agent, now):
        agent.enter("at_desk", agent.behavior, now)
        agent.next_action = now + self.random.uniform(11, 19)

    def _visit_inbox(self, agent, state, now):
        stop = (INBOX[0] + .075 + (agent.slot % 3) * .066, .62 + .075 * (agent.slot % 2))
        agent.enter(state, "carry", now, stop, carrying=True)

    def _arrive(self, agent, now):
        match agent.state:
            case "delivering_done":
                agent.enter("celebrating", "done", now)
                agent.delivered_at = agent.hop_at = now
            case "stepping_forward":
                agent.enter("calling_for_help", "alert", now)
            case "delivering_docs":
                agent.delivered_at = now
                agent.enter("returning_to_desk", "carry", now, agent.desk, carrying=True)
            case "fetching_files":
                agent.enter("inspecting_files", "research", now)
                agent.next_action = now + self.random.uniform(2.8, 4.5)
            case "returning_to_desk":
                self._work(agent, now)
                agent.next_skit = max(agent.next_skit, now + 6)
            case "heading_to_nap":
                agent.enter("sleep", "sleep", now)
            case "approaching_chat":
                agent.enter("waiting_for_chat", "idle", now)
            case "strolling":
                agent.enter("idle", "idle", now)
                agent.next_action = now + self.random.uniform(2, 6)

    def _schedule(self, agent, now):
        if agent.skit:
            self._advance_skit(agent, now)
            return
        available = agent.state in {"at_desk", "inspecting_files", "idle", "celebrating", "calling_for_help"}
        if (available and now >= agent.next_skit and agent.behavior in CONTEXTS
                and not agent.actor.get("mood_started_at")
                and not (agent.state == "at_desk" and agent.behavior == "working"
                         and agent.delivered_at < 0)
                and sum(other.skit is not None for other in self.agents.values()) < (2 if self.calm else 4)):
            if self.start_skit(agent, now):
                return
        if agent.state == "at_desk" and now >= agent.next_action:
            if agent.behavior == "research":
                self._visit_inbox(agent, "fetching_files", now)
            else:
                coworkers = [other for other in self.agents.values() if other is not agent and other.state == "at_desk"]
                if coworkers and self.random.random() < .38:
                    other = self.random.choice(coworkers)
                    destination = (other.x + (.11 if other.x < .79 else -.11),
                                   other.y + (.17 if other.y < .79 else -.17))
                    agent.enter("delivering_docs", "carry", now, destination, carrying=True)
                else:
                    self._visit_inbox(agent, "delivering_docs", now)
        elif agent.state == "inspecting_files" and now >= agent.next_action:
            self._at_desk(agent, now)
        elif agent.state == "idle" and now >= agent.next_action:
            spots = [spot for spot in LOUNGE if hypot(agent.x - spot[0], agent.y - spot[1]) > .16]
            agent.enter("strolling", "idle", now, self.random.choice(spots or LOUNGE))
        elif agent.state == "chatting" and now >= agent.resume_at:
            self._end_chat(agent, now)

    def _solo_cards(self, agent, lively=False):
        allowed = CONTEXTS.get(agent.behavior, ())
        return (skit for skit in skits_for_character(agent.actor["character"])
                if not skit.partner_steps and (lively or skit.category in allowed)
                and (not lively or any(step.move != "hold" or step.speed >= 1.5 for step in skit.steps)))

    def start_skit(self, agent, now, skit=None, partner=None, lively=False):
        skit = skit or agent.deck.draw(self._solo_cards(agent, lively))
        if (not skit or skit.character not in (None, agent.actor["character"])
                or bool(skit.partner_steps) != (partner is not None) or partner is agent
                or (partner and skit.receiver and partner.actor["character"] != skit.receiver)):
            return False
        direction = self.skit_random.choice((-1, 1))
        if partner:
            self.stop_skit(partner, now)
            center = min(.75, max(.25, (agent.x + partner.x) / 2))
            mark = (center, min(.89, max(.58, (agent.y + partner.y) / 2)))
            direction = 1 if agent.x <= partner.x else -1
        else:
            mark = {"desk": agent.desk, "inbox": (.24, .65), "coffee": (.82, .42),
                    "wall": (.62 + direction * .15, .40), "plant": (.22, .48)}.get(skit.zone)
            if mark is None:
                mark = (min(.73, max(.27, agent.x + direction * .16)),
                        min(.88, max(.54, agent.y + .10)))
        self.stop_skit(agent, now)
        for performer, receiver in ((agent, False), (partner, True)):
            if performer:
                other = agent if receiver else partner
                self._end_chat(performer, now)
                performer.skit = SkitRun(skit, -direction if receiver else direction, mark,
                                        other.actor_id if other else None, receiver, play_start=now)
                self._begin_phase(performer, now)
        return True

    def _begin_phase(self, agent, now):
        run = agent.skit
        run.started = now
        step = run.step
        target = None
        if step.move == "approach_partner":
            target = (run.mark[0] - run.direction * .105, run.mark[1])
        elif step.move == "move_to_zone":
            target = run.mark
        elif step.move == "patrol_lr":
            pass_direction = -run.direction if run.phase % 2 else run.direction
            target = (agent.x + pass_direction * .12, run.mark[1])
        elif step.move == "chase_target":
            target = run.chase_point(now)
        agent.enter("skit", step.motion, now, target, step.motion == "carry")
        agent.facing_left = (target[0] < agent.x) if target and abs(target[0] - agent.x) > .02 else run.direction < 0
        if step.speak:
            line = run.skit.line(agent.actor["character"], run.receiver)
            # Keep an active real approval message authoritative during the skit.
            if not (agent.actor["urgent"] and agent.speech_until > now):
                agent.say(line, now, min(2.3, sum(s.seconds for s in run.steps[run.phase:])))

    def _advance_skit(self, agent, now):
        run = agent.skit
        if now >= run.started + run.step.seconds:
            if run.phase == len(run.steps) - 1:
                self.stop_skit(agent, now)
                return
            run.phase += 1
            self._begin_phase(agent, run.started + run.steps[run.phase - 1].seconds)
        if run.step.move == "chase_target":
            x, y = run.chase_point(now)
            agent.tx, agent.ty = x - run.direction * .050, y
            agent.moving = True
        elif run.step.move == "spin_flip":
            agent.facing_left = (run.direction < 0) != (.24 < run.progress(now) < .76)
        elif run.partner and run.step.move == "hold" and (other := self.agents.get(run.partner)):
            agent.facing_left = other.x < agent.x

    def stop_skit(self, agent, now):
        run = agent.skit
        if run is None:
            return
        partner = self.agents.get(run.partner)
        for performer in (agent, partner):
            if performer is None or performer.skit is None:
                continue
            performer.skit = None
            performer.say("", now, 0)
            if performer.behavior in {"done", "alert"}:
                performer.enter("celebrating" if performer.behavior == "done" else "calling_for_help",
                                performer.behavior, now)
                performer.state_since = now - 5  # The status bubble already had its turn.
            else:
                self._assign(performer, now)
            pause = (10.0, 19.0) if self.calm else (1.8, 5.2)
            performer.next_skit = now + self.skit_random.uniform(*pause)

    def _pair(self, now):
        if now < self.next_pair:
            return
        available = [a for a in self.agents.values() if not a.skit and not a.chat_partner
                     and not a.actor["urgent"] and not a.actor.get("mood_started_at")
                     and a.state in {"idle", "strolling", "at_desk", "inspecting_files", "celebrating"}]
        space = (2 if self.calm else 4) - sum(a.skit is not None for a in self.agents.values())
        if len(available) < 2 or space < 2:
            self.next_pair = now + 1.0
            return
        receivers = [a for a in available if a.actor["character"] == "claude"]
        skit = self.pair_deck.draw(s for s in PARTNER_SKITS if not s.receiver or receivers)
        receiver = self.skit_random.choice(receivers if skit.receiver else available)
        sender = self.skit_random.choice([a for a in available if a is not receiver])
        self.start_skit(sender, now, skit, receiver)
        self.next_pair = now + self.skit_random.uniform(*((23, 37) if self.calm else (11, 18)))

    def _end_chat(self, agent, now):
        partner = self.agents.get(agent.chat_partner)
        if partner is None:
            return
        for other in (agent, partner):
            other.chat_partner = None
            other.enter("idle", "idle", now)
            other.say("", now, 0)
            other.next_action = now + self.random.uniform(2, 5)

    def _chat(self, now):
        for agent in self.agents.values():
            if agent.state != "waiting_for_chat":
                continue
            other = self.agents[agent.chat_partner]
            if other.state == "waiting_for_chat":
                for speaker, listener, lines, delay in ((agent, other, CHAT_LINES, 0), (other, agent, CHAT_REPLIES, 1.4)):
                    speaker.enter("chatting", "idle", now)
                    speaker.facing_left = listener.x < speaker.x
                    speaker.say(lines[speaker.actor["harness"]], now + delay, 4 - delay)
                    speaker.resume_at = now + 4
            elif now >= agent.chat_ready:
                self._end_chat(agent, now)
        if self.next_chat is None or now < self.next_chat:
            return
        self.next_chat = now + self.random.uniform(12, 22)
        available = [agent for agent in self.agents.values() if agent.state in {"idle", "strolling"}
                     and agent.behavior == "idle"]
        if len(available) >= 2:
            left, right = sorted(self.random.sample(available, 2), key=lambda agent: agent.x)
            middle = min(.77, max(.31, (left.x + right.x) / 2))
            for agent, other, offset in ((left, right, -.072), (right, left, .072)):
                agent.chat_partner, agent.chat_ready = other.actor_id, now + 7
                agent.enter("approaching_chat", "idle", now, (middle + offset, .78))

    @staticmethod
    def _speed(agent):
        if agent.skit:
            return .70 if agent.skit.step.move == "chase_target" else .49
        if agent.state == "stepping_forward":
            return .82
        if agent.state == "delivering_done":
            return .61
        if agent.state in {"strolling", "approaching_chat", "heading_to_nap"}:
            return .18
        return .34

    def step(self, dt, now):
        if dt <= 0:
            return
        count = ceil(dt / .04)
        frame = dt / count
        for index in range(count):
            self._step_frame(frame, now - dt + (index + 1) * frame)

    def _step_frame(self, dt, now):
        agents = tuple(self.agents.values())
        start_x = [agent.x for agent in agents]
        for agent in agents:
            self._schedule(agent, now)
            if not agent.moving:
                continue
            dx, dy = agent.tx - agent.x, agent.ty - agent.y
            length = hypot(dx, dy)
            distance = self._speed(agent) * dt
            if length <= max(distance, .024):
                # Keep the current separation offset when close enough to its mark.
                if agent.skit:
                    agent.moving = False
                else:
                    self._arrive(agent, now)
            else:
                agent.x += dx * distance / length
                agent.y += dy * distance / length
        for a, b in combinations(agents, 2):
            dx, dy = (a.x - b.x) / .12, (a.y - b.y) / .23
            gap = hypot(dx, dy)
            if gap >= 1:
                continue
            dx, dy = (dx / gap, dy / gap) if gap > .001 else (-1, 0)
            # Side-step around fixed coworkers when a target is behind them.
            if a.moving != b.moving:
                moving = a if a.moving else b
                if abs(dx) < .5 and abs(moving.ty - moving.y) > .065:
                    moving.x += (.18 if moving.slot % 2 else -.18) * dt * (1 - gap)
            push = min(.46, (1 - gap) * dt * 8)
            weight = .5 if a.moving == b.moving else .85 if a.moving else .15
            a.x += dx * push * weight * .12
            a.y += dy * push * weight * .23
            b.x -= dx * push * (1 - weight) * .12
            b.y -= dy * push * (1 - weight) * .23
        for agent, previous in zip(agents, start_x):
            agent.x = min(MAX_X, max(MIN_X, agent.x))
            agent.y = min(MAX_Y, max(MIN_Y, agent.y))
            if agent.moving and abs(agent.x - previous) > .0005:
                agent.facing_left = agent.x < previous
        self._chat(now)
        if self.next_pair is not None:
            self._pair(now)
