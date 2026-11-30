"""Motion-capture playback: stretches of a capture played as steerable gaits.

A clip is a stretch [start, end) of a BVH capture that travels along a line --
or stays put. Its root motion is split three ways: how far along that line
(given back as a speed, so the player can steer the character anywhere), how
far to the side of it and how high (kept, so the captured body still sways and
bobs). The captured body is turned so that line becomes the character's
forward. A looping clip has no seam: over its last few frames it blends into
the same moment one cycle earlier in the capture, which leads straight back
into its first frame. Blends -- between frames, across a seam, from one clip to
the next -- turn each joint along the shortest arc, however the captures happen
to write its angles.

`MocapAnimator` steers a captured character the way `Animator` steers the
procedural robot -- same `steer`, `jump`, `update` and `place` -- cross-fading
between clips when the gait changes (from whatever is on screen, even when the
controls change their mind in the middle of a fade), turning about the foot on
the ground, and -- like the robot -- flying forward at the speed of the run-up
when it jumps on the move. Standing, it jumps with a spin, and keeps facing
where it lands.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .bvh import Motion
from .rotation import blend_angles
from .skeleton import Joint, MatrixStack, Vec3, joint_frames, joints, transform_point

BLEND_TIME = 0.3  # seconds to cross-fade into a new clip
TURN_RATE = 360.0  # degrees per second the character turns toward where it is steered
SEAM_FRAMES = 8  # frames a looping clip spends blending its end into its start
STAYS_PUT = 0.3  # m: a clip that travels less faces where its hips face
OFF_THE_GROUND = 0.06  # m: a body whose lowest joint is higher is in the air (a planted toe joint sits 2-5 cm up)
FEET = ("LeftToeBase", "RightToeBase", "LeftFoot", "RightFoot")  # joints a turn can pivot on

Pose = dict[str, float]
Channels = list[tuple[list[str], list[Vec3]]]  # each captured joint: its links in the order they turn, their axes


@dataclass(frozen=True)
class Sample:
    pose: Pose  # joint angles, degrees
    lateral: float  # m to the character's left of its line of travel
    height: float  # m of the root above the floor
    speed: float  # m/s along the line of travel


@dataclass(frozen=True)
class _HeldPose:
    """The pose on screen, held still: what a fade starts from when a new one cuts it short."""

    shown: Sample
    facing: float

    def sample(self, time: float) -> Sample:
        return self.shown


class Clip:
    """A stretch of a capture, played as a gait: looped, or once."""

    def __init__(self, name: str, motion: Motion, start: int, end: int, loop: bool = True) -> None:
        self.name, self.loop = name, loop
        self.frame_time = motion.frame_time
        self.length = end - start  # frames
        self.duration = self.length * self.frame_time
        self._seam = min(SEAM_FRAMES, start, self.length // 2) if loop else 0
        first = start - self._seam
        decoded = [motion.pose(frame) for frame in range(first, min(end + 1, len(motion.frames)))]
        self._poses = [pose for _, pose in decoded]
        roots = [root for root, _ in decoded]
        origin, last = roots[self._seam], roots[min(self.length, len(roots) - 1 - self._seam) + self._seam]
        travel = (last[0] - origin[0], last[2] - origin[2])
        if math.hypot(*travel) >= STAYS_PUT:
            forward = travel
        else:
            forward = _hips_forward(motion, self._poses[self._seam])
        self.facing = math.degrees(math.atan2(forward[0], forward[1]))  # heading of the line of travel
        end_forward = _hips_forward(motion, self._poses[-1])  # where the hips face by the end
        self.turned = (math.degrees(math.atan2(*end_forward)) - self.facing + 180.0) % 360.0 - 180.0
        fx, fz = math.sin(math.radians(self.facing)), math.cos(math.radians(self.facing))
        self._along = [(x - origin[0]) * fx + (z - origin[2]) * fz for x, _, z in roots]
        self._lateral = [(x - origin[0]) * fz - (z - origin[2]) * fx for x, _, z in roots]  # left = up x forward
        self._height = [y for _, y, _ in roots]
        skeleton = motion.skeleton()
        self._channels = _channels(skeleton)
        self._airborne = [y + _lowest_joint(skeleton, pose) > OFF_THE_GROUND for (_, y, _), pose in zip(roots, self._poses)]

    def sample(self, time: float) -> Sample:
        """The clip at a time, between frames; a looping clip wraps around."""
        t = self._wrap(time)
        frame = self._seam + t / self.frame_time
        here = self._at(frame)
        seam_start = self.duration - self._seam * self.frame_time
        if self._seam and t > seam_start:
            weight = _smoothstep((t - seam_start) / (self._seam * self.frame_time))
            return _mix(here, self._at(frame - self.length), weight, self._channels)  # the same moment a cycle earlier
        return here

    def airborne(self, time: float) -> bool:
        """Whether the body is off the ground at a time: its lowest joint clear of the floor."""
        frame = self._seam + round(self._wrap(time) / self.frame_time)
        return self._airborne[min(frame, len(self._airborne) - 1)]

    def _wrap(self, time: float) -> float:
        """A time within the clip: wrapped around if it loops, held at the ends if not."""
        return time % self.duration if self.loop else min(max(time, 0.0), self.duration)

    def _at(self, frame: float) -> Sample:
        k = min(max(int(math.floor(frame)), 0), len(self._poses) - 2)
        a = min(max(frame - k, 0.0), 1.0)
        return Sample(
            pose=_blend_poses(self._poses[k], self._poses[k + 1], a, self._channels),
            lateral=self._lateral[k] + (self._lateral[k + 1] - self._lateral[k]) * a,
            height=self._height[k] + (self._height[k + 1] - self._height[k]) * a,
            speed=(self._along[k + 1] - self._along[k]) / self.frame_time,
        )


class MocapAnimator:
    """A captured character in the world: clips as gaits, steered and cross-faded."""

    def __init__(self, clips: dict[str, Clip], skeleton: Joint) -> None:
        self.skeleton = skeleton
        self._channels = _channels(skeleton)
        self.clips = clips
        self.gait = clips["idle"]
        self.x = self.z = 0.0  # m over the ground
        self.heading = 0.0  # degrees about +y; 0 faces +z
        self._time = 0.0
        self._fading: tuple[Clip | _HeldPose, float] | None = None  # what is fading out, and its time
        self._blend = 1.0
        self._target_heading: float | None = None
        self._steered = self.gait
        self._carry = 0.0  # m/s the run-up of a jump adds while in the air
        self._show(self.gait.sample(0.0), self.gait.facing)

    def steer(self, heading: float | None, run: bool = False) -> None:
        """Walk -- or run -- toward a heading (degrees); None stands still."""
        self._target_heading = heading
        name = "idle" if heading is None else "run" if run and "run" in self.clips else "walk"
        self._steered = self.clips[name]
        if self.gait.loop:  # a jump under way finishes first
            self._switch(self._steered)

    def jump(self) -> None:
        """Jump, then carry on as steered: standing, with a spin (if there is one); on the move, carried
        forward through the air by the run-up."""
        name = "spin" if self._steered.name == "idle" and "spin" in self.clips else "jump"
        if self.gait.loop and name in self.clips:  # not already jumping
            self._carry = self.speed
            self._switch(self.clips[name])

    def turn(self, degrees: float) -> None:
        """Turn the heading, pivoting on the foot joint on the ground (the lowest one); positive turns left."""
        feet = self._feet()
        self.heading = (self.heading + degrees) % 360.0
        if feet:
            planted = min(feet, key=lambda joint: feet[joint][1])
            moved = self._feet()[planted]
            self.x += feet[planted][0] - moved[0]
            self.z += feet[planted][2] - moved[2]

    def update(self, dt: float) -> None:
        """Advance the animation by dt seconds."""
        if self._target_heading is not None:
            error = (self._target_heading - self.heading + 180.0) % 360.0 - 180.0  # the short way round
            self.turn(max(-TURN_RATE * dt, min(TURN_RATE * dt, error)))
        self._time += dt
        self._blend = min(1.0, self._blend + dt / BLEND_TIME)
        sample, facing = self.gait.sample(self._time), self.gait.facing
        if self._fading and self._blend < 1.0:
            clip, time = self._fading
            self._fading = (clip, time + dt)
            weight = _smoothstep(self._blend)
            sample = _mix(clip.sample(time + dt), sample, weight, self._channels)
            facing = _lerp_angle(clip.facing, facing, weight)
        self._show(sample, facing)
        if not self.gait.loop and self.gait.airborne(self._time):
            self.speed += self._carry
        heading = math.radians(self.heading)
        self.x += self.speed * dt * math.sin(heading)
        self.z += self.speed * dt * math.cos(heading)
        if not self.gait.loop and self._time >= self.gait.duration:  # landed and stood up: on as steered,
            self._take_on_turn(self.gait.turned)  # facing where the jump left the body
            self._fade_from_screen(self._steered)

    def place(self, stack) -> None:
        """Put the captured body where the character is, on any matrix stack."""
        stack.translate(self.x, 0.0, self.z)
        stack.rotate(self.heading, 0.0, 1.0, 0.0)
        stack.translate(self._lateral, self.height, 0.0)
        stack.rotate(-self._facing, 0.0, 1.0, 0.0)  # the capture's line of travel becomes forward

    def _feet(self) -> dict[str, Vec3]:
        """Where the foot joints are in the world."""
        stack = MatrixStack()
        self.place(stack)
        frames = joint_frames(self.skeleton, self.pose, stack)
        return {joint: transform_point(frames[joint], (0.0, 0.0, 0.0)) for joint in FEET if joint in frames}

    def _switch(self, clip: Clip) -> None:
        """Fade into a clip from what is on screen -- with no snap, even in the middle of another fade."""
        if clip is self.gait:
            return
        if self._fading is None or self._blend >= 1.0:  # settled: the clip under way fades out, still playing
            self._fading, self.gait, self._time, self._blend = (self.gait, self._time), clip, 0.0, 0.0
        elif clip.loop and clip is self._fading[0]:  # back to a gait still fading out: pick it up where it is
            self._fading, self.gait, self._time = (self.gait, self._time), clip, self._fading[1]
            self._blend = 1.0 - self._blend
        else:  # on to a third clip
            self._fade_from_screen(clip)

    def _fade_from_screen(self, clip: Clip) -> None:
        """Fade into a clip from the pose on screen, held still."""
        held = _HeldPose(Sample(self.pose, self._lateral, self.height, self.speed), self._facing)
        self._fading, self.gait, self._time, self._blend = (held, 0.0), clip, 0.0, 0.0

    def _take_on_turn(self, degrees: float) -> None:
        """Turn heading and facing alike: the body stays exactly where it is, but the heading points where it faces."""
        before, after = math.radians(self.heading), math.radians(self.heading + degrees)
        self.x += self._lateral * (math.cos(before) - math.cos(after))  # the side offset swings with the heading
        self.z += self._lateral * (math.sin(after) - math.sin(before))
        self.heading = (self.heading + degrees) % 360.0
        self._facing += degrees

    def _show(self, sample: Sample, facing: float) -> None:
        self.pose, self.height, self.speed = sample.pose, sample.height, sample.speed
        self._lateral, self._facing = sample.lateral, facing


def _lowest_joint(skeleton: Joint, pose: Pose) -> float:
    """Height of the body's lowest joint relative to the root, in a pose."""
    return min(transform_point(frame, (0.0, 0.0, 0.0))[1] for frame in joint_frames(skeleton, pose).values())


def _hips_forward(motion: Motion, pose: Pose) -> tuple[float, float]:
    """Where the hips face, (x, z): forward is the hips' left-to-right line turned a quarter."""
    frames = joint_frames(motion.skeleton(), pose)
    if "LeftUpLeg" not in frames or "RightUpLeg" not in frames:
        return 0.0, 1.0
    left = transform_point(frames["LeftUpLeg"], (0.0, 0.0, 0.0))
    right = transform_point(frames["RightUpLeg"], (0.0, 0.0, 0.0))
    lx, lz = left[0] - right[0], left[2] - right[2]
    return -lz, lx  # left x up


def _channels(skeleton: Joint) -> Channels:
    """Each captured joint's rotation channels: its links, in the order they turn, and their axes."""
    grouped: dict[str, tuple[list[str], list[Vec3]]] = {}
    for link in joints(skeleton):
        links, axes = grouped.setdefault(link.name.split(":")[0], ([], []))
        links.append(link.name)
        axes.append(link.axis)
    return list(grouped.values())


def _blend_poses(p: Pose, q: Pose, weight: float, channels: Channels) -> Pose:
    """Blend two poses joint by joint, turning each along the shortest arc."""
    pose: Pose = {}
    for links, axes in channels:
        if len(links) == 3:  # a whole orientation
            pose.update(zip(links, blend_angles([p[link] for link in links], [q[link] for link in links], axes, weight)))
        else:
            pose.update((link, _lerp_angle(p[link], q[link], weight)) for link in links)
    return pose


def _mix(a: Sample, b: Sample, weight: float, channels: Channels) -> Sample:
    return Sample(
        pose=_blend_poses(a.pose, b.pose, weight, channels),
        lateral=a.lateral + (b.lateral - a.lateral) * weight,
        height=a.height + (b.height - a.height) * weight,
        speed=a.speed + (b.speed - a.speed) * weight,
    )


def _lerp_angle(a: float, b: float, weight: float) -> float:
    """Blend two angles (degrees) the short way round."""
    return a + ((b - a + 180.0) % 360.0 - 180.0) * weight


def _smoothstep(x: float) -> float:
    return x * x * (3.0 - 2.0 * x)
