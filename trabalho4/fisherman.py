"""The fisherman: the character modeled in Blender, moved by the class's motion captures.

The gaits are stretches of one performer's captures (INE 5420, 2018.1), so
they share one skeleton -- the one the model was built around. The looping
stretches were picked where the motion is steady and straight; each one ends
on the frame whose pose best matches its first (by RMS joint-angle difference):
two strides for the walk, one for the run (the captures run straight for a
stride and a half at most). The captures have two standing jumps as high as
each other: one spins a full turn in the air, the other goes straight up.
Standing, he spins. On the move he jumps straight up, carried forward through
the air by the run-up as the robot is: the running jumps in the captures fall
short of the tunas up high.
"""

from __future__ import annotations

from pathlib import Path

from .hierarchy.bvh import load_bvh
from .hierarchy.mocap import Clip, MocapAnimator
from .hierarchy.parts import Face, load_parts

ASSETS = Path(__file__).parent / "assets"

# gait: (capture, first frame, end frame, loops)
CLIPS = {
    "idle": ("idle.bvh", 90, 153, True),  # Joao_Cycle_Idle: 2.5 s of standing
    "walk": ("walk.bvh", 70, 125, True),  # Joao_Cycle_WalkInit: two strides at 1.5 m/s
    "run": ("run.bvh", 123, 143, True),  # Joao_Cycle_Walk_Turn001: one stride at 3.3 m/s
    "jump": ("jump.bvh", 310, 344, False),  # Joao_Jump: crouch, straight up (hips 0.69 -> 1.38 m), land
    "spin": ("jump.bvh", 352, 400, False),  # Joao_Jump: crouch, a full turn in the air, land a quarter round
}


def load_fisherman() -> tuple[MocapAnimator, dict[str, list[Face]]]:
    """The steerable fisherman and his mesh parts, one list of faces per joint."""
    captures = {name: load_bvh((ASSETS / "mocap" / file).read_text()) for name, (file, *_) in CLIPS.items()}
    clips = {name: Clip(name, captures[name], start, end, loop) for name, (_, start, end, loop) in CLIPS.items()}
    parts = load_parts((ASSETS / "fisherman.obj").read_text(), (ASSETS / "fisherman.mtl").read_text(), str(ASSETS))
    return MocapAnimator(clips, captures["walk"].skeleton()), parts
