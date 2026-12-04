"""
viz_const.py -- the ceilings of the Visualization tabs' number fields, read by the tabs
(rings, sphere, tree/assembly) and by the renderer's argument checks, so the command line
refuses what the forms refuse. Each ceiling guards against a typo, far above any value a
picture gains from; the values are arbitrary unless noted. Limits owned by one module
stay there (sphere_mode.SPHERE_MAX_RINGS, tree_mode.TREE_MAX_DEPTH,
tree_draw.MAX_STRIPES, playback.TEMPO_MS_MIN/MAX).
"""

# Point, node and cell sizes and the assembly's cell spacing, in pixels: below one pixel a
# point is not drawn, past the ceiling the driver clamps it anyway.
SIZE_MIN = 1
SIZE_MAX = 256
# HUD and label fonts, in pixels: Pillow refuses 0 and anything past 65535, and the text image
# grows with the size.
FONT_SIZE_MIN = 1
FONT_SIZE_MAX = 500
# Animation ticks spent on one step (sphere, assembly).
FRAMES_MAX = 1000
# Value labels drawn at most (tree, assembly).
MAX_LABELS_MAX = 10 ** 6

# Rings: a load range keeps 8 bytes per prime below 2^64 (0.8 GB here).
MAX_LOAD_COUNT_MAX = 10 ** 8
# General Law window (n - n^theta, n]: theta 1 is already all of [0, n].
THETA_MIN = 0
THETA_MAX = 1
# Manual pattern: the renderer finds the k primes from p0 by trial division, about 1 s at
# p0 = 10^14.
PATTERN_K_MAX = 100
PATTERN_P0_MAX = 10 ** 14

# Sphere: curves x segments x 6 float32 vertices, about 2.4 GB at both ceilings.
SPHERE_SPIN_MAX = 360                 # degrees per N, either direction
SPHERE_CHUNK_MAX = 10 ** 7
SPHERE_SEGMENTS_MAX = 1024
SPHERE_MAX_CURVES_MAX = 10 ** 5
SPHERE_VISIBLE_FIBERS_MAX = 10 ** 4
SPHERE_PAIR_CAP_MAX = 10 ** 8
SPHERE_FIBER_SAMPLES_MAX = 1000

# Tree.
TREE_MAX_NODES_MAX = 10 ** 7
TREE_MULTIPLES_MAX = 10 ** 6
TREE_MAX_POINTS_MAX = 10 ** 7
TREE_HEIGHT_MAX = 100

# Assembly: past depth 15 the layout only counts lanes; the lanes listed are an int64 array
# (0.8 GB at the ceiling).
ASSEMBLY_DEPTH_MAX = 30
ASSEMBLY_LANE_DOTS_MAX = 10 ** 6
ASSEMBLY_DETAIL_CELLS_MAX = 10 ** 6
ASSEMBLY_MAX_LANES_MAX = 10 ** 8

# Video export: clip length in seconds and frames per second. 600 s keeps a 1080p clip
# within what social platforms take; 60 fps is the most a 60 Hz screen shows.
VIDEO_SECONDS_MIN = 1
VIDEO_SECONDS_MAX = 600
VIDEO_SECONDS_DEFAULT = 30
VIDEO_FPS_MIN = 1
VIDEO_FPS_MAX = 60
VIDEO_FPS_DEFAULT = 30
VIDEO_SIZES = {"1920x1080": (1920, 1080), "1080x1080": (1080, 1080)}
