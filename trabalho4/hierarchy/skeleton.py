"""The biped's hierarchy and the matrix-stack traversal that poses it.

A skeleton is a tree of joints. Each joint sits at an offset in its parent's
frame and turns by its posed angle about its axis, carrying every part below it.
Posing the tree is the OpenGL matrix-stack traversal: push the parent's frame,
translate to the joint, rotate by its angle, visit the joint, recurse into the
children, pop. `traverse` does that against any stack with push/pop/translate/rotate
-- the GL view hands it glPushMatrix & co., `MatrixStack` is the pure-Python
twin used to measure where each joint ends up (tests, foot planting).

Frame: y up, the robot faces +z, its left is +x. Lengths in meters, angles in
degrees. Every animated joint turns about the lateral (x) axis, the sagittal
plane of walking.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

Vec3 = tuple[float, float, float]
Matrix = list[list[float]]

# The axis sign picks which way a positive angle goes.
FLEXES_FORWARD: Vec3 = (-1.0, 0.0, 0.0)  # a hanging part swings to +z; the foot tips its toes up
FLEXES_BACKWARD: Vec3 = (1.0, 0.0, 0.0)  # a hanging part swings to -z (knee); an upright one leans to +z

# Leg measurements; the gaits size their inverse kinematics by them. The heel
# and toe are the back and front edges of the sole, as (forward, up) from the
# ankle with the foot level.
THIGH = 0.45  # hip to knee
SHIN = 0.43  # knee to ankle
HEEL = (-0.07, -0.08)
TOE = (0.19, -0.08)
FOOT_WIDTH, FOOT_HEIGHT = 0.12, 0.07


@dataclass(frozen=True)
class Joint:
    """A joint and the rigid part it carries.

    `offset` places the joint in its parent's frame; the posed angle turns the
    part, and everything below it, about `axis`. The part is drawn as a box of
    `size` centered at `center` in the joint's own frame.
    """

    name: str
    offset: Vec3
    axis: Vec3 = FLEXES_FORWARD
    size: Vec3 = (0.0, 0.0, 0.0)
    center: Vec3 = (0.0, 0.0, 0.0)
    children: tuple[Joint, ...] = ()


def _leg(side: str, x: float) -> Joint:
    (heel_forward, sole_up), (toe_forward, _) = HEEL, TOE
    foot_size = (FOOT_WIDTH, FOOT_HEIGHT, toe_forward - heel_forward)
    foot_center = (0.0, sole_up + FOOT_HEIGHT / 2, (heel_forward + toe_forward) / 2)
    return Joint(f"{side}_hip", (x, -0.04, 0.0), FLEXES_FORWARD, (0.13, 0.44, 0.13), (0.0, -0.22, 0.0), (
        Joint(f"{side}_knee", (0.0, -THIGH, 0.0), FLEXES_BACKWARD, (0.11, 0.42, 0.11), (0.0, -0.21, 0.0), (
            Joint(f"{side}_ankle", (0.0, -SHIN, 0.0), FLEXES_FORWARD, foot_size, foot_center),
        )),
    ))


def _arm(side: str, x: float) -> Joint:
    return Joint(f"{side}_shoulder", (x, 0.44, 0.0), FLEXES_FORWARD, (0.10, 0.30, 0.10), (0.0, -0.14, 0.0), (
        Joint(f"{side}_elbow", (0.0, -0.30, 0.0), FLEXES_FORWARD, (0.09, 0.27, 0.09), (0.0, -0.13, 0.0), (
            Joint(f"{side}_wrist", (0.0, -0.27, 0.0), FLEXES_FORWARD, (0.08, 0.10, 0.06), (0.0, -0.05, 0.0)),
        )),
    ))


def build_biped() -> Joint:
    """The robot: a pelvis carrying two legs and a torso with a head and two arms."""
    return Joint("pelvis", (0.0, 0.0, 0.0), size=(0.32, 0.14, 0.20), center=(0.0, 0.03, 0.0), children=(
        Joint("waist", (0.0, 0.10, 0.0), FLEXES_BACKWARD, (0.40, 0.48, 0.22), (0.0, 0.26, 0.0), (
            Joint("neck", (0.0, 0.53, 0.0), FLEXES_BACKWARD, (0.22, 0.24, 0.24), (0.0, 0.14, 0.0), (
                # Not animated: a visor so the robot's front reads at a glance.
                Joint("visor", (0.0, 0.17, 0.12), size=(0.17, 0.05, 0.03), center=(0.0, 0.0, 0.01)),
            )),
            _arm("left", 0.26),
            _arm("right", -0.26),
        )),
        _leg("left", 0.11),
        _leg("right", -0.11),
    ))


def traverse(joint: Joint, pose: dict[str, float], stack, visit: Callable[[Joint], None]) -> None:
    """Depth-first traversal of the hierarchy, OpenGL matrix-stack style.

    Each joint pushes its parent's frame, moves to its own origin, turns by its
    posed angle, lets `visit` draw or record it in that frame, recurses and pops
    -- so a joint's motion carries its children and never leaks to its siblings.
    """
    stack.push()
    stack.translate(*joint.offset)
    stack.rotate(pose.get(joint.name, 0.0), *joint.axis)
    visit(joint)
    for child in joint.children:
        traverse(child, pose, stack, visit)
    stack.pop()


class MatrixStack:
    """Pure-Python twin of OpenGL's modelview stack: each call post-multiplies the top."""

    def __init__(self) -> None:
        self._stack: list[Matrix] = [_identity()]

    @property
    def top(self) -> Matrix:
        return self._stack[-1]

    def push(self) -> None:
        self._stack.append(self.top)  # safe to share: the top is replaced, never edited

    def pop(self) -> None:
        self._stack.pop()

    def translate(self, x: float, y: float, z: float) -> None:
        matrix = _identity()
        matrix[0][3], matrix[1][3], matrix[2][3] = x, y, z
        self._stack[-1] = _multiply(self.top, matrix)

    def rotate(self, degrees: float, x: float, y: float, z: float) -> None:
        """Right-hand rotation about the axis (x, y, z): glRotate's matrix."""
        length = math.sqrt(x * x + y * y + z * z)
        x, y, z = x / length, y / length, z / length
        c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
        t = 1.0 - c
        self._stack[-1] = _multiply(self.top, [
            [t * x * x + c, t * x * y - s * z, t * x * z + s * y, 0.0],
            [t * x * y + s * z, t * y * y + c, t * y * z - s * x, 0.0],
            [t * x * z - s * y, t * y * z + s * x, t * z * z + c, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ])


def joint_frames(root: Joint, pose: dict[str, float], stack: MatrixStack | None = None) -> dict[str, Matrix]:
    """Frame (joint-to-world matrix) of every joint for a pose: the renderer's traversal.

    `stack` may come with the root already placed in the world.
    """
    stack = stack or MatrixStack()
    frames: dict[str, Matrix] = {}
    traverse(root, pose, stack, lambda joint: frames.__setitem__(joint.name, stack.top))
    return frames


def joints(root: Joint):
    """Every joint of the tree, depth first."""
    yield root
    for child in root.children:
        yield from joints(child)



def transform_point(matrix: Matrix, point: Vec3) -> Vec3:
    """Map a point from a joint's frame to the world."""
    x, y, z = point
    world_x, world_y, world_z = (row[0] * x + row[1] * y + row[2] * z + row[3] for row in matrix[:3])
    return world_x, world_y, world_z


def _identity() -> Matrix:
    return [[1.0 if row == col else 0.0 for col in range(4)] for row in range(4)]


def _multiply(a: Matrix, b: Matrix) -> Matrix:
    return [[sum(a[row][k] * b[k][col] for k in range(4)) for col in range(4)] for row in range(4)]
