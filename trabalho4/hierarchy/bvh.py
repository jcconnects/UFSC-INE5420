"""Motion capture in BVH: the hierarchy of joints and the frames that move it.

A BVH file has two parts. HIERARCHY nests the joints: each has an OFFSET from
its parent and a list of CHANNELS -- positions and rotations, in the order
their values come in every frame and, for rotations, the order they apply in.
MOTION lists the frames. A joint with position channels takes them as its
translation instead of its OFFSET: at the root, that is its place in the room;
below it (Blender writes them on bones not connected to their parent) they
repeat the OFFSET, so the OFFSET is used.

To be posed by the same matrix-stack traversal as the procedural robot, each
BVH joint becomes a chain of one-axis joints, one per rotation channel in
channel order, so `traverse` applies them one after another exactly as the
channels say. The last link carries the joint's own name and its children.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace

from .skeleton import Joint, Vec3

CENTIMETERS = 0.01  # the class captures are in centimeters; the robot's world is in meters
AXES = {"Xrotation": (1.0, 0.0, 0.0), "Yrotation": (0.0, 1.0, 0.0), "Zrotation": (0.0, 0.0, 1.0)}


@dataclass(frozen=True)
class BvhJoint:
    name: str
    offset: Vec3
    channels: tuple[str, ...]
    children: tuple[BvhJoint, ...]

    @property
    def rotations(self) -> list[str]:
        return [channel for channel in self.channels if channel in AXES]

    def links(self) -> list[str]:
        """Names of the one-axis joints this joint becomes; the last one is the joint itself."""
        rotations = self.rotations
        return [f"{self.name}:{channel[0]}" for channel in rotations[:-1]] + [self.name]


class Motion:
    """A loaded BVH: the joint hierarchy and its frames of channel values."""

    def __init__(self, root: BvhJoint, frame_time: float, frames: list[list[float]]) -> None:
        self.root = root
        self.frame_time = frame_time
        self.frames = frames
        self._joints = list(_depth_first(root))

    @property
    def joint_names(self) -> list[str]:
        return [joint.name for joint in self._joints]

    def skeleton(self) -> Joint:
        """The hierarchy as one-axis joints, in meters, ready for the matrix-stack traversal.

        The root sits at the origin: where it is in the room comes from `pose`.
        """
        return replace(_chain(self.root), offset=(0.0, 0.0, 0.0))

    def pose(self, frame: int) -> tuple[Vec3, dict[str, float]]:
        """The root's position (meters) and every joint angle (degrees) at a frame."""
        values = iter(self.frames[frame])
        root: Vec3 = (0.0, 0.0, 0.0)
        pose: dict[str, float] = {}
        for joint in self._joints:
            position: list[float] = []
            angles: list[float] = []
            for channel in joint.channels:
                (angles if channel in AXES else position).append(next(values))
            if joint is self.root and len(position) == 3:
                root = (position[0] * CENTIMETERS, position[1] * CENTIMETERS, position[2] * CENTIMETERS)
            pose.update(zip(joint.links(), angles))
        return root, pose


def load_bvh(text: str) -> Motion:
    """Read a BVH file's text."""
    hierarchy, _, motion = text.partition("MOTION")
    tokens = iter(hierarchy.split())
    _expect(tokens, "HIERARCHY")
    _expect(tokens, "ROOT")
    root = _parse_joint(tokens)
    lines = motion.strip().splitlines()
    frame_count = int(lines[0].split(":")[1])
    frame_time = float(lines[1].split(":")[1])
    frames = [[float(value) for value in line.split()] for line in lines[2:2 + frame_count]]
    return Motion(root, frame_time, frames)


def _parse_joint(tokens: Iterator[str]) -> BvhJoint:
    name = next(tokens).split(":")[-1]  # drop the capture's namespace, e.g. "Joao:Solving:"
    _expect(tokens, "{")
    _expect(tokens, "OFFSET")
    offset = (float(next(tokens)), float(next(tokens)), float(next(tokens)))
    _expect(tokens, "CHANNELS")
    channels = tuple(next(tokens) for _ in range(int(next(tokens))))
    children = []
    while (token := next(tokens)) != "}":
        if token == "JOINT":
            children.append(_parse_joint(tokens))
        elif token == "End":  # End Site: the tip of a bone, with no channels of its own
            while next(tokens) != "}":
                pass
        else:
            raise ValueError(f"unexpected {token!r} in joint {name}")
    return BvhJoint(name, offset, channels, tuple(children))


def _expect(tokens: Iterator[str], word: str) -> None:
    token = next(tokens)
    if token != word:
        raise ValueError(f"expected {word!r}, found {token!r}")


def _depth_first(joint: BvhJoint) -> Iterator[BvhJoint]:
    """Joints in file order: the order their channels take in each frame."""
    yield joint
    for child in joint.children:
        yield from _depth_first(child)


def _chain(joint: BvhJoint) -> Joint:
    """One BVH joint as a chain of one-axis joints, carrying the converted children at its end."""
    names, rotations = joint.links(), joint.rotations
    link = Joint(names[-1], (0.0, 0.0, 0.0), AXES[rotations[-1]], children=tuple(_chain(child) for child in joint.children))
    for name, channel in zip(reversed(names[:-1]), reversed(rotations[:-1])):
        link = Joint(name, (0.0, 0.0, 0.0), AXES[channel], children=(link,))
    offset = (joint.offset[0] * CENTIMETERS, joint.offset[1] * CENTIMETERS, joint.offset[2] * CENTIMETERS)
    return replace(link, offset=offset)
