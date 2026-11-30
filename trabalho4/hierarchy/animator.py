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

from .gaits import IDLE, JUMP, JUMP_START, RUN, WALK, Gait
from .skeleton import HEEL, TOE, MatrixStack, build_biped, joint_frames, transform_point

GRAVITY = 9.81  # m/s^2
BLEND_TIME = 0.3  # seconds to cross-fade into a new gait
JUMP_BLEND_TIME = 0.12  # into a jump the cross-fade is quick, so its crouch is not lost in it
STRIDE_TIME = 0.6  # seconds for the steps to lengthen from in place to full, or shorten back
TURN_RATE = 360.0  # degrees per second the robot turns toward where it is steered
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
        self.stride = 1.0  # how far the steps reach: 1 full, 0 in place
        self._stride_target = 1.0
        self.pose = gait.pose(self.phase)
        self._from_pose = self.pose  # pose the cross-fade starts from
        self._blend = 1.0  # cross-fade progress, 1 = fully in the current gait
        self._takeoff: tuple[float, float] | None = None  # (phase, height) where the body left the ground
        self._target_heading: float | None = None  # where steering points the robot
        self._steered = gait  # the gait the controls ask for; a jump hands back to it
        self._jump_left = 0.0  # seconds until a jump under way has landed and stood up
        self._carry = 0.0  # m/s the body had when it jumped, given back to it in the air
        self._jump_waiting = False  # asked to jump between running steps: jump at the next foot-down
        self._blend_time = BLEND_TIME
        self._soles = self._soles_under_pelvis(self.pose)
        self.height = self._ground_height(self._soles)

    def set_gait(self, gait: Gait, blend_time: float = BLEND_TIME) -> None:
        """Switch to another gait, cross-fading from the current pose."""
        if gait is not self.gait:
            self.gait, self._from_pose, self._blend, self._blend_time = gait, self.pose, 0.0, blend_time
            if self._airborne():  # the landing pose changes: fly on from here toward it
                self._takeoff = (self.phase, self.height)

    def steer(self, heading: float | None, run: bool = False) -> None:
        """Walk -- or run -- toward a heading (degrees), turning there at TURN_RATE; None stops."""
        self._target_heading = heading
        if heading is None:  # shorten the steps to a standstill; stand once they are in place
            self._steered, self._stride_target = IDLE, 0.0
            return
        self._steered, self._stride_target = (RUN if run else WALK), 1.0
        if self.gait is IDLE:
            self.stride = 0.0  # set off from standing with steps in place, lengthening them
        if self.gait is not JUMP:  # a jump under way finishes first
            self.set_gait(self._steered)

    def jump(self) -> None:
        """Jump on both feet, then carry on as steered. Asked between running steps, at the next foot-down.

        The feet stay planted through the crouch, but the body flies at the
        speed it had when it jumped: on the run, that is a long jump.
        """
        if self.gait is JUMP:
            return
        if self._airborne() or self.gait.support_leg(self.phase) is None:
            self._jump_waiting = True  # a jump needs a foot on the ground to push off
            return
        self._jump_waiting = False
        self._carry = self.speed
        self.set_gait(JUMP, JUMP_BLEND_TIME)
        self.phase = JUMP_START
        self._jump_left = JUMP.period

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
        if dt <= 0.0:
            return  # no time passed: nothing moves, and the speed below would divide by zero
        if self._target_heading is not None:
            error = (self._target_heading - self.heading + 180.0) % 360.0 - 180.0  # the short way round
            self.turn(max(-TURN_RATE * dt, min(TURN_RATE * dt, error)))
        if not all(leg < self.gait.duty_factor for leg in self.gait.leg_phases(self.phase).values()):
            # Only while at most one foot is down: two planted feet would have to disagree.
            step = dt / STRIDE_TIME
            self.stride = max(self.stride - step, min(self.stride + step, self._stride_target))
        last_phase = self.phase
        self.phase = (self.phase + dt / self.gait.period) % 1.0
        self._blend = min(1.0, self._blend + dt / self._blend_time)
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
                if self.gait is JUMP:
                    self.speed = self._carry
            step = self.speed * dt
            self.height = self._flight_height()
        self._soles = soles
        heading = math.radians(self.heading)
        self.x += step * math.sin(heading)
        self.z += step * math.cos(heading)
        if self.gait is JUMP:
            self._jump_left -= dt
            if self._jump_left <= 0.0:
                self.stride = 0.0  # landed with the feet together
                self.set_gait(self._steered)
        elif self._steered is IDLE and self.stride == 0.0 and self.gait is not IDLE and not self._airborne():
            self.set_gait(IDLE)  # the steps have shortened to nothing: stand
        if self._jump_waiting:
            self.jump()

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
        target = self.gait.pose(phase, self.stride)
        weight = blend * blend * (3.0 - 2.0 * blend)  # smoothstep: ease in and out of the cross-fade
        return {joint: self._from_pose[joint] + (angle - self._from_pose[joint]) * weight for joint, angle in target.items()}

    def _airborne(self) -> bool:
        """In a flight that has not reached its landing yet."""
        if self._takeoff is None:
            return False
        takeoff_phase, _ = self._takeoff
        return (self.phase - takeoff_phase) % 1.0 < self.gait.next_strike(takeoff_phase) - takeoff_phase

    def _flight_height(self) -> float:
        """Pelvis height on the ballistic arc from the take-off to the next foot strike."""
        assert self._takeoff is not None  # only called mid-flight
        takeoff_phase, takeoff_height = self._takeoff
        landing = self.gait.next_strike(takeoff_phase)
        s = ((self.phase - takeoff_phase) % 1.0) / (landing - takeoff_phase)
        airtime = (landing - takeoff_phase) * self.gait.period
        blend_at_landing = min(1.0, self._blend + (landing - self.phase) * self.gait.period / self._blend_time)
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

