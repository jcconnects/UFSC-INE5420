"""An Azorean fishing village around the plaza where the game is played.

The plaza is paved in calcada portuguesa -- waves of black basalt on white
limestone, a compass rose in the middle -- and opens on the quay, where the
fishing boats ride at their moorings. Low walls of black basalt, with blue
hydrangeas behind them, close its other three sides; beyond stand whitewashed
houses with black basalt corners, the church, a windmill on a hill, cedar
groves and stone-walled pastures; across the sea, the cone of Pico.

Everything is modeled the way the characters are: unit solids placed with the
matrix stack, parts hung on parts -- a house is walls, corner stones, windows
and a roof; the windmill's sails hang on its cap; a gull's wingtips hang on
its wings. The still scenery is recorded once into display lists; each frame
only moves what lives: the sea, the boats, the sails and the gulls.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from functools import partial

from OpenGL.GL import (
    GL_DEPTH_TEST,
    GL_FOG,
    GL_LIGHTING,
    GL_LINES,
    GL_MODELVIEW,
    GL_QUAD_STRIP,
    GL_TEXTURE,
    glBegin,
    glCallList,
    glColor3f,
    glDepthMask,
    glDisable,
    glEnable,
    glEnd,
    glLineWidth,
    glLoadIdentity,
    glMatrixMode,
    glVertex3f,
)
from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF

from .game import COURTYARD
from .gl_shapes import (
    Color,
    Solids,
    Vec3,
    bake,
    bare,
    compile_list,
    paint,
    place,
    polygon,
    pop,
    push,
    quad,
    rotate,
    scale,
    textured,
    textured_box,
    textured_quad,
    translate,
    upload_texture,
)

# Palette
LIMESTONE = (0.93, 0.92, 0.87)  # the white of the calcada
BASALT = (0.17, 0.17, 0.18)  # black volcanic stone
WHITEWASH = (0.96, 0.95, 0.92)
IRON = (0.12, 0.13, 0.14)
WOOD = (0.42, 0.27, 0.15)
ROOF = (0.72, 0.36, 0.22)
GLASS = (0.16, 0.22, 0.3)
LEAVES = (0.18, 0.38, 0.17)
CEDAR = (0.12, 0.27, 0.15)
BARK = (0.33, 0.22, 0.13)
HILL = (0.3, 0.5, 0.22)
QUAY_STONE = (0.66, 0.65, 0.62)
GULL_WHITE, GULL_GREY, BEAK = (0.97, 0.97, 0.97), (0.72, 0.74, 0.78), (0.95, 0.75, 0.15)
HORIZON, ZENITH = (0.8, 0.87, 0.93), (0.36, 0.56, 0.86)
HYDRANGEAS = ((0.36, 0.5, 0.92), (0.5, 0.62, 0.95), (0.6, 0.55, 0.9), (0.42, 0.42, 0.85), (0.86, 0.56, 0.78), (0.92, 0.92, 0.97))
TRIMS = ((0.13, 0.42, 0.3), (0.15, 0.3, 0.62), (0.62, 0.16, 0.13), (0.82, 0.6, 0.18), (0.2, 0.5, 0.6))

# Layout, in meters: the plaza is the game's courtyard, the sea lies past its -z edge.
PLAZA = COURTYARD  # half the plaza's side
SEA_LEVEL = -1.1
QUAY_DEPTH = 0.5  # the quay's stone edge, from the plaza to the water
STREET = 4.5  # width of the streets around the plaza
VILLAGE_X, VILLAGE_Z = 36.0, 42.0  # the cobbled village: |x| < VILLAGE_X, z < VILLAGE_Z
FAR = 2500.0  # how far the land and the sea reach: past the fog, so the horizon melts into the sky
WALL_HEIGHT = 0.9  # the plaza's dry-stone walls: low, for the camera to see over

# Textures: (pixels, meters one copy covers)
CALCADA_SIZE = 2048
COBBLE_SIZE, COBBLE_METERS = 256, 2.0
GRASS_SIZE, GRASS_METERS = 256, 3.0
WATER_SIZE, WATER_METERS = 512, 14.0
BASALT_SIZE, BASALT_METERS = 256, 1.6
TILE_SIZE, TILE_METERS = 128, 1.0


@dataclass(frozen=True)
class House:
    """A whitewashed house: where its front's middle is, which way it faces, and how it looks."""

    x: float
    z: float
    turn: float  # degrees; 0 faces +z
    width: float
    storeys: int
    trim: Color
    wall: Color = WHITEWASH
    depth: float = 6.0


@dataclass(frozen=True)
class Boat:
    x: float
    z: float
    heading: float  # degrees; 0 points the bow at +z
    length: float
    hull: int  # index of the hull colors
    rig: str  # "open", "mast" or "cabin"
    bollard: float  # x of the bollard its stern is moored to


HULL_COLORS = (  # (gunwale stripe, sides, bottom, inside)
    ((0.96, 0.96, 0.94), (0.12, 0.3, 0.66), (0.55, 0.12, 0.1), (0.85, 0.7, 0.4)),
    ((0.95, 0.8, 0.18), (0.72, 0.15, 0.12), (0.2, 0.22, 0.25), (0.6, 0.78, 0.9)),
    ((0.14, 0.34, 0.7), (0.93, 0.74, 0.17), (0.55, 0.12, 0.1), (0.95, 0.95, 0.92)),
    ((0.96, 0.96, 0.94), (0.15, 0.5, 0.36), (0.55, 0.12, 0.1), (0.85, 0.7, 0.4)),
)
BOATS = (
    Boat(-8.0, -16.8, 180.0, 6.4, 0, "mast", -7.0),
    Boat(-2.0, -17.0, 184.0, 5.6, 1, "open", 0.0),
    Boat(4.5, -17.6, 177.0, 7.6, 3, "cabin", 7.0),
    Boat(10.5, -16.8, 181.0, 5.8, 2, "open", 14.0),
)
BOLLARDS = (-29.0, -21.0, -14.0, -7.0, 0.0, 7.0, 14.0, 21.0, 29.0)
# Unit hull, beam 1 x length 1 x depth 1: (z, half beam, keel, gunwale height) along its length.
HULL_STATIONS = (
    (-0.5, 0.4, -0.78, 0.06),
    (-0.34, 0.47, -0.94, 0.02),
    (-0.14, 0.5, -1.0, 0.0),
    (0.1, 0.49, -1.0, 0.02),
    (0.28, 0.42, -0.92, 0.07),
    (0.42, 0.24, -0.72, 0.15),
    (0.5, 0.0, -0.42, 0.25),
)
GULLS = ((13.0, 10.0, 0.32, 0.0), (9.0, 12.5, -0.27, 2.1), (16.0, 8.5, 0.22, 4.0))  # (radius, height, rad/s, phase)


class Harbor:
    """The village: textures and display lists made once, drawn every frame."""

    def __init__(self) -> None:
        self.solids: Solids | None = None
        self._lists: dict[str, int] = {}
        self._hulls: list[int] = []
        self._textures: dict[str, int] = {}

    def initialize(self) -> None:
        """Paint the textures and record the scenery (needs the OpenGL context current)."""
        self.solids = Solids.compile()
        self._textures = {
            "calcada": upload_texture(_paint_calcada()),
            "cobbles": upload_texture(_paint_cobbles()),
            "grass": upload_texture(_paint_grass()),
            "water": upload_texture(_paint_water()),
            "basalt": upload_texture(_paint_basalt()),
            "tiles": upload_texture(_paint_roof_tiles()),
        }
        self._hulls = [compile_list(partial(_draw_hull, *colors)) for colors in HULL_COLORS]
        self._lists = {"sail": compile_list(self._windmill_sail), "net": compile_list(_draw_net)}  # parts first
        self._lists |= {
            "sky": compile_list(_draw_sky_dome),
            "ground": compile_list(self._ground),
            "sea": compile_list(self._sea),
            "still": compile_list(partial(bake, self._still)),
        }
        with bare():
            self._lists["casters"] = compile_list(partial(bake, self._casters))

    # -- drawing, every frame --------------------------------------------------------------

    def draw_sky(self, eye: Vec3) -> None:
        """The sky dome around the eye: behind everything, untouched by fog or light."""
        glDisable(GL_DEPTH_TEST)
        glDisable(GL_LIGHTING)
        glDisable(GL_FOG)
        glDepthMask(False)
        push()
        translate(*eye)
        scale(700.0, 700.0, 700.0)
        glCallList(self._lists["sky"])
        pop()
        glDepthMask(True)
        glEnable(GL_FOG)
        glEnable(GL_LIGHTING)
        glEnable(GL_DEPTH_TEST)

    def draw_ground(self) -> None:
        """The land the shadows fall on: the plaza, the streets, the fields."""
        glCallList(self._lists["ground"])

    def draw_shadow_casters(self) -> None:
        """What stands on the land, bare: the caller flattens it into a shadow."""
        glCallList(self._lists["casters"])

    def draw_scenery(self, seconds: float) -> None:
        """Everything else: the still scenery, then what moves -- the sea, the boats, the sails, the gulls."""
        glMatrixMode(GL_TEXTURE)  # the waves drift
        glLoadIdentity()
        translate(0.011 * seconds, 0.017 * seconds, 0.0)
        glMatrixMode(GL_MODELVIEW)
        glCallList(self._lists["sea"])
        glMatrixMode(GL_TEXTURE)
        glLoadIdentity()
        glMatrixMode(GL_MODELVIEW)
        glCallList(self._lists["still"])
        glCallList(self._lists["net"])  # hung on its poles among the fishing gear
        for index, boat in enumerate(BOATS):
            self._boat(boat, seconds + 1.7 * index)
        self._windmill_sails(seconds)
        for gull in GULLS:
            self._gull(seconds, *gull)

    # -- the land ---------------------------------------------------------------------------

    def _ground(self) -> None:
        up = (0.0, 1.0, 0.0)
        with textured(self._textures["calcada"]):  # one painting covers the whole plaza
            textured_quad(_rect(-PLAZA, -PLAZA, PLAZA, PLAZA, 0.0), up, ((0, 0), (0, 1), (1, 1), (1, 0)))
        with textured(self._textures["cobbles"]):
            for rect in (
                (-VILLAGE_X, -PLAZA, -PLAZA, VILLAGE_Z),
                (PLAZA, -PLAZA, VILLAGE_X, VILLAGE_Z),
                (-PLAZA, PLAZA, PLAZA, VILLAGE_Z),
            ):
                _tiled_rect(*rect, 0.0, COBBLE_METERS)
        with textured(self._textures["grass"]):
            for rect in (
                (-FAR, -PLAZA, -VILLAGE_X, FAR),
                (VILLAGE_X, -PLAZA, FAR, FAR),
                (-VILLAGE_X, VILLAGE_Z, VILLAGE_X, FAR),
            ):
                _tiled_rect(*rect, 0.0, GRASS_METERS)

    def _sea(self) -> None:
        with textured(self._textures["water"]):
            _tiled_rect(-FAR, -FAR, FAR, -PLAZA - QUAY_DEPTH, SEA_LEVEL, WATER_METERS)

    def _still(self) -> None:
        """The scenery that never moves."""
        self._casters()
        s = self.solids
        assert s is not None
        # The quay: a basalt wall dropping into the sea, along the whole coast.
        textured_box((0.0, SEA_LEVEL / 2 - 0.5, -PLAZA - QUAY_DEPTH / 2), (2 * FAR, -SEA_LEVEL + 1.0, QUAY_DEPTH), self._textures["basalt"], BASALT_METERS)
        rng = random.Random(3)
        for side in (-1.0, 1.0):  # boulders along the shore past the village
            for i in range(60):
                x = side * (VILLAGE_X + 2.0 + i * 3.1 + rng.uniform(0, 1.5))
                place(s.ball, (x, SEA_LEVEL + 0.2, -PLAZA - QUAY_DEPTH - rng.uniform(0.3, 1.6)), (rng.uniform(0.8, 1.8), rng.uniform(0.6, 1.2), rng.uniform(0.8, 1.6)), BASALT, turn=rng.uniform(0, 180))
        push()  # an old rowboat upside down on its trestles
        translate(-16.0, 0.95, -8.2)
        rotate(180.0, 0.0, 0.0, 1.0)
        scale(1.5, 0.6, 4.2)
        _draw_hull(*HULL_COLORS[0])
        pop()
        self._breakwater()
        self._lighthouse((24.0, 0.4, -49.0))
        self._windmill_tower()
        # Pico across the channel, with clouds about its shoulders, and hills inland.
        place(s.cone, (-260.0, SEA_LEVEL - 4.0, -840.0), (290.0, 205.0, 290.0), (0.26, 0.31, 0.3))
        place(s.cone, (-260.0, SEA_LEVEL + 188.0, -840.0), (19.0, 24.0, 19.0), (0.22, 0.24, 0.26))
        rng = random.Random(11)
        for cx, cy, cz, spread in ((-200.0, 150.0, -780.0, 50.0), (-330.0, 130.0, -800.0, 45.0), (80.0, 85.0, -420.0, 35.0), (-30.0, 85.0, 230.0, 35.0), (170.0, 75.0, 140.0, 30.0)):
            for _ in range(7):
                place(s.sphere, (cx + rng.uniform(-spread, spread), cy + rng.uniform(-4, 6), cz + rng.uniform(-spread / 2, spread / 2)), (rng.uniform(12, 22), rng.uniform(6, 10), rng.uniform(10, 18)), (0.98, 0.98, 0.99))
        for x, z, rx, height, rz in ((-90.0, 140.0, 80.0, 26.0, 60.0), (40.0, 170.0, 110.0, 34.0, 70.0), (160.0, 60.0, 70.0, 22.0, 90.0), (-170.0, 40.0, 70.0, 30.0, 80.0)):
            place(s.sphere, (x, -height * 0.4, z), (rx, height, rz), HILL)

    def _casters(self) -> None:
        """What stands on the land, and so casts a shadow on it."""
        s = self.solids
        assert s is not None
        self._plaza_walls()
        self._hydrangeas()
        self._quay_edge()
        for house in _houses():
            self._house(house)
        self._church((0.0, 0.0, 20.0))
        for x, z in ((-PLAZA - 0.25, PLAZA + 0.25), (PLAZA + 0.25, PLAZA + 0.25), (-PLAZA - 0.25, -PLAZA - 0.25), (PLAZA + 0.25, -PLAZA - 0.25)):
            self._lamp((x, WALL_HEIGHT if z > 0 else 0.15, z))
        self._fishing_gear()
        self._fields()
        rng = random.Random(5)
        for cx, cz, count in ((-62.0, 30.0, 9), (-20.0, 95.0, 12), (70.0, 80.0, 10), (95.0, 10.0, 7)):
            for _ in range(count):
                self._cedar((cx + rng.uniform(-14, 14), 0.0, cz + rng.uniform(-10, 10)), rng.uniform(0.8, 1.3))
        for x, z, turn in ((44.0, -4.0, 30.0), (49.0, 3.0, 200.0), (-46.0, -2.0, 120.0), (-52.0, 6.0, 300.0)):
            self._cow((x, 0.0, z), turn)

    def _plaza_walls(self) -> None:
        """Dry-stone walls of black basalt on three sides, a gate on the church's side."""
        s, basalt = self.solids, self._textures["basalt"]
        assert s is not None
        half = WALL_HEIGHT / 2
        for side in (-1.0, 1.0):
            textured_box((side * (PLAZA + 0.25), half, 0.25), (0.5, WALL_HEIGHT, 2 * PLAZA + 0.5), basalt, BASALT_METERS)
            textured_box((side * (PLAZA + 2.8) / 2, half, PLAZA + 0.25), (PLAZA - 2.3 + 0.5, WALL_HEIGHT, 0.5), basalt, BASALT_METERS)
            # gate pillars: whitewashed, capped and crowned with a basalt ball
            place(s.cube, (side * 1.95, 0.85, PLAZA + 0.25), (0.7, 1.7, 0.7), WHITEWASH)
            place(s.cube, (side * 1.95, 1.77, PLAZA + 0.25), (0.82, 0.14, 0.82), BASALT)
            place(s.sphere, (side * 1.95, 2.02, PLAZA + 0.25), (0.2, 0.2, 0.2), BASALT)
        for i in range(21):  # the iron gate, shut
            place(s.cube, (-1.5 + i * 0.15, 0.7, PLAZA + 0.25), (0.035, 1.3, 0.035), IRON)
        for y in (0.2, 1.2):
            place(s.cube, (0.0, y, PLAZA + 0.25), (3.2, 0.06, 0.05), IRON)

    def _hydrangeas(self) -> None:
        """Blue hydrangea hedges behind the walls -- the flower of the islands."""
        s = self.solids
        assert s is not None
        rng = random.Random(9)
        spots = [(side * (PLAZA + 1.1), -PLAZA + 0.9 + i * 1.15) for side in (-1.0, 1.0) for i in range(21)]
        spots += [(-PLAZA + 0.6 + i * 1.15, PLAZA + 1.1) for i in range(21) if abs(-PLAZA + 0.6 + i * 1.15) > 3.0]
        for x, z in spots:
            place(s.sphere, (x, 0.5, z), (0.6, 0.55, 0.6), LEAVES)
            for _ in range(4):
                place(s.ball, (x + rng.uniform(-0.35, 0.35), rng.uniform(0.75, 1.05), z + rng.uniform(-0.35, 0.35)), (0.24, 0.21, 0.24), rng.choice(HYDRANGEAS))

    def _quay_edge(self) -> None:
        """The quay's edge: a curb of pale stone, bollards for the mooring lines."""
        s = self.solids
        assert s is not None
        place(s.cube, (0.0, 0.075, -PLAZA - QUAY_DEPTH / 2), (2 * VILLAGE_X, 0.15, QUAY_DEPTH), QUAY_STONE)
        for x in BOLLARDS:
            place(s.cylinder, (x, 0.15, -PLAZA - 0.25), (0.16, 0.4, 0.16), IRON)
            place(s.ball, (x, 0.58, -PLAZA - 0.25), (0.22, 0.09, 0.22), IRON)

    def _house(self, house: House) -> None:
        """A whitewashed house with black basalt corners, plinth and frames, colored doors and windows."""
        s = self.solids
        assert s is not None
        width, depth = house.width, house.depth
        height = 3.4 * house.storeys + 0.4
        push()
        translate(house.x, 0.0, house.z)
        rotate(house.turn, 0.0, 1.0, 0.0)
        translate(0.0, 0.0, -depth / 2)  # the front's middle at the origin, the house behind it
        place(s.cube, (0.0, height / 2, 0.0), (width, height, depth), house.wall)
        place(s.cube, (0.0, 0.22, 0.0), (width + 0.08, 0.44, depth + 0.08), BASALT)  # plinth
        place(s.cube, (0.0, height - 0.12, 0.0), (width + 0.14, 0.24, depth + 0.14), BASALT)  # cornice
        for cx in (-1.0, 1.0):
            for cz in (-1.0, 1.0):  # corner stones
                place(s.cube, (cx * (width / 2 - 0.18), height / 2, cz * (depth / 2 - 0.18)), (0.4, height, 0.4), BASALT)
        self._roof(width + 0.5, depth + 0.5, 0.32 * depth, (0.0, height, 0.0))
        place(s.cube, (width / 2 - 0.9, height + 1.3, -0.6), (0.6, 2.8, 0.6), WHITEWASH)  # chimney
        place(s.cube, (width / 2 - 0.9, height + 2.75, -0.6), (0.78, 0.14, 0.78), BASALT)
        front = depth / 2
        bays = max(2, int(width / 2.3))
        for storey in range(house.storeys):
            for bay in range(bays):
                x = -width / 2 + width * (bay + 0.5) / bays
                if storey == 0 and bay == bays // 2:
                    self._door((x, 0.0, front), house.trim)
                else:
                    self._window((x, 1.9 + 3.4 * storey, front), house.trim)
        pop()

    def _roof(self, width: float, depth: float, height: float, at: Vec3) -> None:
        """A tiled gable roof, its ridge along x, its eaves at `at`."""
        x, y, z = at
        slope = math.hypot(depth / 2, height)
        with textured(self._textures["tiles"]):
            for side in (-1.0, 1.0):
                normal = (0.0, depth / 2, side * height)
                corners = ((x - width / 2, y, z + side * depth / 2), (x + width / 2, y, z + side * depth / 2), (x + width / 2, y + height, z), (x - width / 2, y + height, z))
                textured_quad(corners, normal, ((0.0, 0.0), (width, 0.0), (width, slope), (0.0, slope)))
        paint(WHITEWASH)
        for end in (-1.0, 1.0):
            ex = x + end * (width / 2 - 0.25)
            polygon(((ex, y, z - depth / 2 + 0.25), (ex, y, z + depth / 2 - 0.25), (ex, y + height - 0.12, z)), (end, 0.0, 0.0))

    def _window(self, at: Vec3, trim: Color) -> None:
        s = self.solids
        assert s is not None
        x, y, z = at
        place(s.cube, (x, y, z), (1.05, 1.4, 0.16), BASALT)  # basalt frame
        place(s.cube, (x, y, z + 0.02), (0.82, 1.16, 0.16), trim)  # painted sash
        for side in (-1.0, 1.0):
            place(s.cube, (x + side * 0.2, y + 0.02, z + 0.04), (0.3, 1.0, 0.16), GLASS)

    def _door(self, at: Vec3, trim: Color) -> None:
        s = self.solids
        assert s is not None
        x, y, z = at
        place(s.cube, (x, 1.25, z), (1.45, 2.5, 0.16), BASALT)
        place(s.cube, (x, 1.12, z + 0.02), (1.1, 2.24, 0.16), trim)
        place(s.cube, (x + 0.38, 1.1, z + 0.1), (0.06, 0.06, 0.06), (0.8, 0.7, 0.3))

    def _church(self, at: Vec3) -> None:
        """The parish church: a white nave, a facade framed in basalt, a bell tower."""
        s = self.solids
        assert s is not None
        push()
        translate(*at)
        rotate(180.0, 0.0, 1.0, 0.0)  # the facade faces the plaza (-z)
        # Here the facade is the plane z = 0 and faces +z; the nave runs back toward -z.
        place(s.cube, (0.0, 4.5, -9.0), (11.0, 9.0, 18.0), WHITEWASH)  # nave
        push()
        rotate(90.0, 0.0, 1.0, 0.0)
        self._roof(18.6, 11.6, 3.6, (9.0, 9.0, 0.0))
        pop()
        place(s.cube, (0.0, 5.6, 0.4), (13.0, 11.2, 0.8), WHITEWASH)  # facade
        place(s.gable, (0.0, 11.2, 0.4), (13.0, 3.0, 0.8), WHITEWASH)  # pediment
        for x in (-6.2, -2.6, 2.6, 6.2):  # pilasters
            place(s.cube, (x, 5.6, 0.45), (0.6, 11.2, 0.9), BASALT)
        place(s.cube, (0.0, 11.2, 0.45), (13.6, 0.45, 1.0), BASALT)  # cornice
        place(s.cube, (0.0, 0.25, 0.45), (13.4, 0.5, 1.0), BASALT)  # plinth
        for side in (-1.0, 1.0):  # the pediment's frame
            place(s.cube, (side * 3.25, 12.75, 0.45), (7.4, 0.35, 1.0), BASALT, roll=-side * math.degrees(math.atan2(3.0, 6.5)))
        place(s.cube, (0.0, 15.3, 0.45), (0.2, 1.6, 0.2), BASALT)  # cross
        place(s.cube, (0.0, 15.55, 0.45), (0.9, 0.2, 0.2), BASALT)
        place(s.cube, (0.0, 2.2, 0.85), (2.9, 4.4, 0.2), BASALT)  # door: basalt frame, round head, wooden leaves
        place(s.cylinder, (0.0, 4.4, 0.75), (1.45, 0.2, 1.45), BASALT, tilt=90.0)
        place(s.cube, (0.0, 2.0, 0.95), (2.2, 4.0, 0.2), WOOD)
        place(s.cylinder, (0.0, 4.0, 0.85), (1.1, 0.2, 1.1), WOOD, tilt=90.0)
        for x in (-4.4, 4.4):  # tall windows
            place(s.cube, (x, 6.6, 0.85), (1.4, 2.6, 0.2), BASALT)
            place(s.cube, (x, 6.6, 0.9), (0.95, 2.1, 0.2), GLASS)
        place(s.cylinder, (0.0, 8.9, 0.7), (1.0, 0.3, 1.0), BASALT, tilt=90.0)  # round window
        place(s.cylinder, (0.0, 8.9, 0.8), (0.7, 0.3, 0.7), GLASS, tilt=90.0)
        # The bell tower, beside the facade.
        tx, tz = 8.6, -2.0
        place(s.cube, (tx, 8.5, tz), (4.0, 17.0, 4.0), WHITEWASH)
        for cx in (-1.0, 1.0):
            for cz in (-1.0, 1.0):
                place(s.cube, (tx + cx * 1.82, 8.5, tz + cz * 1.82), (0.45, 17.0, 0.45), BASALT)
        for y in (11.2, 17.0):
            place(s.cube, (tx, y, tz), (4.3, 0.35, 4.3), BASALT)
        place(s.cube, (tx, 14.0, tz), (1.5, 2.6, 4.06), IRON)  # belfry openings, through and through
        place(s.cube, (tx, 14.0, tz), (4.06, 2.6, 1.5), IRON)
        place(s.cylinder, (tx, 13.6, tz), (0.55, 0.9, 0.55), (0.62, 0.45, 0.2))  # the bell
        place(s.cone, (tx, 17.15, tz), (2.3, 3.6, 2.3), (0.86, 0.9, 0.97))  # tiled spire
        place(s.cube, (tx, 21.3, tz), (0.16, 1.2, 0.16), BASALT)
        place(s.cube, (tx, 21.5, tz), (0.7, 0.16, 0.16), BASALT)
        place(s.cube, (0.0, 0.12, 2.6), (14.0, 0.24, 3.6), QUAY_STONE)  # the church's forecourt
        pop()

    def _lamp(self, at: Vec3) -> None:
        s = self.solids
        assert s is not None
        x, y, z = at
        place(s.cylinder, (x, y, z), (0.16, 0.35, 0.16), IRON)
        place(s.cylinder, (x, y, z), (0.06, 3.2, 0.06), IRON)
        place(s.cube, (x, y + 3.45, z), (0.36, 0.5, 0.36), IRON)
        place(s.cube, (x, y + 3.45, z), (0.3, 0.38, 0.38), (0.98, 0.92, 0.65))
        place(s.cube, (x, y + 3.45, z), (0.38, 0.38, 0.3), (0.98, 0.92, 0.65))
        place(s.cone, (x, y + 3.7, z), (0.3, 0.3, 0.3), IRON)

    def _fishing_gear(self) -> None:
        """On the quay, outside the plaza: nets drying, lobster pots, crates, barrels; a rowboat upturned."""
        s = self.solids
        assert s is not None
        for x in (14.2, 17.4):  # the net's poles
            place(s.cylinder, (x, 0.0, -8.6), (0.06, 2.3, 0.06), WOOD)
        place(s.sphere, (15.8, 0.15, -7.6), (0.9, 0.28, 0.6), (0.2, 0.36, 0.3))  # a heap of net
        for i in range(6):
            place(s.sphere, (15.1 + 0.3 * i, 0.32, -7.4 + 0.12 * (i % 2)), (0.11, 0.11, 0.11), (0.95, 0.45, 0.1))
        for i, (x, y) in enumerate(((19.0, 0.25), (19.75, 0.25), (20.5, 0.25), (19.4, 0.75), (20.15, 0.75), (19.8, 1.25))):
            place(s.cube, (x, y, -10.6), (0.7, 0.5, 0.5), (0.55, 0.4, 0.22))  # lobster pots, wicker
            place(s.cube, (x, y, -10.6), (0.74, 0.08, 0.54), (0.38, 0.26, 0.13))
        for x, y in ((14.5, 0.15), (15.2, 0.15), (14.85, 0.45)):
            place(s.cube, (x, y, -11.2), (0.6, 0.3, 0.42), (0.15, 0.4, 0.75))  # fish crates
        for x, z in ((22.0, -10.6), (22.7, -11.0)):
            place(s.cylinder, (x, 0.0, z), (0.32, 0.9, 0.32), (0.45, 0.28, 0.14))  # barrels
            for y in (0.12, 0.74):
                place(s.cylinder, (x, y, z), (0.335, 0.06, 0.335), IRON)
        for z in (-9.4, -7.0):  # trestles for the old rowboat, and an anchor beside them
            place(s.cube, (-16.0, 0.35, z), (1.8, 0.7, 0.12), WOOD)
        place(s.cube, (-19.5, 0.08, -10.5), (0.14, 0.14, 1.6), IRON, turn=30.0)
        place(s.cube, (-19.5 + 0.4, 0.08, -10.5 - 0.65), (1.2, 0.14, 0.14), IRON, turn=30.0)

    def _fields(self) -> None:
        """Pastures walled with black stone: the patchwork of the islands."""
        basalt = self._textures["basalt"]
        for x0, x1, z0, z1 in ((-140.0, -VILLAGE_X - 4, -PLAZA + 6, 120.0), (VILLAGE_X + 4, 140.0, -PLAZA + 6, 120.0), (-VILLAGE_X, VILLAGE_X, VILLAGE_Z + 6, 120.0)):
            for z in _steps(z0, z1, 26.0):
                textured_box(((x0 + x1) / 2, 0.4, z), (x1 - x0, 0.8, 0.5), basalt, BASALT_METERS)
            for x in _steps(x0, x1, 30.0):
                textured_box((x, 0.4, (z0 + z1) / 2), (0.5, 0.8, z1 - z0), basalt, BASALT_METERS)

    def _cedar(self, at: Vec3, scale: float) -> None:
        """A Japanese cedar, the tall dark tree of the islands' hills."""
        s = self.solids
        assert s is not None
        x, y, z = at
        place(s.cylinder, (x, y, z), (0.25 * scale, 2.0 * scale, 0.25 * scale), BARK)
        place(s.cone, (x, y + 1.6 * scale, z), (1.9 * scale, 5.0 * scale, 1.9 * scale), CEDAR)
        place(s.cone, (x, y + 4.2 * scale, z), (1.3 * scale, 4.6 * scale, 1.3 * scale), CEDAR)

    def _cow(self, at: Vec3, turn: float) -> None:
        """A black-and-white cow, grazing: body, legs, and a head bent to the grass."""
        s = self.solids
        assert s is not None
        black, white = (0.1, 0.1, 0.1), (0.95, 0.95, 0.93)
        push()
        translate(*at)
        rotate(turn, 0.0, 1.0, 0.0)
        place(s.cube, (0.0, 1.05, 0.0), (0.75, 0.75, 1.6), white)
        place(s.cube, (0.0, 1.12, 0.2), (0.77, 0.5, 0.55), black)  # patches
        place(s.cube, (0.0, 1.0, -0.5), (0.77, 0.45, 0.4), black)
        for x in (-0.25, 0.25):
            for z in (-0.6, 0.6):
                place(s.cube, (x, 0.35, z), (0.16, 0.7, 0.16), white)
        place(s.cube, (0.0, 0.75, 0.95), (0.3, 0.5, 0.3), black, tilt=50.0)  # neck and head, down to graze
        place(s.cube, (0.0, 0.4, 1.12), (0.3, 0.45, 0.28), black, tilt=20.0)
        place(s.cube, (0.0, 0.9, -0.85), (0.05, 0.6, 0.05), black, tilt=15.0)  # tail
        pop()

    # -- the sea ----------------------------------------------------------------------------

    def _breakwater(self) -> None:
        s = self.solids
        assert s is not None
        place(s.cube, (24.0, -0.6, -31.0), (3.0, 2.0, 38.0), QUAY_STONE)  # its walkway
        place(s.cylinder, (24.0, -1.6, -49.0), (3.4, 2.0, 3.4), QUAY_STONE)
        rng = random.Random(4)
        for i in range(30):  # armour rocks on both flanks
            for side in (-1.0, 1.0):
                place(s.ball, (24.0 + side * rng.uniform(1.9, 2.6), SEA_LEVEL + 0.3, -13.0 - i * 1.25 - rng.uniform(0, 0.6)), (rng.uniform(0.8, 1.3), rng.uniform(0.6, 1.0), rng.uniform(0.7, 1.2)), BASALT, turn=rng.uniform(0, 180))

    def _lighthouse(self, at: Vec3) -> None:
        """White tower, red band, gallery, lantern and red dome."""
        s = self.solids
        assert s is not None
        x, y, z = at
        place(s.cylinder, (x, y, z), (1.6, 1.0, 1.6), BASALT)
        place(s.cylinder, (x, y + 1.0, z), (1.15, 8.6, 1.15), WHITEWASH)
        place(s.cylinder, (x, y + 6.4, z), (1.17, 1.1, 1.17), (0.75, 0.12, 0.1))
        place(s.cylinder, (x, y + 9.6, z), (1.65, 0.18, 1.65), IRON)  # gallery
        for i in range(12):
            a = 2 * math.pi * i / 12
            place(s.cylinder, (x + 1.55 * math.cos(a), y + 9.78, z + 1.55 * math.sin(a)), (0.03, 0.7, 0.03), IRON)
            place(s.cube, (x + 1.55 * math.cos(a + math.pi / 12), y + 10.48, z + 1.55 * math.sin(a + math.pi / 12)), (0.82, 0.05, 0.05), IRON, turn=-math.degrees(a + math.pi / 12) + 90.0)
        place(s.cylinder, (x, y + 9.78, z), (0.85, 1.3, 0.85), (0.98, 0.93, 0.62))  # lantern
        place(s.sphere, (x, y + 11.08, z), (0.95, 0.7, 0.95), (0.75, 0.12, 0.1))  # dome
        place(s.cylinder, (x, y + 11.7, z), (0.04, 0.6, 0.04), IRON)

    def _boat(self, boat: Boat, seconds: float) -> None:
        """A moored boat riding the swell: hull, thwarts, and a mast or a wheelhouse."""
        s = self.solids
        assert s is not None
        length, beam, depth = boat.length, 0.36 * boat.length, 0.15 * boat.length
        heave = 0.06 * math.sin(1.3 * seconds)
        roll, pitch = 3.0 * math.sin(0.9 * seconds), 1.6 * math.sin(1.1 * seconds + 1.0)
        push()
        translate(boat.x, SEA_LEVEL + 0.55 + heave, boat.z)
        rotate(boat.heading, 0.0, 1.0, 0.0)
        rotate(roll, 0.0, 0.0, 1.0)
        rotate(pitch, 1.0, 0.0, 0.0)
        push()
        scale(beam, depth, length)
        glCallList(self._hulls[boat.hull])
        pop()
        for z, width in ((-0.25, 0.82), (0.05, 0.88), (0.3, 0.7)):  # thwarts, as wide as the hull there
            place(s.cube, (0.0, -0.32 * depth, z * length), (beam * width, 0.06, 0.3), WOOD)
        if boat.rig == "mast":
            place(s.cylinder, (0.0, -0.4 * depth, 0.22 * length), (0.06, 3.6, 0.06), WOOD)
            place(s.cylinder, (0.0, 0.4, 0.22 * length), (0.13, 2.4, 0.13), (0.94, 0.9, 0.78), tilt=-12.0)  # sail, furled
        elif boat.rig == "cabin":
            place(s.cube, (0.0, 0.5, -0.12 * length), (1.5, 1.3, 1.6), WHITEWASH)
            place(s.cube, (0.0, 1.2, -0.12 * length), (1.7, 0.12, 1.8), HULL_COLORS[boat.hull][1])
            place(s.cube, (0.0, 0.75, -0.12 * length + 0.81), (1.2, 0.4, 0.04), GLASS)
            place(s.cylinder, (0.0, 1.26, -0.12 * length - 0.4), (0.05, 2.2, 0.05), IRON)
        for i in range(3):
            place(s.sphere, (-0.25 + 0.25 * i, -0.25 * depth, 0.42 * length - 0.3), (0.13, 0.13, 0.13), (0.96, 0.45, 0.1))
        pop()
        # The mooring line, from the stern to its bollard.
        stern = (boat.x + 0.48 * length * math.sin(math.radians(boat.heading + 180.0)), SEA_LEVEL + 0.65 + heave, boat.z + 0.48 * length * math.cos(math.radians(boat.heading + 180.0)))
        glDisable(GL_LIGHTING)
        glLineWidth(2.0)
        glColor3f(0.72, 0.66, 0.5)
        glBegin(GL_LINES)
        glVertex3f(*stern)
        glVertex3f(boat.bollard, 0.45, -PLAZA - 0.25)
        glEnd()
        glEnable(GL_LIGHTING)

    def _windmill_tower(self) -> None:
        """A windmill on a hill east of the village: whitewashed tower, red cap."""
        s = self.solids
        assert s is not None
        x, y, z = WINDMILL
        place(s.sphere, (x, -3.0, z), (34.0, 3.0 + y, 30.0), HILL)  # its hill
        place(s.cylinder, (x, y - 0.5, z), (2.6, 1.1, 2.6), BASALT)
        place(s.cylinder, (x, y + 0.6, z), (2.2, 3.6, 2.2), WHITEWASH)
        place(s.cylinder, (x, y + 4.2, z), (2.0, 2.6, 2.0), WHITEWASH)
        place(s.sphere, (x, y + 6.8, z), (2.15, 1.7, 2.15), (0.72, 0.12, 0.1))  # the cap
        push()
        translate(x, y, z)
        rotate(WINDMILL_TURN, 0.0, 1.0, 0.0)
        place(s.cube, (0.0, 1.3, 2.18), (1.0, 2.0, 0.2), WOOD)  # door
        place(s.cylinder, (0.0, 7.0, 1.6), (0.14, 1.6, 0.14), WOOD, tilt=90.0)  # axle
        pop()

    def _windmill_sails(self, seconds: float) -> None:
        """Four lattice sails on the axle, turning in the wind: parts hung on the cap."""
        x, y, z = WINDMILL
        push()
        translate(x, y + 7.0, z)
        rotate(WINDMILL_TURN, 0.0, 1.0, 0.0)
        translate(0.0, 0.0, 3.2)
        rotate(-40.0 * seconds, 0.0, 0.0, 1.0)
        for quarter in range(4):
            push()
            rotate(90.0 * quarter, 0.0, 0.0, 1.0)
            glCallList(self._lists["sail"])
            pop()
        pop()

    def _windmill_sail(self) -> None:
        s = self.solids
        assert s is not None
        place(s.cube, (0.0, 3.0, 0.0), (0.18, 6.0, 0.16), WOOD)  # the stock
        for x in (0.35, 1.25):
            place(s.cube, (x, 3.5, 0.0), (0.06, 5.0, 0.06), WOOD)
        for i in range(7):
            place(s.cube, (0.7, 1.0 + 0.8 * i, 0.0), (1.0, 0.05, 0.05), WOOD)
        place(s.cube, (0.8, 3.6, -0.05), (0.85, 4.6, 0.02), (0.95, 0.93, 0.86))  # the canvas

    def _gull(self, seconds: float, radius: float, height: float, speed: float, phase: float) -> None:
        """A gull circling the harbor: body, head, and wings that flap at the shoulder and the wrist."""
        s = self.solids
        assert s is not None
        angle = phase + speed * seconds
        flap = 28.0 * math.sin(7.0 * seconds + phase) * max(0.0, math.sin(0.6 * seconds + phase))
        push()
        translate(radius * math.cos(angle), height + 0.6 * math.sin(0.5 * seconds + phase), -22.0 + radius * math.sin(angle))
        rotate(math.degrees(-angle) + (0.0 if speed > 0 else 180.0), 0.0, 1.0, 0.0)  # along the circle
        rotate(-18.0 if speed > 0 else 18.0, 0.0, 0.0, 1.0)  # banking into the turn
        place(s.sphere, (0.0, 0.0, 0.0), (0.11, 0.1, 0.3), GULL_WHITE)
        place(s.sphere, (0.0, 0.06, 0.28), (0.08, 0.08, 0.09), GULL_WHITE)
        place(s.cone, (0.0, 0.05, 0.35), (0.025, 0.1, 0.025), BEAK, tilt=90.0)
        place(s.cube, (0.0, 0.0, -0.34), (0.14, 0.02, 0.14), GULL_WHITE)
        for side in (-1.0, 1.0):
            push()
            translate(side * 0.08, 0.03, 0.02)
            rotate(side * flap, 0.0, 0.0, 1.0)  # shoulder
            place(s.cube, (side * 0.24, 0.0, 0.0), (0.48, 0.025, 0.22), GULL_GREY)
            translate(side * 0.48, 0.0, 0.0)
            rotate(side * 0.6 * flap, 0.0, 0.0, 1.0)  # wrist
            place(s.cube, (side * 0.2, 0.0, -0.02), (0.4, 0.02, 0.16), GULL_GREY)
            place(s.cube, (side * 0.36, 0.0, -0.03), (0.12, 0.022, 0.14), IRON)
            pop()
        pop()


WINDMILL = (64.0, 7.0, 20.0)  # its foot, on top of the hill
WINDMILL_TURN = math.degrees(math.atan2(-WINDMILL[0], -WINDMILL[2]))  # its sails face the village


def _houses() -> list[House]:
    """The houses facing the plaza across the streets: west, east and north, the church between."""
    houses = []
    front = PLAZA + 0.5 + STREET + 1.5  # where the house fronts stand, from the plaza's center
    z = -10.0
    for width, storeys, trim in ((7.0, 2, 0), (6.5, 1, 1), (7.5, 2, 2), (4.2, 1, 3)):
        houses.append(House(-front, z + width / 2, 90.0, width, storeys, TRIMS[trim]))
        z += width + 0.6
    z = -10.0
    for width, storeys, trim, wall in ((6.0, 1, 1, WHITEWASH), (8.0, 2, 0, (0.96, 0.9, 0.66)), (6.5, 2, 4, WHITEWASH), (4.6, 1, 2, WHITEWASH)):
        houses.append(House(front, z + width / 2, -90.0, width, storeys, TRIMS[trim], wall))
        z += width + 0.6
    x = -11.2  # past the bell tower
    for width, storeys, trim in ((6.5, 2, 3), (7.0, 1, 0), (8.0, 2, 1), (6.0, 1, 2)):
        houses.append(House(x - width / 2, front, 180.0, width, storeys, TRIMS[trim]))
        x -= width + 0.6
    x = 7.4
    for width, storeys, trim in ((7.0, 2, 4), (6.0, 1, 3), (8.0, 2, 0)):
        houses.append(House(x + width / 2, front, 180.0, width, storeys, TRIMS[trim]))
        x += width + 0.6
    return houses


def _steps(start: float, end: float, spacing: float) -> list[float]:
    return [start + spacing * (i + 1) for i in range(int((end - start) / spacing))]


def _rect(x0: float, z0: float, x1: float, z1: float, y: float) -> tuple[Vec3, Vec3, Vec3, Vec3]:
    return (x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)


def _tiled_rect(x0: float, z0: float, x1: float, z1: float, y: float, meters: float) -> None:
    """A level rectangle whose texture repeats every `meters`."""
    uv = ((x0 / meters, z0 / meters), (x0 / meters, z1 / meters), (x1 / meters, z1 / meters), (x1 / meters, z0 / meters))
    textured_quad(_rect(x0, z0, x1, z1, y), (0.0, 1.0, 0.0), uv)


def _draw_sky_dome() -> None:
    """A unit dome colored from the haze at the horizon up to the deep blue overhead."""
    rings = [(-0.3, HORIZON), (0.0, HORIZON), (0.12, _mix(HORIZON, ZENITH, 0.35)), (0.35, _mix(HORIZON, ZENITH, 0.7)), (1.0, ZENITH)]
    for (low, low_color), (high, high_color) in zip(rings, rings[1:]):
        glBegin(GL_QUAD_STRIP)
        for i in range(33):
            a = 2 * math.pi * i / 32
            for height, color in ((high, high_color), (low, low_color)):
                across = math.sqrt(max(0.0, 1.0 - height * height))
                glColor3f(*color)
                glVertex3f(across * math.cos(a), height, across * math.sin(a))
        glEnd()


def _draw_hull(stripe: Color, sides: Color, bottom: Color, inside: Color) -> None:
    """A unit open boat: planked sides, a transom at the stern, painted inside."""
    profile = [  # down one side of each station: gunwale, stripe's edge, bilge, keel
        [(beam, sheer), (0.97 * beam, sheer - 0.15), (0.86 * beam, 0.45 * keel), (0.0, keel)]
        for _, beam, keel, sheer in HULL_STATIONS
    ]
    stations = [z for z, *_ in HULL_STATIONS]
    for side in (-1.0, 1.0):
        for strip, color in enumerate((stripe, sides, bottom)):
            paint(color)
            _strip(stations, [(section[strip], section[strip + 1]) for section in profile], side, outward=True)
        paint(inside)
        inner = [[(0.92 * x, y + 0.04) for x, y in (section[0], section[3])] for section in profile]
        _strip(stations, [(section[0], section[1]) for section in inner], side, outward=False)
    paint(sides)
    stern = profile[0]
    polygon([(x, y, stations[0]) for x, y in stern] + [(-x, y, stations[0]) for x, y in reversed(stern)], (0.0, 0.0, -1.0))
    paint(inside)  # the gunwale's cap, over the planks' edges
    for side in (-1.0, 1.0):
        for (z0, section0), (z1, section1) in zip(zip(stations, profile), zip(stations[1:], profile[1:])):
            (x0, y0), (x1, y1) = section0[0], section1[0]
            quad(((side * x0, y0 + 0.01, z0), (side * 0.92 * x0, y0 + 0.01, z0), (side * 0.92 * x1, y1 + 0.01, z1), (side * x1, y1 + 0.01, z1)), (0.0, 1.0, 0.0))


def _strip(stations: list[float], edges: list[tuple[tuple[float, float], tuple[float, float]]], side: float, outward: bool) -> None:
    """Quads between consecutive stations, from each station's upper edge point down to its lower one."""
    for (z0, (a0, b0)), (z1, (a1, b1)) in zip(zip(stations, edges), zip(stations[1:], edges[1:])):
        corners = ((side * a0[0], a0[1], z0), (side * b0[0], b0[1], z0), (side * b1[0], b1[1], z1), (side * a1[0], a1[1], z1))
        u = [corners[1][i] - corners[0][i] for i in range(3)]
        v = [corners[3][i] - corners[0][i] for i in range(3)]
        nx, ny, nz = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
        if (nx * side > 0) != outward:
            nx, ny, nz = -nx, -ny, -nz
        quad(corners, (nx, ny, nz))


def _draw_net() -> None:
    """A fishing net hung to dry between two poles, sagging between its knots."""
    glDisable(GL_LIGHTING)
    glColor3f(0.22, 0.42, 0.33)
    glLineWidth(1.0)
    glBegin(GL_LINES)
    x0, x1, z, top = 14.2, 17.4, -8.6, 2.2
    for i in range(17):  # verticals, hanging from the top rope
        x = x0 + (x1 - x0) * i / 16
        sag = 0.35 * math.sin(math.pi * i / 16)
        glVertex3f(x, top - sag, z)
        glVertex3f(x, 0.45, z)
    for j in range(11):  # the meshes' rows
        y = 0.45 + (top - 0.45) * j / 10
        for i in range(16):
            xa, xb = x0 + (x1 - x0) * i / 16, x0 + (x1 - x0) * (i + 1) / 16
            sa, sb = (0.35 * math.sin(math.pi * k / 16) * j / 10 for k in (i, i + 1))
            glVertex3f(xa, y - sa, z)
            glVertex3f(xb, y - sb, z)
    glEnd()
    glEnable(GL_LIGHTING)


def _mix(a: Color, b: Color, t: float) -> Color:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t


# -- textures, painted with QPainter ------------------------------------------------------------


def _qcolor(color: Color, alpha: float = 1.0) -> QColor:
    return QColor.fromRgbF(color[0], color[1], color[2], alpha)


def _canvas(size: int, color: Color) -> tuple[QImage, QPainter]:
    image = QImage(size, size, QImage.Format.Format_RGBA8888)
    image.fill(_qcolor(color))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    return image, painter


def _grain(painter: QPainter, size: int, spacing: float, rng: random.Random, alpha: int = 34) -> None:
    """Mortar lines between small stones, and specks: the texture of a paving."""
    painter.setPen(QPen(QColor(0, 0, 0, alpha), 1.0))
    for vertical in (False, True):
        position = 0.0
        while position < size:
            wobble = [position + rng.uniform(-1.5, 1.5) for _ in range(9)]
            for i in range(8):
                a, b = i * size / 8, (i + 1) * size / 8
                painter.drawLine(QLineF(wobble[i], a, wobble[i + 1], b) if vertical else QLineF(a, wobble[i], b, wobble[i + 1]))
            position += spacing * rng.uniform(0.7, 1.3)
    for _ in range(size * size // 60):
        shade = rng.choice((0, 255))
        painter.setPen(QColor(shade, shade, shade, rng.randint(18, 50)))
        painter.drawPoint(QPointF(rng.uniform(0, size), rng.uniform(0, size)))


def _paint_calcada() -> QImage:
    """The plaza: black basalt waves rolling in from the quay, a frame, a compass rose."""
    size, meters = CALCADA_SIZE, 2 * PLAZA
    px = size / meters
    image, painter = _canvas(size, LIMESTONE)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(_qcolor(BASALT))

    def at(x: float, z: float) -> QPointF:  # the plaza, in meters from its center, to pixels
        return QPointF((x + PLAZA) * px, (z + PLAZA) * px)

    xs = [-PLAZA + 0.1 * i for i in range(int(meters / 0.1) + 1)]
    band = 1.05
    for k in range(0, int(meters / band) + 2, 2):  # waves parallel to the quay
        top = [at(x, -PLAZA + k * band + 0.42 * math.sin(2 * math.pi * x / 5.0)) for x in xs]
        bottom = [at(x, -PLAZA + (k + 1) * band + 0.42 * math.sin(2 * math.pi * x / 5.0 + 0.9)) for x in reversed(xs)]
        painter.drawPolygon(QPolygonF(top + bottom))
    for inset, width, color in ((0.0, 0.45, BASALT), (0.45, 0.2, LIMESTONE), (0.65, 0.12, BASALT)):  # the frame
        painter.setBrush(_qcolor(color))
        for rect in (
            QRectF(inset * px, inset * px, size - 2 * inset * px, width * px),
            QRectF(inset * px, size - (inset + width) * px, size - 2 * inset * px, width * px),
            QRectF(inset * px, inset * px, width * px, size - 2 * inset * px),
            QRectF(size - (inset + width) * px, inset * px, width * px, size - 2 * inset * px),
        ):
            painter.drawRect(rect)
    # The compass rose in the middle: a white disc ringed in black, sixteen points.
    center, radius = at(0.0, 0.0), 3.3
    painter.setBrush(_qcolor(LIMESTONE))
    painter.drawEllipse(center, radius * px, radius * px)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for ring, width in ((radius - 0.15, 0.3), (radius - 0.55, 0.1)):
        painter.setPen(QPen(_qcolor(BASALT), width * px))
        painter.drawEllipse(center, ring * px, ring * px)
    painter.setPen(QPen(_qcolor(BASALT), 0.04 * px))
    red = (0.62, 0.22, 0.14)
    for i in range(16):
        reach = 2.6 if i % 4 == 0 else 1.9 if i % 2 == 0 else 1.25
        half = 0.32 if i % 4 == 0 else 0.24 if i % 2 == 0 else 0.15
        a = math.radians(22.5 * i)
        tip = (reach * math.sin(a), -reach * math.cos(a))
        for side, color in ((-1.0, BASALT), (1.0, red if i % 4 == 0 else LIMESTONE)):
            base = (half * math.sin(a + side * math.pi / 2), -half * math.cos(a + side * math.pi / 2))
            painter.setBrush(_qcolor(color))
            painter.drawPolygon(QPolygonF([at(0.0, 0.0), at(*tip), at(*base)]))
    painter.setBrush(_qcolor(BASALT))
    painter.drawEllipse(center, 0.22 * px, 0.22 * px)
    _grain(painter, size, 0.085 * px, random.Random(1))
    painter.end()
    return image


def _paint_cobbles() -> QImage:
    """Setts of dark basalt in rows, for the streets."""
    size = COBBLE_SIZE
    image, painter = _canvas(size, (0.1, 0.1, 0.11))
    painter.setPen(Qt.PenStyle.NoPen)
    rng = random.Random(2)
    rows = 22
    for row in range(rows):
        y0, y1 = size * row / rows, size * (row + 1) / rows
        x = rng.uniform(0, 12)
        while x < size + 16:
            width = rng.uniform(11, 17)
            shade = rng.uniform(0.27, 0.4)
            painter.setBrush(_qcolor((shade, shade, shade * 1.04)))
            for dx in (-size, 0.0):
                painter.drawRoundedRect(QRectF(x + dx + 1, y0 + 1, width - 2, y1 - y0 - 2), 2.5, 2.5)
            x += width
    painter.end()
    return image


def _paint_grass() -> QImage:
    size = GRASS_SIZE
    image, painter = _canvas(size, (0.32, 0.5, 0.21))
    rng = random.Random(6)
    for _ in range(3500):
        shade = rng.uniform(-0.08, 0.1)
        painter.setPen(QPen(_qcolor((0.32 + shade, 0.5 + shade * 1.2, 0.21 + shade * 0.5), 0.7), rng.uniform(1.0, 2.0)))
        x, y = rng.uniform(0, size), rng.uniform(0, size)
        dx, dy = rng.uniform(-2, 2), rng.uniform(-6, -3)
        for ox in (-size, 0, size):
            for oy in (-size, 0, size):
                painter.drawLine(QLineF(x + ox, y + oy, x + ox + dx, y + oy + dy))
    painter.end()
    return image


def _paint_water() -> QImage:
    """Swell and glints on deep blue-green water; it tiles, and drifts as the sea moves."""
    size = WATER_SIZE
    image, painter = _canvas(size, (0.09, 0.29, 0.4))
    rng = random.Random(8)
    for count, color, alpha in ((420, (0.04, 0.2, 0.3), 0.45), (600, (0.42, 0.66, 0.76), 0.32), (140, (0.85, 0.95, 1.0), 0.5)):
        for _ in range(count):
            x, y, length = rng.uniform(0, size), rng.uniform(0, size), rng.uniform(10, 34)
            angle = rng.uniform(-0.45, 0.45)
            dx, dy = length * math.cos(angle), length * math.sin(angle)
            painter.setPen(QPen(_qcolor(color, alpha * rng.uniform(0.5, 1.0)), rng.uniform(1.0, 2.4)))
            for ox in (-size, 0, size):
                for oy in (-size, 0, size):
                    path = QPainterPath(QPointF(x + ox, y + oy))
                    path.cubicTo(QPointF(x + ox + dx / 3, y + oy + dy / 3 - 3), QPointF(x + ox + 2 * dx / 3, y + oy + 2 * dy / 3 + 3), QPointF(x + ox + dx, y + oy + dy))
                    painter.drawPath(path)
    painter.end()
    return image


def _paint_basalt() -> QImage:
    """Rough black stones, fitted dry: walls and the quay."""
    size = BASALT_SIZE
    image, painter = _canvas(size, (0.06, 0.06, 0.07))
    painter.setPen(Qt.PenStyle.NoPen)
    rng = random.Random(10)
    for _ in range(90):
        cx, cy, radius = rng.uniform(0, size), rng.uniform(0, size), rng.uniform(14, 26)
        shade = rng.uniform(0.17, 0.3)
        corners = [(radius * rng.uniform(0.7, 1.1) * math.cos(a), radius * rng.uniform(0.6, 1.0) * math.sin(a)) for a in (2 * math.pi * k / 7 + rng.uniform(-0.2, 0.2) for k in range(7))]
        gradient = QLinearGradient(cx - radius, cy - radius, cx + radius, cy + radius)
        gradient.setColorAt(0.0, _qcolor((shade + 0.06, shade + 0.06, shade + 0.07)))
        gradient.setColorAt(1.0, _qcolor((shade - 0.06, shade - 0.06, shade - 0.05)))
        for ox in (-size, 0, size):
            for oy in (-size, 0, size):
                painter.setBrush(QBrush(gradient))
                painter.drawPolygon(QPolygonF([QPointF(cx + ox + dx, cy + oy + dy) for dx, dy in corners]))
    painter.end()
    return image


def _paint_roof_tiles() -> QImage:
    """Rows of curved clay tiles: lit along their crowns, shadowed where each row overlaps the next."""
    size = TILE_SIZE
    image, painter = _canvas(size, ROOF)
    painter.setPen(Qt.PenStyle.NoPen)
    columns, rows = 8, 4
    for column in range(columns):
        x0 = size * column / columns
        gradient = QLinearGradient(x0, 0, x0 + size / columns, 0)
        gradient.setColorAt(0.0, _qcolor((0.48, 0.22, 0.13)))
        gradient.setColorAt(0.5, _qcolor((0.82, 0.45, 0.3)))
        gradient.setColorAt(1.0, _qcolor((0.5, 0.23, 0.14)))
        painter.setBrush(QBrush(gradient))
        painter.drawRect(QRectF(x0, 0, size / columns, size))
    for row in range(rows):
        y = size * (row + 1) / rows
        gradient = QLinearGradient(0, y - 7, 0, y)
        gradient.setColorAt(0.0, QColor(0, 0, 0, 0))
        gradient.setColorAt(1.0, QColor(30, 10, 5, 150))
        painter.setBrush(QBrush(gradient))
        painter.drawRect(QRectF(0, y - 7, size, 7))
    painter.end()
    return image
