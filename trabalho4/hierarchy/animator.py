"""The animator: moves the biped through the world on its gaits.

Each update advances the stride clock, poses the joints from the gait --
cross-fading from the old pose for a moment after a gait change -- and places
the body by its feet:

- the point of the feet on the ground (the support foot's heel or toe in a
  steady gait) stays planted while the body travels over it: the body moves by
  exactly as much as that point slid back under the pelvis, so the feet never
  skate -- not even mid-blend, when it can be the other foot -- and turning
  pivots the body on it;
- the lowest point of the feet rests on the ground (y = 0);
- in a run's flight phases the body coasts at its take-off speed on a ballistic
  arc that lands the next foot exactly as it strikes.
"""

from __future__ import annotations

import math

from .gaits import IDLE, Gait
from .skeleton import HEEL, TOE, MatrixStack, build_biped, joint_frames, transform_point

GRAVITY = 9.81  # m/s^2
BLEND_TIME = 0.3  # seconds to cross-fade into a new gait
ANKLES = {"left": "left_ankle", "right": "right_ankle"}
SOLE = [(0.0, up, forward) for forward, up in (HEEL, TOE)]  # heel and toe in the ankle's frame

Pose = dict[str, float]
Soles = dict[str, list[tuple[float, float, float]]]  # heel and toe of each foot


class Animator:
    """The biped's state in the world: gait, stride phase, pose and placement."""

    def __init__(self, gait: Gait = IDLE) -> None:
        self.skeleton = build_biped()
        self.gait = gait
        self.phase = 0.0
        self.x = self.z = 0.0  # pelvis over the ground, meters
        self.heading = 0.0  # degrees about +y; 0 faces +z
        self.speed = 0.0  # m/s along the heading
        self.pose = gait.pose(self.phase)
        self._from_pose = self.pose  # pose the cross-fade starts from
        self._blend = 1.0  # cross-fade progress, 1 = fully in the current gait
        self._takeoff: tuple[float, float] | None = None  # (phase, height) where the body left the ground
        self._soles = self._soles_under_pelvis(self.pose)
        self.height = self._ground_height(self._soles)

    def set_gait(self, gait: Gait) -> None:
        """Switch to another gait, cross-fading from the current pose."""
        if gait is not self.gait:
            self.gait, self._from_pose, self._blend = gait, self.pose, 0.0
            if self._airborne():  # the landing pose changes: fly on from here toward it
                self._takeoff = (self.phase, self.height)

    def turn(self, degrees: float) -> None:
        """Turn the heading, pivoting on the point of the feet on the ground; positive turns left."""
        side, corner = _lowest(self._soles)
        before_x, _, before_z = self.sole_points()[side][corner]
        self.heading = (self.heading + degrees) % 360.0
        after_x, _, after_z = self.sole_points()[side][corner]
        self.x += before_x - after_x
        self.z += before_z - after_z

    def update(self, dt: float) -> None:
        """Advance the animation by dt seconds."""
        last_phase = self.phase
        self.phase = (self.phase + dt / self.gait.period) % 1.0
        self._blend = min(1.0, self._blend + dt / BLEND_TIME)
        self.pose = self._pose_at(self.phase, self._blend)
        soles = self._soles_under_pelvis(self.pose)
        if self.gait.support_leg(self.phase) and not self._airborne():
            # Plant whatever point is on the ground: the support foot in a steady gait,
            # but mid-blend it can be the other foot.
            side, corner = _lowest(soles)
            step = self._soles[side][corner][2] - soles[side][corner][2]
            self.speed = step / dt
            self.height = self._ground_height(soles)
            self._takeoff = None
        else:  # a flight, once started, lands on schedule even if the gait changed meanwhile
            if not self._airborne():
                self._takeoff = (last_phase, self.height)
            step = self.speed * dt
            self.height = self._flight_height()
        self._soles = soles
        heading = math.radians(self.heading)
        self.x += step * math.sin(heading)
        self.z += step * math.cos(heading)

    def place(self, stack) -> None:
        """Put the pelvis where the body is, on any matrix stack (OpenGL's or MatrixStack)."""
        stack.translate(self.x, self.height, self.z)
        stack.rotate(self.heading, 0.0, 1.0, 0.0)

    def sole_points(self) -> Soles:
        """Heel and toe of each foot in the world."""
        stack = MatrixStack()
        self.place(stack)
        return self._foot_soles(self.pose, stack)

    def _pose_at(self, phase: float, blend: float) -> Pose:
        target = self.gait.pose(phase)
        weight = blend * blend * (3.0 - 2.0 * blend)  # smoothstep: ease in and out of the cross-fade
        return {joint: self._from_pose[joint] + (angle - self._from_pose[joint]) * weight for joint, angle in target.items()}

    def _airborne(self) -> bool:
        """In a flight that has not reached its landing yet."""
        if self._takeoff is None:
            return False
        takeoff_phase, _ = self._takeoff
        return (self.phase - takeoff_phase) % 1.0 < _landing(takeoff_phase) - takeoff_phase

    def _flight_height(self) -> float:
        """Pelvis height on the ballistic arc from the take-off to the next foot strike."""
        assert self._takeoff is not None  # only called mid-flight
        takeoff_phase, takeoff_height = self._takeoff
        landing = _landing(takeoff_phase)
        s = ((self.phase - takeoff_phase) % 1.0) / (landing - takeoff_phase)
        airtime = (landing - takeoff_phase) * self.gait.period
        blend_at_landing = min(1.0, self._blend + (landing - self.phase) * self.gait.period / BLEND_TIME)
        touchdown = self._ground_height(self._soles_under_pelvis(self._pose_at(landing, blend_at_landing)))
        return takeoff_height + (touchdown - takeoff_height) * s + 0.5 * GRAVITY * airtime**2 * s * (1.0 - s)

    def _soles_under_pelvis(self, pose: Pose) -> Soles:
        return self._foot_soles(pose, MatrixStack())

    def _foot_soles(self, pose: Pose, stack: MatrixStack) -> Soles:
        frames = joint_frames(self.skeleton, pose, stack)
        return {side: [transform_point(frames[ankle], point) for point in SOLE] for side, ankle in ANKLES.items()}

    @staticmethod
    def _ground_height(soles: Soles) -> float:
        """Pelvis height that sets the lowest point of the feet on the ground."""
        return -min(point[1] for foot in soles.values() for point in foot)


def _lowest(soles: Soles) -> tuple[str, int]:
    """Which foot and which of its heel or toe sits lowest: the point on the ground."""
    return min(((side, corner) for side in soles for corner in range(len(SOLE))), key=lambda key: soles[key[0]][key[1]][1])


def _landing(takeoff_phase: float) -> float:
    """Phase of the first foot strike after a take-off: each foot strikes as its half-stride begins."""
    return 0.5 if takeoff_phase < 0.5 else 1.0
