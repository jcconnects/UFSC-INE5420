"""Gaits: how each way of moving poses the joints over a stride.

A stride is one full cycle of both legs; its phase runs from 0 to 1. The left
foot strikes the ground at phase 0 and, in a walk or a run, the right foot half
a stride later, so both legs share one description, read half a stride apart;
in a jump both feet move together. The arms swing with the opposite leg.

The legs are posed from where the feet must go rather than from angle tables.
On the ground, a foot's pivot (the heel just after the strike, the toe as the
heel lifts) slides back under the hip along a straight track at constant speed:
the speed at which the body will travel over it. In the swing the foot flies
forward on an arc to its next strike, arriving at the track's speed so it lands
without scuffing. Two-link inverse kinematics turns each ankle position into hip
and knee angles, and the ankle angle sets the foot's pitch. Every planted foot
rides the same track at the same depth below the hip, so the walk hands the
body from foot to foot with both feet down, at a steady pace. The arms and the
trunk are keyframed angle curves.

The timing follows the professor's biped gait charts: a walk keeps each foot
down for ~60% of the stride (one or two feet on the ground); a run for 30-45%
(one foot or none: two flight phases per stride).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .skeleton import HEEL, SHIN, THIGH, TOE


@dataclass(frozen=True)
class Curve:
    """A looping curve: (phase, value) keys over one cycle, joined smoothly.

    Between keys it is a cubic Hermite segment whose tangents are the slopes
    across each key's neighbors (Catmull-Rom), wrapping past 1 back to the first
    key, so the loop has no seam. A single key is a constant.
    """

    keys: tuple[tuple[float, float], ...]

    def __call__(self, phase: float) -> float:
        if len(self.keys) == 1:
            return self.keys[0][1]
        u = phase % 1.0
        # Last key at or before u; -1 is the previous loop's last key.
        i = max((k for k, (key_phase, _) in enumerate(self.keys) if key_phase <= u), default=-1)
        (u0, v0), (u1, v1) = self._key(i), self._key(i + 1)
        h = u1 - u0
        return _hermite(v0, v1, h * self._slope(i), h * self._slope(i + 1), (u - u0) / h)

    def _key(self, i: int) -> tuple[float, float]:
        """Key i with its phase unwrapped, so indices past either end reach the neighbor loops."""
        phase, value = self.keys[i % len(self.keys)]
        return phase + i // len(self.keys), value

    def _slope(self, i: int) -> float:
        (u0, v0), (u1, v1) = self._key(i - 1), self._key(i + 1)
        return (v1 - v0) / (u1 - u0)


def _flat(value: float) -> Curve:
    return Curve(((0.0, value),))


@dataclass(frozen=True)
class Gait:
    """One way of moving: its stride timing, foot paths and arm and trunk curves."""

    name: str
    period: float  # seconds per stride
    duty_factor: float  # fraction of the stride each foot is on the ground
    reach: float  # where a planted foot's track starts, ahead of the hip (m)
    stance_length: float  # how far the track runs back while the foot is down (m)
    hip_height: Curve  # hip joints above the ground, over the stride phase (m)
    lift: float  # height of the swing arc (m)
    foot_pitch: Curve  # over the leg's own phase, 0 = its strike (degrees, toes up > 0)
    shoulder: Curve  # arm curves: over the opposite leg's phase (degrees)
    elbow: Curve
    waist: Curve  # trunk curves: over the stride phase (degrees)
    neck: Curve
    leg_offset: float = 0.5  # how far the right leg's phase runs ahead of the left's (0: in step)

    def leg_phases(self, phase: float) -> dict[str, float]:
        """Each leg's own phase at a stride phase."""
        return {"left": phase % 1.0, "right": (phase + self.leg_offset) % 1.0}

    def next_strike(self, phase: float) -> float:
        """Stride phase of the first foot strike after `phase`, past 1 if it comes in the next stride."""
        strikes = (0.0, (1.0 - self.leg_offset) % 1.0)  # where each leg's own phase returns to 0
        return min(strike if strike > phase else strike + 1.0 for strike in strikes)

    def pose(self, phase: float, stride: float = 1.0) -> dict[str, float]:
        """Every joint's angle (degrees) at a stride phase.

        `stride` scales how far the feet reach and travel: 1 is the full gait,
        0 steps in place. Hip/shoulder/elbow > 0 swing forward, knee > 0 folds
        back, ankle > 0 lifts the toes, waist > 0 leans forward.
        """
        legs = self.leg_phases(phase)
        pose = {"waist": self.waist(phase), "neck": self.neck(phase)}
        for side, other_side in (("left", "right"), ("right", "left")):
            hip, knee = _leg_angles(*self._ankle(legs[side], phase, stride))
            pose[f"{side}_hip"] = hip
            pose[f"{side}_knee"] = knee
            pose[f"{side}_ankle"] = self.foot_pitch(legs[side]) - hip + knee
            pose[f"{side}_shoulder"] = self.shoulder(legs[other_side])
            pose[f"{side}_elbow"] = self.elbow(legs[other_side])
        return pose

    def support_leg(self, phase: float) -> str | None:
        """The foot carrying the body: of the feet on the ground, the one that landed last.

        None while both feet are in the air (a run's flight phases).
        """
        legs = self.leg_phases(phase)
        down = [side for side, leg_phase in legs.items() if leg_phase < self.duty_factor]
        return min(down, key=lambda side: legs[side], default=None)

    def _ankle(self, leg_phase: float, phase: float, stride: float) -> tuple[float, float]:
        """Ankle (forward, up) from the hip, for a leg at its own phase and the stride at `phase`."""
        if leg_phase < self.duty_factor:
            return self._planted_ankle(leg_phase, phase, stride)
        # Swing: from the toe-off to the next strike, matching the track's speed at both ends.
        lift_off = self._planted_ankle(self.duty_factor, phase - (leg_phase - self.duty_factor), stride)
        strike = self._planted_ankle(0.0, phase + (1.0 - leg_phase), stride)
        s = (leg_phase - self.duty_factor) / (1.0 - self.duty_factor)
        track_speed = -stride * self.stance_length / self.duty_factor * (1.0 - self.duty_factor)
        forward = _hermite(lift_off[0], strike[0], track_speed, track_speed, s)
        ease = (1.0 - math.cos(math.pi * s)) / 2.0
        up = lift_off[1] + (strike[1] - lift_off[1]) * ease + self.lift * math.sin(math.pi * s)
        return forward, up

    def _planted_ankle(self, leg_phase: float, phase: float, stride: float) -> tuple[float, float]:
        """Ankle of a foot on the ground: its pivot rides the track, the foot pitched about it."""
        track = stride * (self.reach - self.stance_length * leg_phase / self.duty_factor)
        pitch = self.foot_pitch(leg_phase)
        pivot_forward, _ = pivot = HEEL if pitch > 0 else TOE
        turned_forward, turned_up = _pitched(pivot, pitch)
        return track + pivot_forward - turned_forward, -self.hip_height(phase) - turned_up


def _leg_angles(forward: float, up: float) -> tuple[float, float]:
    """Hip and knee flexion (degrees) that put the ankle at (forward, up) from the hip: two-link IK."""
    reach = min(math.hypot(forward, up), 0.9999 * (THIGH + SHIN))
    knee = math.pi - math.acos((THIGH**2 + SHIN**2 - reach**2) / (2 * THIGH * SHIN))
    # The knee folds back, so the thigh points ahead of the hip-to-ankle line.
    hip = math.atan2(forward, -up) + math.acos((THIGH**2 + reach**2 - SHIN**2) / (2 * THIGH * reach))
    return math.degrees(hip), math.degrees(knee)


def _pitched(point: tuple[float, float], degrees: float) -> tuple[float, float]:
    """A (forward, up) offset from the ankle, after the foot pitches toes-up by `degrees`."""
    forward, up = point
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return forward * c - up * s, forward * s + up * c


def _hermite(p0: float, p1: float, m0: float, m1: float, s: float) -> float:
    """Cubic Hermite from p0 to p1 with end tangents m0, m1, at s in [0, 1]."""
    return ((2 * s**3 - 3 * s**2 + 1) * p0 + (s**3 - 2 * s**2 + s) * m0
            + (3 * s**2 - 2 * s**3) * p1 + (s**3 - s**2) * m1)


WALK = Gait(
    name="walk",
    period=1.0,
    duty_factor=0.6,
    reach=0.25,
    stance_length=0.66,
    hip_height=Curve(((0.05, 0.92), (0.3, 0.95), (0.55, 0.92), (0.8, 0.95))),
    lift=0.08,
    foot_pitch=Curve(((0.0, 8.0), (0.12, 0.0), (0.38, 0.0), (0.6, -28.0), (0.7, -30.0), (0.8, -20.0), (0.9, 0.0))),
    shoulder=Curve(((0.0, 16.0), (0.5, -14.0))),
    elbow=Curve(((0.0, 25.0), (0.5, 12.0))),
    waist=_flat(4.0),
    neck=_flat(-4.0),
)

RUN = Gait(
    name="run",
    period=0.7,
    duty_factor=0.36,
    reach=0.28,
    stance_length=0.81,
    hip_height=Curve(((0.0, 0.9), (0.18, 0.875), (0.36, 0.9), (0.5, 0.9), (0.68, 0.875), (0.86, 0.9))),
    lift=0.25,
    foot_pitch=Curve((
        (0.0, 5.0), (0.1, 0.0), (0.2, 0.0), (0.36, -45.0), (0.5, -60.0), (0.62, -65.0), (0.72, -40.0), (0.82, -10.0),
        (0.92, 6.0),
    )),
    shoulder=Curve(((0.0, 38.0), (0.5, -28.0))),
    elbow=Curve(((0.0, 100.0), (0.5, 72.0))),
    waist=_flat(12.0),
    neck=_flat(-10.0),
)

# Standing still: both feet always down under the hips, knees and elbows softly bent.
IDLE = Gait(
    name="idle",
    period=1.0,
    duty_factor=1.0,
    reach=0.0,
    stance_length=0.0,
    hip_height=_flat(0.955),
    lift=0.0,
    foot_pitch=_flat(0.0),
    shoulder=_flat(2.0),
    elbow=_flat(10.0),
    waist=_flat(0.0),
    neck=_flat(0.0),
)

# A standing two-foot jump, as a loop that starts at the landing: absorb the
# landing, stand, crouch with the arms back, push off onto the toes swinging the
# arms up, fly with the knees tucked, land. A jump plays it once, from standing
# (JUMP_START) to standing again.
JUMP = Gait(
    name="jump",
    period=1.1,
    duty_factor=0.5,
    reach=0.0,
    stance_length=0.0,
    # The ready stance keeps the knees a little bent: a straight leg sits on the
    # edge of the IK's reach, where the knee angle jumps at the slightest change.
    hip_height=Curve((
        (0.0, 0.93), (0.06, 0.84), (0.13, 0.945), (0.16, 0.945), (0.2, 0.945), (0.23, 0.945), (0.36, 0.74), (0.5, 1.0),
    )),
    lift=0.28,
    foot_pitch=Curve(((0.0, 0.0), (0.16, 0.0), (0.2, 0.0), (0.36, 0.0), (0.5, -30.0), (0.65, -35.0), (0.88, -10.0))),
    shoulder=Curve(((0.0, 20.0), (0.16, 5.0), (0.2, 5.0), (0.33, -35.0), (0.52, 60.0), (0.7, 55.0), (0.9, 35.0))),
    elbow=Curve(((0.0, 25.0), (0.36, 15.0), (0.5, 35.0), (0.8, 40.0))),
    waist=Curve(((0.0, 10.0), (0.06, 20.0), (0.16, 0.0), (0.2, 0.0), (0.36, 30.0), (0.5, 5.0), (0.75, 0.0))),
    neck=Curve(((0.0, -5.0), (0.06, -10.0), (0.16, 0.0), (0.2, 0.0), (0.36, -20.0), (0.5, 0.0))),
    leg_offset=0.0,
)
JUMP_START = 0.18  # the standing moment of the jump's loop, where a jump begins and ends
