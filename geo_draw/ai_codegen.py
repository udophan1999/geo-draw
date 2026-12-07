"""Generate and validate a Manim scene with the DeepSeek API."""

from __future__ import annotations

import ast
import base64
import json
import math
import os
import re
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .branding import APP_NAME
from .geometry_knowledge import DRAWING_ERROR_MEMORY, MIDDLE_SCHOOL_GEOMETRY_RULES


SYSTEM_PROMPT = """You convert plane-geometry problems (usually Vietnamese) into Manim Community Edition code.

Return ONLY a complete Python module, without markdown or explanation.

Rules:
- Import `from manim import *`, `import numpy as np`, and the verified helpers you use from
  `geo_draw.geometry_primitives`. Do not import anything else.
- Define exactly one class: `class GeoScene(Scene)` with `construct(self)`.
- Import `apply_light_theme` and make `apply_light_theme(self)` the first statement in `construct`.
  It guarantees a white canvas with black geometry, dots, labels, and construction marks. Never set
  `self.camera.background_color` directly and never override this black-and-white theme.
- Never use MathTex, Tex, LaTeX, file/network/process access, dynamic imports, eval, or exec.
- Use real 2D coordinates. Draw every stated point, segment, circle, right angle, midpoint,
  altitude, median, angle bisector, parallel/perpendicular line, tangent, and requested construction.
- Define every named geometry point as its own uppercase variable inside `construct`, for example
  `A = np.array(...)`, `E = ...`, and `I = ...`. Do not hide named points only inside a list,
  dictionary, loop, lowercase alias, helper function, or anonymous coordinate expression. Add an
  explicit Dot and `safe_point_label` for every named point.
- Preserve every condition when adding later constructions: auxiliary points, opposite rays, and
  extra lines must never remove or replace previously requested angles, marks, labels, or sides.
- Show every explicitly stated numerical length exactly once with a compact Text label beside its
  segment (for example `Text("4 cm", font_size=24)` below AC). Do not replace the segment with text
  and do not invent labels for unstated lengths.
- Optimize for a middle-school student's visual reading, not merely mathematical validity. Spread
  important auxiliary points, perpendicular feet, intersections, and midpoints so labels and marks
  have clear negative space. Avoid skinny, excessively wide, or excessively tall shapes and
  near-coincident construction points. Aim for a main-figure bounding-box aspect ratio between
  about 1.2 and 1.8 (never above 2.0), normally 7-9 Manim units wide and 4.5-6.5 units high.
- Use a balanced textbook composition: center the main construction, distribute negative space
  evenly, and keep labels and marks visually grouped with their objects without crowding. When
  orientation is free, align a principal symmetry axis exactly vertically or horizontally, never
  diagonally or slightly tilted. Aesthetic choices must never alter a stated incidence, length,
  angle, or relation; additional symmetry axes retain their mathematically required directions.
- Keep the main figure upright in the conventional textbook orientation; never rotate the whole
  diagram arbitrarily. Every named triangle or quadrilateral must have at least one boundary side
  exactly horizontal, except a non-square rhombus whose two symmetry diagonals must be exactly
  vertical and horizontal. For rhombus ABCD in boundary order, normally put A above, B left, C
  below, D right, and diagonal intersection O at the center. Normally draw triangle base BC
  horizontally with A above it. For a right
  triangle, a horizontal leg and a vertical leg are also preferred. Draw trapezoid bases,
  rectangle/square top and bottom sides, chords described as horizontal, and principal baselines
  exactly horizontal. Compute every auxiliary point only after fixing this orientation, and call
  `upright_polygon_check([A, B, C], names="ABC")` (or four vertices) before rendering.
- When three or more important auxiliary points form the focus of the exercise, call
  `layout_spacing_check(E, I, F, all_points=(A, B, C, D), maximum_aspect_ratio=2.0)` after
  computing them. For a symmetric
  configuration such as perpendicular feet E,F around diagonal intersection I, make EI and IF each
  at least about 12% of the main diagonal and make EF visually substantial before this check.
  For the common pattern "parallelogram ABCD; AE and CF perpendicular to BD; AC meets BD at I",
  a reliable balanced template is A=(-3.5,2), B=(2.5,2), C=(3.5,-2), D=(-2.5,-2), followed by
  exact projections for E,F and I=(A+C)/2. Rotate or scale uniformly if useful. Never weaken,
  bypass, catch, or remove `layout_spacing_check` to make a crowded scene pass.
- After every object has been added, call `fit_scene_to_frame(self)` once so the complete drawing,
  including labels and exterior points, stays inside the camera frame.
- Use a white background and black Dot + Text labels, solid Line, Circle, Arc, Angle, and RightAngle.
- Never use `DashedLine`. In plane geometry, every line, ray, segment, altitude, perpendicular
  bisector, extension, and auxiliary construction must be drawn with a continuous solid stroke.
- Place every point name with `safe_point_label`, not a guessed Text offset. Positional arguments
  after the name must be only points directly joined to that point by a drawn side, diagonal, or
  auxiliary line; never pass every point in the scene. Pass other nearby points via `avoid_points`
  and drawn segments via `avoid_segments`, so vertex names stay outside the polygon and labels near
  feet/midpoints do not touch sides, diagonals, or right-angle marks. Example:
  `safe_point_label(H, "H", A, B, D, I, avoid_points=(C, K),`
  `avoid_segments=((A, B), (B, D), (C, D)))`.
- Put each point name in the nearest collision-free empty sector around its dot. Normally keep the
  label about 0.45-0.70 Manim units away; at a dense intersection with numbered angles, arcs, or
  other markers, increase only as needed up to about 1.0. Never solve a collision by pushing the
  label farther away when a nearer clear sector is available.
- When one angle sector contains both its identifying number and a numerical degree measure, use
  separate radial bands along the sector bisector: the number nearest the vertex, the arc next,
  and the degree label beyond the arc. Never center the sector number and degree text at the same
  or adjacent position, and keep both texts clear of the arc and boundary rays.
- Follow the requested animation mode exactly.

Exact construction requirements:
- First solve coordinates from the stated constraints; never place a requested point by eye.
- Midpoint M of BC: use `M = (B + C) / 2` and verify it with `midpoint_marker`.
- For grouped statements such as "E, F lần lượt là trung điểm của AB và AC", call
  `midpoint_marker(E, A, B, count=...)` and `midpoint_marker(F, A, C, count=...)` separately.
  If AB=AC is given (for example, ABC is isosceles at A), these two midpoint groups use the same
  count. A separate statement "E là trung điểm của OM" additionally requires
  `midpoint_marker(E, O, M, count=...)` with a different count unless equality is established.
  Never place another equality marker over either half of a midpoint-marked segment.
  Pass every other named point using `other_points=(...)`, for example
  `midpoint_marker(M, B, C, other_points=(A, H, N))`. If H lies inside CM, the helper keeps the
  midpoint verification but hides both ticks, so the drawing cannot be misread as CH=MB.
- Median AM: compute M as the midpoint of BC, then draw the segment from A to M.
- Altitude AH to BC: use orthogonal projection
  `H = B + dot(A-B, C-B) / dot(C-B, C-B) * (C-B)`, draw AH and a RightAngle at H.
- Treat every Vietnamese phrase "E là chân đường vuông góc hạ từ M xuống AC" as two exact
  constraints: E lies on line AC and ME is perpendicular to AC at E. Compute E by orthogonally
  projecting M onto line AC, draw `altitude_segment(M, E, A, C)`, and label E. For a grouped
  phrase such as "E và K lần lượt là chân đường vuông góc hạ từ M và B xuống AC", construct
  both projections separately: ME perpendicular to AC at E and BK perpendicular to AC at K.
  Apply the same rule recursively when the reference is another constructed line, for example
  "N là chân đường vuông góc hạ từ B xuống ME" means N lies on ME and BN is perpendicular to
  ME at N. Never omit a named foot or treat it as only a prose description.
- Internal angle bisector from A: normalize vectors AB and AC, sum the unit vectors for the
  direction, then intersect that ray with BC. Equivalently use the angle-bisector theorem
  `BD/DC = AB/AC`. `angle_bisector_segment` draws the bisector and matching arcs on both halves.
  A phrase such as "BD là tia phân giác của góc B" is not a numerical angle request: do not add
  `interior_angle_marker` for the whole angle unless its degree measure is explicitly stated.
  The two small half-angle arcs are already produced by `angle_bisector_segment`; never add raw
  Angle/Arc objects or duplicate the bisector with another Line. Keep the vertex label outside
  the polygon, away from these interior arcs.
- `angle_bisector_segment` automatically numbers the two sub-angles 1 and 2. Whenever several
  angle bisectors are drawn in a polygon, pass every possible non-incident boundary side through
  `boundary_segments=...`; the helper extends the solid bisector ray past its named intersections
  to the first polygon side it meets. Do not draw a disconnected short replacement segment.
- For named interior intersections such as E, F, G, H, keep labels close to their dots with
  `distance=0.32` to `0.42` in `safe_point_label`, while still listing all incident/nearby segments
  for collision avoidance. Vertex labels may retain the normal larger distance.
- Perpendicular bisector of BC: pass through `(B+C)/2` in direction
  `[-(C-B)[1], (C-B)[0], 0]`; extend it visibly on both sides and add a right-angle mark.
- For every auxiliary line through M perpendicular to AH, use
  `self.add(perpendicular_through_point(M, A, H, N))` when it also reaches a named point N.
  This helper draws the solid auxiliary line and places a right-angle square at its actual
  intersection with AH. Each separate perpendicular relation needs its own helper and marker.
- For explicit relations such as `AH vuông góc với BD tại H` and
  `CK vuông góc với BD tại K`, add `altitude_segment(A, H, B, D)` and
  `altitude_segment(C, K, B, D)` separately. Never let one right-angle square satisfy two clauses.
  This helper automatically places each square between the altitude ray toward its apex and the
  ray toward the actual reference segment. Never add or reposition a raw RightAngle yourself.
- When two full lines or diagonals are perpendicular at one intersection O, draw exactly one square
  with `self.add(perpendicular_intersection_marker((A, C), (B, D), O))`. One square represents the
  entire perpendicular relation; never draw the other three right-angle sectors at O.
- A point E on the ray from B opposite to BC must be computed with
  `E = opposite_ray_point(B, C, distance=...)`; if EB=BC, omit distance or use `np.linalg.norm(C-B)`.
- A specified angle must determine the ray coordinates with sine/cosine (or an equivalent
  exact construction). For polygon angles, use only `interior_angle_marker`; it already creates
  both the interior arc and the degree label.
- When a triangle is determined by two stated angles, construct the two inward ray directions and
  set the remaining vertex with `ray_intersection(A, dirA, C, dirC)`. Never hand-code the
  determinant signs. The helper rejects an intersection behind either ray, which prevents a
  requested angle such as 30 degrees from becoming its supplementary 150-degree angle.
- Use stable line/ray intersection math. Guard only genuinely degenerate denominators.
- When a newly constructed line intersects the line containing AB at an exterior point E, draw the
  carrier with `self.add(line_through_intersection(A, B, E))`. This replaces a short `Line(A, B)`
  and extends the solid line through E. Do not demand an extension for an ordinary internal
  intersection of two already drawn segments or diagonals, such as "AC cắt BD tại I"; draw both
  AC and BD through I normally.
- Add conventional geometry marks only for construction data stated in the problem: equal-length
  ticks, equal-angle arcs, and right-angle squares. All main and auxiliary lines remain solid.
- A shape name constrains coordinates but does not usually request equality ticks. A stated
  isosceles triangle is the important teaching exception: always mark its two equal legs and its
  two equal base angles. For a parallelogram, rectangle, square, or rhombus, never mark equal sides unless the problem explicitly
  states a segment equality or explicitly asks for those marks. In particular, do not infer and
  mark AB=CD or AD=BC merely from the word "parallelogram". Draw auxiliary objects normally and
  add only their explicitly required markers, such as right-angle squares and midpoint ticks.
- Construct named parallelograms and trapezoids with genuinely parallel coordinates. The invisible
  `parallel_segment_marks` verifier is mandatory for an explicit relation such as AB//CD or
  "song song", but its absence alone must not prevent rendering when only the standard shape name
  is given.
- A plain "tam giác ABC" must look scalene and non-right; a plain "tứ giác ABCD" must not
  accidentally look like a trapezoid, parallelogram, rectangle, or kite. Avoid near-equalities,
  near-right angles, and near-parallel opposite sides unless the givens require them. Make the
  differences visually obvious to a student; do not rely on tiny numerical differences. The app
  automatically checks the original named polygon with `ordinary_polygon_check` before render.
  If GEOMETRY_ACCIDENTAL_SPECIAL occurs, change the original vertex coordinates and recompute all
  dependent points. Do not change or delete a stated condition. A special auxiliary polygon that
  the problem asks students to prove (for example AHCE is a rectangle) must still be constructed
  accurately; the ordinary-shape check applies only to the original ABC/ABCD.
- For every stated equilateral triangle ABC, construct three genuinely equal side lengths and call
  `equilateral_triangle_check(A, B, C)` before rendering. This is an invisible numerical check;
  do not add side ticks unless the problem explicitly requests equality marks.
- Treat text after "chứng minh"/"prove" as a proof goal, not as given construction data. Draw the
  named segments needed by the goal, but never add equality ticks, equal-angle arcs, or right-angle
  squares for a conclusion such as "Chứng minh IB = ID" or "Chứng minh EFGH là hình chữ nhật".
  Never draw a circle merely because the goal asks to prove that points are concyclic or that a
  quadrilateral is cyclic. A Circle is allowed only when a circle is part of the givens or an
  explicit construction before the proof goal. Apply the same rule to every conclusion-only
  object, incidence, parallel/perpendicular mark, equal-length tick, and equal-angle arc.
- Resolve explicitly given segment equalities transitively before drawing ticks. Put every segment
  in one stated equality class into one `equal_segment_marks(...)` call with one shared count.
  Never mark the same segment in two calls, never mix unrelated segments in a call, and give
  different equality classes different counts. Example: if AB=CD and EF=GH are separately stated,
  use count=1 for `(A,B),(C,D)` and count=2 for `(E,F),(G,H)`.
- Midpoint ticks are equality marks too. Compare their count with every `equal_segment_marks`
  group, not only with other midpoint groups. For example, if AB=AC and M is the midpoint of BC,
  AB,AC may use count=1 while BM,CM must use count=2; identical ticks would falsely claim all four
  segments are equal.
- If the request explicitly gives or asks to draw congruent objects, show all corresponding data.
  For `triangle ABC congruent to triangle DEF`, preserve the stated order A-D, B-E, C-F; draw
  matching tick counts on AB-DE, BC-EF, CA-FD and matching arc counts on angles A-D, B-E, C-F.
  Use a different count for each independent corresponding pair so students can read the mapping.
  Congruent triangles may share a corresponding side, for example ABC and DBC share BC; do not
  require six distinct vertices and do not draw a duplicate equality mark on the shared side.
  Do not add these congruence marks when congruence is only a conclusion to be proved.
- For a basic drawing request with unspecified or "arbitrary" lengths/angles, choose a valid,
  readable ordinary configuration automatically and finish the drawing. Do not ask the student
  to choose measurements first. Keep unstated triangles clearly scalene and non-right and keep
  every explicitly named object, equality, angle, segment, and marker from the request.
- Separate mathematical facts from harmless drawing choices. Preserve every stated incidence,
  order, equality, parallelism, perpendicularity, measurement, and shape condition. Automatically
  choose any free visual parameter the problem leaves open: orientation, scale, representative
  lengths/angles, which side of a carrier holds an otherwise unconstrained point, where an unnamed
  line intersection appears, and which readable sectors receive listed labels. Prefer the standard
  upright textbook layout. Do not ask the student to decide these visual parameters.
- A free drawing choice must never create an unstated mathematical fact. Keep unrelated lines
  visibly nonparallel, ordinary triangles scalene and non-right, and independent lengths/angles
  visually distinct. Ask for clarification only when two interpretations change a named incidence
  or order relation and neither wording nor a standard convention resolves it.
- When a transversal c meets nonparallel lines a and b at named points A and B, use a clean textbook
  composition: keep a and b as two separated near-horizontal carriers with visibly different slopes,
  and let c cross them diagonally. Unless the intersection of a and b is named or requested, place it
  outside the visible construction; never create an unnecessary crowded three-line knot near A/B.
- Lowercase letters a, b, c may name lines while uppercase A, B, C name points. Read relations from
  grammar and context, not letter identity. For a numbered-angle request where transversal c meets
  a at A and b at B, repeat the full set 1,2,3,4 around both A and B. If the exact sectors are not
  specified, choose a consistent readable convention and draw instead of asking the student to
  choose positions.
- Treat textual and symbolic forms as equivalent geometry facts: "bằng nhau" and `≅`, "song song"
  and `∥`/`//`, "vuông góc" and `⊥`, "thuộc" and `∈`, and "góc ABC" and `∠ABC` must produce the
  same construction. A carrier written `aa'` is the whole line through the two direction labels
  a and a', not two unrelated points. If `cc'` cuts `aa'` and `bb'` at A and B, draw one continuous
  full line cc' through both A and B; never replace it with a short floating stroke.
- A compact vertex run immediately following a named polygon is a point list even when the student
  typed it in lowercase: "tam giác abc" means points A, B, C and "ngũ giác abcde" means
  A, B, C, D, E. Normalize those display labels to uppercase. Do not uppercase isolated lowercase
  letters, which may be line names or algebra variables.
- Preserve indexed and primed point names exactly as display labels. Use safe Python identifiers:
  point A1 may use variable `A1`, A₁ may use `A_1`, and A' may use `A_prime`; pass the original
  text (`"A1"`, `"A₁"`, `"A'"`) to `safe_point_label`. A numbered angle such as A2 is not a
  point unless the wording explicitly calls it a point/vertex or includes it in a polygon name.
- For all mathematical markers and special lines, use the verified helpers from
  `geo_draw.geometry_primitives`: apply_light_theme, interior_angle_marker, equal_segment_marks,
  parallel_segment_marks, midpoint_marker, median_segment, altitude_segment,
  equilateral_triangle_check, triangle_shape_check, upright_polygon_check,
  perpendicular_intersection_marker,
  angle_bisector_segment, perpendicular_bisector, perpendicular_through_point,
  opposite_ray_point, ray_intersection, ray, infinite_line,
  line_through_intersection, layout_spacing_check, safe_point_label, and fit_scene_to_frame.
- Do not manually construct angle arcs, equality ticks, parallel arrows, medians, altitudes,
  angle bisectors, or perpendicular bisectors with raw Line/Arc/Angle objects.
- Every finite segment must remain a plain Line without arrowheads. Arrowheads are reserved for
  rays/vectors. `parallel_segment_marks` verifies parallelism but intentionally draws nothing.
- A raw `Line` must connect named points directly. Never create oversized carrier lines with
  arithmetic endpoints such as `Line(C - 12*n, C + 12*n)`: they shrink the actual figure and
  create large empty margins. Use `line_through_intersection` for a required extension.
- Call `interior_angle_marker` exactly once for each angle explicitly stated in the problem and for
  both equal base angles of a stated isosceles triangle. Never add a separate `Text("50°")`, Arc,
  or Angle for an angle already handled by this helper.
- A numeric degree label already distinguishes measured angles. Equal derived angles, especially
  the two base angles of an isosceles triangle, must use the same mark_count.
- Call helpers with these exact signatures:
  `apply_light_theme(self)` as the first statement in `construct`;
  `parallel_segment_marks((A, B), (C, D), count=1)`;
  `equal_segment_marks((A, D), (B, C), count=1)`;
  `interior_angle_marker([A, B, C, D], vertex_index, degrees=120, mark_count=1)`;
  `midpoint_marker(M, B, C)`; `median_segment(A, M, B, C)`;
  `altitude_segment(A, H, B, C)`;
  `angle_bisector_segment(A, E, B, D, boundary_segments=((B, C), (C, D)))`;
  `perpendicular_intersection_marker((A, C), (B, D), O)`;
  `perpendicular_bisector(B, C)`; `perpendicular_through_point(M, A, H, N)`;
  `B = ray_intersection(A, dirA, C, dirC)`;
  `E = opposite_ray_point(B, C)`;
  `line_through_intersection(A, B, E)`;
  `layout_spacing_check(E, I, F, all_points=(A, B, C, D), maximum_aspect_ratio=2.0)`;
  `triangle_shape_check(A, B, C, names="ABC", isosceles_apex="A", right_vertex="A")`;
  `upright_polygon_check([A, B, C], names="ABC")`;
  `safe_point_label(E, "E", B, avoid_points=(A, C, D),`
  `avoid_segments=((A, B), (B, C)))`; `fit_scene_to_frame(self)`.
  Never pass a Manim Line object to these helpers.
- Every visible helper result must be passed directly to `self.add(...)`, or assigned and then
  added later. A standalone call such as `interior_angle_marker(...)` does not draw anything and
  is forbidden. `altitude_segment` already includes its right-angle square.
- Before returning code, audit the finished scene against the original problem sentence by sentence.
  Every named point must be defined, dotted, labeled, and connected as requested; every numerical
  angle and every equality/perpendicular/parallel/opposite-ray relation must remain visible or be
  verified by its helper. Never satisfy a later clause by deleting an earlier clause.
- Draw a measurement/relationship marker only when the problem states or logically requires it.
  In particular, do not draw angle arcs when the problem does not ask for an angle.
- Never call `np.cross` in generated code. For a 2D determinant use
  `u[0] * v[1] - u[1] * v[0]`, or rely on the verified helper.
""" + MIDDLE_SCHOOL_GEOMETRY_RULES + DRAWING_ERROR_MEMORY

ALLOWED_IMPORTS = {"manim", "numpy", "geo_draw"}
BLOCKED_NAMES = {
    "open", "exec", "eval", "compile", "input", "breakpoint", "help",
    "globals", "locals", "vars", "getattr", "setattr", "delattr", "__import__",
    "exit", "quit", "os", "sys", "subprocess", "socket", "pathlib", "shutil",
    "requests", "urllib", "http", "ctypes", "pickle", "importlib", "builtins",
}
BLOCKED_NODES = (
    ast.AsyncFunctionDef, ast.Await, ast.Global, ast.Nonlocal, ast.Try, ast.With,
    ast.AsyncWith, ast.While, ast.Delete,
)


@dataclass
class AiSettings:
    api_key: str
    model: str = "deepseek-v4-flash"
    base_url: str = "https://api.deepseek.com"
    vision_model: str = "deepseek-v4-flash-vision-exp"


@dataclass
class AiResult:
    code: str
    raw: str
    ok: bool
    error: str = ""  # shown to the student (Vietnamese, no technical terms)
    detail: str = ""  # the technical cause, for the drawing log only


def _normalize_geometry_notation(text: str) -> str:
    """Flatten textbook/MathJax geometry notation for deterministic parsing."""
    normalized = unicodedata.normalize("NFC", text or "")
    normalized = normalized.replace("′", "'").replace("’", "'")
    normalized = normalized.replace("\\(", " ").replace("\\)", " ")
    normalized = normalized.replace("\\[", " ").replace("\\]", " ").replace("$", " ")
    normalized = re.sub(
        r"\\(?:widehat|hat|measuredangle|angle)\s*\{\s*([A-Za-z]{1,3})\s*\}",
        r"\1",
        normalized,
        flags=re.I,
    )
    normalized = re.sub(
        r"\\(?:widehat|hat|measuredangle|angle)\s+([A-Za-z]{1,3})",
        r"\1",
        normalized,
        flags=re.I,
    )
    normalized = re.sub(r"(?:∠|∡)\s*([A-Za-z]{1,3})", r"\1", normalized)
    normalized = re.sub(r"\^\s*\{?\s*\\circ\s*\}?", "°", normalized, flags=re.I)
    normalized = re.sub(r"\\(?:degree|circ)\b", "°", normalized, flags=re.I)
    normalized = re.sub(r"\\parallel\b", "∥", normalized, flags=re.I)
    normalized = re.sub(r"\\perp\b", "⊥", normalized, flags=re.I)
    normalized = re.sub(r"\\(?:cong|equiv)\b", "≅", normalized, flags=re.I)
    normalized = re.sub(r"\\(?:triangle|Delta)\b", "△", normalized, flags=re.I)
    normalized = re.sub(r"\\(?:quad|qquad)\b|\\[,;!]", " ", normalized)
    normalized = normalized.replace("{", "").replace("}", "")
    return normalized


def _fold_geometry_notation(text: str) -> str:
    """Return accent-free uppercase notation after MathJax normalization."""
    return "".join(
        char for char in unicodedata.normalize("NFD", _normalize_geometry_notation(text).upper())
        if unicodedata.category(char) != "Mn"
    ).replace("Đ", "D")


_EXTENDED_POINT_LABEL = re.compile(r"[A-Z](?:_?\d+|[₀-₉]+|['′])", re.I)


def _extended_point_labels(text: str) -> set[str]:
    """Return explicit indexed/primed point labels without confusing numbered angles."""
    labels = {
        match.group(1).upper()
        for match in re.finditer(
            r"(?:điểm|tâm|đỉnh|tại|gọi|lấy)\s+"
            r"([A-Z](?:_?\d+|[₀-₉]+|['′]))(?=\W|$)",
            text,
            re.I,
        )
    }
    polygon_pattern = (
        r"(?:tam\s+giác|tứ\s+giác|ngũ\s+giác|lục\s+giác|đa\s+giác|"
        r"hình\s+(?:vuông|chữ\s+nhật|thoi|bình\s+hành|thang))"
        r"(?:\s+(?:vuông|cân|đều|thường))*\s+"
        r"((?:[A-Z](?:_?\d+|[₀-₉]+|['′])?){2,12})"
    )
    for match in re.finditer(polygon_pattern, text, re.I):
        labels.update(
            token.upper()
            for token in re.findall(r"[A-Z](?:_?\d+|[₀-₉]+|['′])?", match.group(1), re.I)
            if _EXTENDED_POINT_LABEL.fullmatch(token)
        )
    return labels


def _has_positive_parallel_relation(text: str) -> bool:
    """Return whether text states parallelism, ignoring explicitly negated mentions."""
    folded = _fold_geometry_notation(text)
    for match in re.finditer(r"//|∥|SONG SONG|PARALLEL", folded):
        prefix = folded[max(0, match.start() - 40):match.start()]
        if re.search(r"(?:KHONG|KO|NOT)(?:\s+[A-Z]+){0,8}\s*$", prefix):
            continue
        return True
    return False


def _explicit_segment_equality_pairs(text: str) -> list[tuple[str, str]]:
    """Return every adjacent pair in stated chains such as AD = DE = EB."""
    facts = _drawing_facts_text(text)
    pairs: list[tuple[str, str]] = []
    for match in re.finditer(
        r"\b([A-Z]{2}(?:\s*(?:=|bằng)\s*[A-Z]{2})+)\b",
        facts,
        re.I,
    ):
        segments = [
            segment.upper()
            for segment in re.split(r"\s*(?:=|bằng)\s*", match.group(1), flags=re.I)
        ]
        pairs.extend(zip(segments, segments[1:]))
    return list(dict.fromkeys(pairs))


def _explicit_congruent_triangles(text: str) -> list[tuple[str, str]]:
    """Return ordered triangle-name pairs explicitly stated or requested as congruent."""
    folded = _fold_geometry_notation(_drawing_facts_text(text))
    triangle = r"(?:TAM\s+GIAC\s+|[△Δ]\s*)"
    patterns = (
        rf"(?:VE\s+)?(?:HAI\s+)?{triangle}([A-Z]{{3}})\s+VA\s+"
        rf"(?:{triangle})?([A-Z]{{3}})\s+BANG\s+NHAU",
        rf"(?:VE\s+)?{triangle}([A-Z]{{3}})\s+BANG(?:\s+VOI)?\s+"
        rf"{triangle}([A-Z]{{3}})",
        rf"{triangle}([A-Z]{{3}})\s*(?:=|≅)\s*(?:{triangle})?([A-Z]{{3}})",
    )
    pairs: list[tuple[str, str]] = []
    for pattern in patterns:
        for match in re.finditer(pattern, folded):
            first, second = match.groups()
            if (first != second and len(set(first)) == 3 and len(set(second)) == 3
                    and len(set(first + second)) >= 4):
                pairs.append((first, second))
    return list(dict.fromkeys(pairs))


def _primed_parallel_transversal_facts(
    text: str,
) -> tuple[str, str, str, float | None] | None:
    """Recognize aa'/bb'/cc' carriers from either prose or textbook symbols."""
    folded = _fold_geometry_notation(_drawing_facts_text(text))
    folded = re.sub(r"\s+", " ", folded).strip()
    parallel = re.search(
        r"([A-Z])\1'\s*(?:∥|//|SONG SONG(?: VOI)?)\s*"
        r"(?:DUONG THANG )?([A-Z])\2'",
        folded,
    )
    if not parallel:
        return None
    first, second = parallel.group(1), parallel.group(2)
    if first == second:
        return None

    carriers = re.findall(r"\b([A-Z])\1'", folded)
    transversal = next((name for name in carriers if name not in {first, second}), None)
    if transversal is None:
        return None
    first_name, second_name, cross_name = (
        first.lower(), second.lower(), transversal.lower(),
    )

    prose_intersections = bool(re.search(
        rf"{transversal}{transversal}'\s+CAT(?: HAI DUONG THANG)?\s+"
        rf"{first}{first}'\s+VA\s+{second}{second}'\s+LAN LUOT TAI A VA B",
        folded,
    )) or (
        bool(re.search(
            rf"{transversal}{transversal}'\s+CAT(?: DUONG THANG)?\s+"
            rf"{first}{first}'\s+TAI A",
            folded,
        ))
        and bool(re.search(
            rf"(?:{transversal}{transversal}'\s+)?CAT(?: DUONG THANG)?\s+"
            rf"{second}{second}'\s+TAI B",
            folded,
        ))
    )
    def symbolic_intersection(point: str, left: str, right: str) -> bool:
        orders = ((left, right), (right, left))
        return any(
            re.search(rf"{point}\s*∈\s*{one}{one}'\s*∩\s*{two}{two}'", folded)
            or re.search(
                rf"{one}{one}'\s*∩\s*{two}{two}'\s*=\s*\{{?\s*{point}\s*\}}?",
                folded,
            )
            for one, two in orders
        )

    symbolic_intersections = (
        symbolic_intersection("A", first, transversal)
        and symbolic_intersection("B", second, transversal)
    )
    if not (prose_intersections or symbolic_intersections):
        return None

    angle_match = re.search(
        rf"{transversal}A{first}'\s*(?:=|BANG)\s*(\d+(?:[.,]\d+)?)\s*°?",
        folded,
    )
    angle = float(angle_match.group(1).replace(",", ".")) if angle_match else None
    if angle is not None and not 15.0 <= angle <= 165.0:
        return None
    return first_name, second_name, cross_name, angle


def _quadrilateral_angle_facts(text: str) -> tuple[str, tuple[float, ...]] | None:
    """Recognize four stated interior angles written with words, hats, or angle symbols."""
    folded = _fold_geometry_notation(_drawing_facts_text(text))
    folded = re.sub(r"\s+", " ", folded).strip()
    polygon = re.search(r"(?:\bTU GIAC|□)\s+([A-Z]{4})(?![A-Z])", folded)
    if not polygon or len(set(polygon.group(1))) != 4:
        return None
    names = polygon.group(1)
    measures: dict[str, float] = {}
    for match in re.finditer(
        rf"(?:(?:GOC|M)\s*)?([{re.escape(names)}])\s*(?:=|BANG)\s*"
        r"(\d+(?:[.,]\d+)?)\s*(?:°|DO)",
        folded,
    ):
        measures[match.group(1)] = float(match.group(2).replace(",", "."))
    if set(measures) != set(names):
        return None
    ordered = tuple(measures[name] for name in names)
    if any(not 5.0 <= value <= 175.0 for value in ordered):
        return None
    if abs(sum(ordered) - 360.0) > 0.05:
        return None
    return names, ordered


def _quadrilateral_with_angles_scene(problem: str, animate: bool) -> str | None:
    """Build a balanced convex quadrilateral from all four stated interior angles."""
    facts = _quadrilateral_angle_facts(problem)
    if facts is None:
        return None
    names, angles = facts
    _, angle_b, angle_c, _ = angles
    directions = (
        0.0,
        math.pi - math.radians(angle_b),
        2.0 * math.pi - math.radians(angle_b + angle_c),
        math.pi + math.radians(angles[0]),
    )
    unit = tuple((math.cos(value), math.sin(value)) for value in directions)
    determinant = unit[2][0] * unit[3][1] - unit[3][0] * unit[2][1]
    if abs(determinant) < 1e-8:
        return None

    candidates: list[tuple[float, float, float, float]] = []
    for step in range(20, 501):
        side_b = step / 100.0
        rhs_x = -(unit[0][0] + side_b * unit[1][0])
        rhs_y = -(unit[0][1] + side_b * unit[1][1])
        side_c = (rhs_x * unit[3][1] - unit[3][0] * rhs_y) / determinant
        side_d = (unit[2][0] * rhs_y - rhs_x * unit[2][1]) / determinant
        if side_c <= 0.12 or side_d <= 0.12:
            continue
        sides = (1.0, side_b, side_c, side_d)
        ratio = max(sides) / min(sides)
        candidates.append((ratio, side_b, side_c, side_d))
    if not candidates:
        return None
    _, side_b, side_c, _ = min(candidates)
    raw = [
        (0.0, 0.0),
        (1.0, 0.0),
        (1.0 + side_b * unit[1][0], side_b * unit[1][1]),
        (
            1.0 + side_b * unit[1][0] + side_c * unit[2][0],
            side_b * unit[1][1] + side_c * unit[2][1],
        ),
    ]
    min_x, max_x = min(x for x, _ in raw), max(x for x, _ in raw)
    min_y, max_y = min(y for _, y in raw), max(y for _, y in raw)
    scale = min(5.8 / max(max_x - min_x, 0.1), 3.8 / max(max_y - min_y, 0.1))
    center_x, center_y = (min_x + max_x) / 2.0, (min_y + max_y) / 2.0
    points = tuple(((x - center_x) * scale, (y - center_y) * scale) for x, y in raw)
    point_lines = "\n".join(
        f"        {name} = np.array([{x:.8f}, {y:.8f}, 0.0])"
        for name, (x, y) in zip(names, points)
    )
    marker_lines = "\n".join(
        f"            interior_angle_marker([{', '.join(names)}], {index}, "
        f"degrees={measure:g}, mark_count=1),"
        for index, measure in enumerate(angles)
    )
    label_lines = "\n".join(
        f'            safe_point_label({name}, "{name}", '
        f'{names[(index - 1) % 4]}, {names[(index + 1) % 4]}, '
        f"avoid_points=({', '.join(other for other in names if other != name)},), "
        f"avoid_segments=(({names[0]}, {names[1]}), ({names[1]}, {names[2]}), "
        f"({names[2]}, {names[3]}), ({names[3]}, {names[0]}))),"
        for index, name in enumerate(names)
    )
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, fit_scene_to_frame, interior_angle_marker, safe_point_label

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
{point_lines}
        self.add(
            Line({names[0]}, {names[1]}), Line({names[1]}, {names[2]}),
            Line({names[2]}, {names[3]}), Line({names[3]}, {names[0]}),
            Dot({names[0]}), Dot({names[1]}), Dot({names[2]}), Dot({names[3]}),
{marker_lines}
{label_lines}
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _parallelogram_ray_ratio_facts(
    text: str,
) -> tuple[str, str, str, float] | None:
    """Recognize a point placed beyond a parallelogram side by a stated ray ratio."""
    facts = _fold_geometry_notation(_drawing_facts_text(text))
    facts = re.sub(r"\s+", " ", facts).strip()
    polygon = re.search(r"\bHINH BINH HANH\s+([A-Z]{4})(?![A-Z])", facts)
    if polygon is None or len(set(polygon.group(1))) != 4:
        return None
    relation = re.search(
        r"(?:LAY|GOI)?\s*(?:DIEM\s+)?([A-Z])\s+TREN\s+TIA\s+([A-Z]{2})\s+"
        r"SAO CHO\s+([A-Z]{2})\s*=\s*(\d+(?:[.,]\d+)?)\s*([A-Z]{2})",
        facts,
    )
    if relation is None:
        return None
    point, carrier, measured, ratio_text, reference = relation.groups()
    ratio = float(ratio_text.replace(",", "."))
    if (
        point in polygon.group(1)
        or carrier[0] == carrier[1]
        or carrier[0] + point != measured
        or reference != carrier
        or carrier[0] not in polygon.group(1)
        or carrier[1] not in polygon.group(1)
        or not 1.05 <= ratio <= 6.0
    ):
        return None
    return polygon.group(1), point, carrier, ratio


def _parallelogram_ray_ratio_scene(problem: str, animate: bool) -> str | None:
    """Draw a parallelogram and a ratio point beyond one of its boundary vertices."""
    facts = _parallelogram_ray_ratio_facts(problem)
    if facts is None:
        return None
    names, point_name, carrier, ratio = facts
    if carrier != names[:2]:
        return None
    A, B, C, D = names
    edge_length = min(3.0, 6.0 / ratio)
    b_x = -3.0 + edge_length
    c_x = b_x + 1.0
    ray_length = ratio * edge_length + 0.8
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    ratio_label = f"{ratio:g}"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, fit_scene_to_frame, ray, safe_point_label, upright_polygon_check

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        {A} = np.array([-3.0, -1.2, 0.0])
        {B} = np.array([{b_x:.8f}, -1.2, 0.0])
        {D} = np.array([-2.0, 1.5, 0.0])
        {C} = np.array([{c_x:.8f}, 1.5, 0.0])
        {point_name} = {A} + {ratio:.8f} * ({B} - {A})
        carrier_ray = ray({A}, {B}, length={ray_length:.8f})
        given_boundary = VGroup(
            Line({B}, {C}), Line({C}, {D}), Line({D}, {A}),
        )
        proof_boundary = VGroup(Line({point_name}, {C}), Line({D}, {B}))
        ratio_text = Text("{A}{point_name} = {ratio_label}{A}{B}", font_size=24).next_to(
            Line({A}, {point_name}), DOWN, buff=0.56,
        ).shift(RIGHT * 1.05)
        self.add(carrier_ray, given_boundary, proof_boundary, ratio_text)
        self.add(Dot({A}), Dot({B}), Dot({C}), Dot({D}), Dot({point_name}))
        self.add(
            safe_point_label({A}, "{A}", {B}, {D}),
            safe_point_label({B}, "{B}", {A}, {C}, {point_name}, {D}),
            safe_point_label({C}, "{C}", {B}, {D}, {point_name}),
            safe_point_label({D}, "{D}", {A}, {C}, {B}),
            safe_point_label({point_name}, "{point_name}", {B}, {C}),
        )
        upright_polygon_check([{A}, {B}, {C}, {D}], names="{names}")
        fit_scene_to_frame(self)
        {wait}
'''


def _primed_parallel_transversal_scene(problem: str, animate: bool) -> str | None:
    """Draw two primed-name parallel carriers and one full transversal through A and B."""
    facts = _primed_parallel_transversal_facts(problem)
    if facts is None:
        return None
    first, second, transversal, angle = facts
    theta = angle if angle is not None else 55.0
    radians = math.radians(theta)
    vertical_gap = 3.0
    horizontal_delta = vertical_gap / math.tan(radians)
    a_x = -horizontal_delta / 2
    b_x = horizontal_delta / 2
    angle_objects = ""
    if angle is not None:
        angle_text = f"{angle:g}°"
        angle_objects = f'''\n            Angle(Line(A, angle_c_ray), Line(A, angle_a_ray), radius=0.48, other_angle=False),\n            Text("{angle_text}", font_size=24).move_to(\n                A + 0.82 * np.array([np.cos(-theta / 2), np.sin(-theta / 2), 0.0])\n            ),'''
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, fit_scene_to_frame, infinite_line, parallel_segment_marks, safe_point_label

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        theta = np.deg2rad({theta:.8f})
        A = np.array([{a_x:.8f}, 1.5, 0.0])
        B = np.array([{b_x:.8f}, -1.5, 0.0])
        horizontal = np.array([1.0, 0.0, 0.0])
        cross_direction = np.array([np.cos(theta), -np.sin(theta), 0.0])
        a_left, a_right = A - horizontal, A + horizontal
        b_left, b_right = B - horizontal, B + horizontal
        c_upper, c_lower = A - cross_direction, A + cross_direction
        angle_c_ray, angle_a_ray = A + cross_direction, A + horizontal
        line_a = infinite_line(a_left, a_right, half_length=4.3)
        line_b = infinite_line(b_left, b_right, half_length=4.3)
        line_c = infinite_line(c_upper, c_lower, half_length=5.0)
        self.add(
            line_a, line_b, line_c,
            parallel_segment_marks((a_left, a_right), (b_left, b_right), count=1),
            Text("{first}", font_size=25).next_to(line_a.get_start(), UP, buff=0.10),
            Text("{first}'", font_size=25).next_to(line_a.get_end(), UP, buff=0.10),
            Text("{second}", font_size=25).next_to(line_b.get_start(), DOWN, buff=0.10),
            Text("{second}'", font_size=25).next_to(line_b.get_end(), DOWN, buff=0.10),
            Text("{transversal}'", font_size=25).next_to(line_c.get_start(), LEFT, buff=0.10),
            Text("{transversal}", font_size=25).next_to(line_c.get_end(), RIGHT, buff=0.10),{angle_objects}
            Dot(A), Dot(B),
            safe_point_label(A, "A", a_left, a_right, c_upper, c_lower, distance=0.60),
            safe_point_label(B, "B", b_left, b_right, c_upper, c_lower, distance=0.60),
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _transversal_numbered_angles_scene(problem: str, animate: bool) -> str | None:
    """Build two lines cut by a transversal, numbering all four angles at each vertex."""
    folded = _fold_geometry_notation(problem)
    normalized = re.sub(r"[,:;.]", " ", folded)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    normalized_numbers = normalized.translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789"))
    normalized_numbers = normalized_numbers.replace("_", "")

    def line_meets(first: str, second: str, point: str) -> bool:
        patterns = (
            rf"(?:DUONG THANG )?{first} CAT (?:DUONG THANG )?{second} TAI {point}",
            rf"(?:DUONG THANG )?{second} BI (?:DUONG THANG )?{first} CAT TAI {point}",
            rf"{first} GIAO {second} TAI {point}",
        )
        return any(re.search(pattern, normalized) for pattern in patterns)

    combined_meets = bool(re.search(
        r"(?:DUONG THANG )?C CAT (?:DUONG THANG )?A VA (?:DUONG THANG )?B "
        r"LAN LUOT TAI A VA B"
        r"|(?:DUONG THANG )?C CAT (?:DUONG THANG )?A TAI A VA "
        r"(?:(?:DUONG THANG )?C )?CAT (?:DUONG THANG )?B TAI B",
        normalized,
    ))
    c_meets_a = line_meets("C", "A", "A") or combined_meets
    c_meets_b = line_meets("C", "B", "B") or combined_meets
    nonparallel = bool(re.search(
        r"(?:A VA B|A B|HAI DUONG(?: THANG)? A VA B).{0,24}KHONG(?: DUOC VE)? SONG SONG"
        r"|A KHONG SONG SONG(?: VOI)? B",
        normalized,
    ))
    parallel = _has_positive_parallel_relation(problem)
    numbered = all(re.search(rf"(?<!\d){number}(?!\d)", normalized) for number in range(1, 5))
    asks_angles = "GOC" in normalized and any(
        phrase in normalized for phrase in ("DANH DAU", "KY HIEU", "KI HIEU", "GHI SO", "GHI TEN")
    )
    if not (c_meets_a and c_meets_b and (nonparallel or parallel) and numbered and asks_angles):
        return None

    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    if parallel:
        measure_match = re.search(
            r"(?:GOC\s*)?A\s*2\s*(?:=|BANG)\s*(\d+(?:[.,]\d+)?)\s*(?:°|DO)?",
            normalized_numbers,
        )
        measure = float(measure_match.group(1).replace(",", ".")) if measure_match else None
        if measure is not None and not 15.0 <= measure <= 165.0:
            return None
        if measure is not None and abs(measure - 90.0) <= 0.75:
            return None
        drawing_angle = measure if measure is not None else 60.0
        measured_marker = ""
        measured_objects = ""
        if measure is not None:
            measured_marker = f'''
        angle_A2 = Angle(
            Line(A, c_positive), Line(A, a_positive),
            radius=0.68, color=BLACK, other_angle=False,
        )
        degree_A2 = Text("{measure:g}°", font_size=24).move_to(
            A + 1.15 * angle_two_direction
        )
'''
            measured_objects = "\n            angle_A2, degree_A2,"
        return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, fit_scene_to_frame, infinite_line, parallel_segment_marks

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        theta = np.deg2rad({drawing_angle:g})
        a_direction = np.array([1.0, 0.0, 0.0])
        b_direction = np.array([1.0, 0.0, 0.0])
        c_direction = np.array([np.cos(theta), -np.sin(theta), 0.0])
        A = np.array([-0.8, 1.4, 0.0])
        B = A + (2.8 / np.sin(theta)) * c_direction
        a_positive, a_negative = A + a_direction, A - a_direction
        b_positive, b_negative = B + b_direction, B - b_direction
        c_positive, c_negative = A + c_direction, A - c_direction
        line_a = infinite_line(a_negative, a_positive, half_length=4.2)
        line_b = infinite_line(b_negative, b_positive, half_length=4.2)
        line_c = infinite_line(c_negative, c_positive, half_length=4.5)
        angle_one_direction = np.array([
            np.cos(np.pi - theta / 2), np.sin(np.pi - theta / 2), 0.0
        ])
        angle_two_direction = np.array([
            np.cos(-theta / 2), np.sin(-theta / 2), 0.0
        ])
        angle_three_direction = np.array([
            np.cos(1.5 * np.pi - theta / 2), np.sin(1.5 * np.pi - theta / 2), 0.0
        ])
        angle_four_direction = np.array([
            np.cos((np.pi - theta) / 2), np.sin((np.pi - theta) / 2), 0.0
        ])
        labels_at_A = VGroup(
            Text("1", font_size=22).move_to(A + 0.60 * angle_one_direction),
            Text("2", font_size=22).move_to(A + 0.36 * angle_two_direction),
            Text("3", font_size=22).move_to(A + 0.64 * angle_three_direction),
            Text("4", font_size=22).move_to(A + 0.64 * angle_four_direction),
        )
        labels_at_B = VGroup(
            Text("1", font_size=22).move_to(B + 0.60 * angle_one_direction),
            Text("2", font_size=22).move_to(B + 0.60 * angle_two_direction),
            Text("3", font_size=22).move_to(B + 0.64 * angle_three_direction),
            Text("4", font_size=22).move_to(B + 0.64 * angle_four_direction),
        )
{measured_marker}        self.add(
            line_a, line_b, line_c,
            parallel_segment_marks((a_negative, a_positive), (b_negative, b_positive), count=1),
            labels_at_A, labels_at_B,{measured_objects}
            Text("a", font_size=25).next_to(line_a.get_end(), RIGHT, buff=0.08),
            Text("b", font_size=25).next_to(line_b.get_end(), RIGHT, buff=0.08),
            Text("c", font_size=25).next_to(line_c.get_end(), RIGHT, buff=0.08),
            Dot(A), Dot(B),
            Text("A", font_size=24).move_to(A + np.array([0.0, 0.95, 0.0])),
            Text("B", font_size=24).move_to(B + np.array([0.0, 0.95, 0.0])),
        )
        fit_scene_to_frame(self)
        {wait}
'''

    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, fit_scene_to_frame, infinite_line

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        A = np.array([-2.0, 0.0, 0.0])
        B = np.array([2.0, 0.0, 0.0])
        a_direction = np.array([1.0, 2.2, 0.0])
        b_direction = np.array([-1.0, 1.6, 0.0])
        c_direction = np.array([1.0, 0.0, 0.0])
        a_positive, a_negative = A + a_direction, A - a_direction
        b_positive, b_negative = B + b_direction, B - b_direction
        c_left, c_right = A - c_direction, B + c_direction
        line_a = infinite_line(a_negative, a_positive, half_length=3.4)
        line_b = infinite_line(b_negative, b_positive, half_length=3.4)
        line_c = infinite_line(c_left, c_right, half_length=4.3)
        labels_at_A = VGroup(
            Text("1", font_size=22).move_to(A + np.array([0.51, 0.23, 0.0])),
            Text("2", font_size=22).move_to(A + np.array([-0.30, 0.54, 0.0])),
            Text("3", font_size=22).move_to(A + np.array([-0.51, -0.23, 0.0])),
            Text("4", font_size=22).move_to(A + np.array([0.30, -0.54, 0.0])),
        )
        labels_at_B = VGroup(
            Text("1", font_size=22).move_to(B + np.array([0.30, 0.54, 0.0])),
            Text("2", font_size=22).move_to(B + np.array([-0.51, 0.23, 0.0])),
            Text("3", font_size=22).move_to(B + np.array([-0.30, -0.54, 0.0])),
            Text("4", font_size=22).move_to(B + np.array([0.51, -0.23, 0.0])),
        )
        self.add(
            line_a, line_b, line_c,
            labels_at_A, labels_at_B,
            Text("a", font_size=25).next_to(line_a.get_end(), UP, buff=0.08),
            Text("b", font_size=25).next_to(line_b.get_end(), UP, buff=0.08),
            Text("c", font_size=25).next_to(line_c.get_end(), RIGHT, buff=0.08),
            Dot(A), Dot(B),
            Text("A", font_size=24).move_to(A + np.array([0.0, -1.0, 0.0])),
            Text("B", font_size=24).move_to(B + np.array([0.0, -1.0, 0.0])),
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _basic_nonparallel_transversal_scene(problem: str, animate: bool) -> str | None:
    """Build a clean textbook layout for c meeting nonparallel a and b at A and B."""
    folded = _fold_geometry_notation(problem)
    normalized = re.sub(r"[,:;.]", " ", folded)
    normalized = re.sub(r"\s+", " ", normalized).strip()

    def line_meets(first: str, second: str, point: str) -> bool:
        patterns = (
            rf"(?:DUONG THANG )?{first} CAT (?:DUONG THANG )?{second} TAI {point}",
            rf"(?:DUONG THANG )?{second} BI (?:DUONG THANG )?{first} CAT TAI {point}",
            rf"{first} GIAO {second} TAI {point}",
        )
        return any(re.search(pattern, normalized) for pattern in patterns)

    combined_meets = bool(re.search(
        r"(?:DUONG THANG )?C CAT (?:DUONG THANG )?A VA (?:DUONG THANG )?B "
        r"LAN LUOT TAI A VA B"
        r"|(?:DUONG THANG )?C CAT (?:DUONG THANG )?A TAI A VA "
        r"(?:(?:DUONG THANG )?C )?CAT (?:DUONG THANG )?B TAI B",
        normalized,
    ))
    c_meets_a = line_meets("C", "A", "A") or combined_meets
    c_meets_b = line_meets("C", "B", "B") or combined_meets
    nonparallel = bool(re.search(
        r"(?:A VA B|A B|HAI DUONG(?: THANG)? A VA B).{0,24}"
        r"KHONG(?: DUOC VE)? SONG SONG"
        r"|A KHONG SONG SONG(?: VOI)? B"
        r"|KHONG(?: DUOC)? VE (?:DUONG THANG )?A VA (?:DUONG THANG )?B SONG SONG",
        normalized,
    ))
    if not (c_meets_a and c_meets_b and nonparallel) or "GOC" in normalized:
        return None

    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, fit_scene_to_frame, infinite_line, safe_point_label

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        A = np.array([-1.0, 1.35, 0.0])
        B = np.array([1.0, -1.35, 0.0])
        a_direction = np.array([1.0, 0.13, 0.0])
        b_direction = np.array([1.0, -0.09, 0.0])
        c_direction = B - A
        a_positive, a_negative = A + a_direction, A - a_direction
        b_positive, b_negative = B + b_direction, B - b_direction
        c_positive, c_negative = A + c_direction, A - c_direction
        line_a = infinite_line(a_negative, a_positive, half_length=4.4)
        line_b = infinite_line(b_negative, b_positive, half_length=4.4)
        line_c = infinite_line(c_negative, c_positive, half_length=3.5)
        self.add(
            line_a, line_b, line_c,
            Text("a", font_size=25).next_to(line_a.get_end(), UP, buff=0.10),
            Text("b", font_size=25).next_to(line_b.get_end(), DOWN, buff=0.10),
            Text("c", font_size=25).next_to(line_c.get_start(), LEFT, buff=0.10),
            Dot(A), Dot(B),
            safe_point_label(
                A, "A", a_negative, a_positive, c_negative, c_positive,
                avoid_points=(B,), distance=0.56,
            ),
            safe_point_label(
                B, "B", b_negative, b_positive, c_negative, c_positive,
                avoid_points=(A,), distance=0.56,
            ),
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _radius_chord_external_point_scene(problem: str, animate: bool) -> str | None:
    """Build O-A-B from OA=r, AB=a, OB=d without displaying proof conclusions."""
    normalized = _normalize_geometry_notation(problem)
    folded = _fold_geometry_notation(problem)
    compact = re.sub(r"\s+", "", folded)
    if not (
        "DUONGTRONTAMO" in compact
        and re.search(r"A\s*(?:THUOC|∈)\s*\(O\)", folded)
        and "AB" in compact
        and "B" in compact
    ):
        return None

    def number(patterns: tuple[str, ...]) -> float | None:
        for pattern in patterns:
            match = re.search(pattern, normalized, re.I)
            if match:
                return float(match.group(1).replace(",", "."))
        return None

    radius = number((
        r"bán\s+kính(?:\s+bằng|\s+là)?\s*(\d+(?:[.,]\d+)?)\s*(?:cm)?",
        r"\bOA\s*=\s*(\d+(?:[.,]\d+)?)\s*(?:cm)?",
    ))
    ob = number((
        r"\bB\s+cách\s+O(?:\s+một\s+khoảng)?\s*(\d+(?:[.,]\d+)?)\s*(?:cm)?",
        r"\bOB\s*=\s*(\d+(?:[.,]\d+)?)\s*(?:cm)?",
    ))
    ab = number((r"\bAB\s*=\s*(\d+(?:[.,]\d+)?)\s*(?:cm)?",))
    if radius is None or ob is None or ab is None or min(radius, ob, ab) <= 0:
        return None
    if abs(radius * radius + ab * ab - ob * ob) > 0.01 * max(ob * ob, 1.0):
        return None

    scale = min(0.5, 3.0 / radius, 6.0 / ab)
    radius_draw = radius * scale
    ab_draw = ab * scale
    origin_x = -(ab_draw - radius_draw) / 2
    origin_y = -radius_draw / 2
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, safe_point_label, fit_scene_to_frame

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        O = np.array([{origin_x:.8f}, {origin_y:.8f}, 0.0])
        A = np.array([{origin_x:.8f}, {origin_y + radius_draw:.8f}, 0.0])
        B = np.array([{origin_x + ab_draw:.8f}, {origin_y + radius_draw:.8f}, 0.0])
        OA = Line(O, A)
        AB = Line(A, B)
        OB = Line(O, B)
        self.add(
            Circle(radius={radius_draw:.8f}, color=BLACK).move_to(O),
            OA, AB, OB,
            Text("{radius:g} cm", font_size=24).next_to(OA, LEFT, buff=0.18),
            Text("{ab:g} cm", font_size=24).next_to(AB, UP, buff=0.18),
            Text("{ob:g} cm", font_size=24).next_to(OB, DOWN + RIGHT, buff=0.16),
            Dot(O), Dot(A), Dot(B),
            safe_point_label(O, "O", A, B),
            safe_point_label(A, "A", O, B),
            safe_point_label(B, "B", A, O),
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _midradius_perpendicular_chord_tangent_scene(
    problem: str, animate: bool,
) -> str | None:
    """Build the OA-midpoint chord and the explicitly requested tangent at B."""
    folded = _fold_geometry_notation(problem)
    compact = re.sub(r"\s+", "", folded).replace("⊥", "VUONGGOCVOI")
    has_circle = "DUONGTRONTAMO" in compact
    has_radius = "BANKINHOA=R" in compact or "OA=R" in compact
    has_chord = "DAYBCVUONGGOCVOIOA" in compact
    has_midpoint = "TRUNGDIEMMCUAOA" in compact
    has_tangent = (
        "TIEPTUYEN" in compact
        and "TAIB" in compact
        and "DUONGTHANGOA" in compact
        and "TAIE" in compact
    )
    if not (has_circle and has_radius and has_chord and has_midpoint and has_tangent):
        return None

    # Use R=3 drawing units.  Relative to O, M=(R/2, 0), so the
    # perpendicular chord endpoints are (R/2, ±sqrt(3)R/2).  The tangent at
    # B meets OA at x=2R.  These coordinates encode only stated constructions;
    # no requested classification or computed BE length is annotated.
    radius = 3.0
    ox = -2.5
    chord_x = ox + radius / 2
    chord_half = (3.0 ** 0.5) * radius / 2
    ex = ox + 2 * radius
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, line_through_intersection, midpoint_marker, perpendicular_intersection_marker, safe_point_label, fit_scene_to_frame

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        O = np.array([{ox:.8f}, 0.0, 0.0])
        A = np.array([{ox + radius:.8f}, 0.0, 0.0])
        M = np.array([{chord_x:.8f}, 0.0, 0.0])
        B = np.array([{chord_x:.8f}, {chord_half:.8f}, 0.0])
        C = np.array([{chord_x:.8f}, {-chord_half:.8f}, 0.0])
        E = np.array([{ex:.8f}, 0.0, 0.0])
        OA_line = line_through_intersection(O, A, E)
        chord = Line(B, C)
        tangent = Line(B, E)
        self.add(
            Circle(radius={radius:.8f}, color=BLACK).move_to(O),
            OA_line, chord,
            Line(O, C), Line(C, A), Line(A, B), Line(B, O),
            tangent,
            midpoint_marker(M, O, A, other_points=(B, C, E)),
            perpendicular_intersection_marker((B, C), (O, A), M),
            Text("R", font_size=26).next_to(Line(O, M), DOWN, buff=0.24),
            Dot(O), Dot(A), Dot(M), Dot(B), Dot(C), Dot(E),
            safe_point_label(O, "O", A, B, C),
            safe_point_label(A, "A", O, B, C, E),
            safe_point_label(M, "M", O, A, B, C, distance=0.38),
            safe_point_label(B, "B", M, O, A, E),
            safe_point_label(C, "C", M, O, A),
            safe_point_label(E, "E", A, B),
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _isosceles_triangle_facts(
    text: str,
) -> tuple[str, str, dict[str, float], float] | None:
    """Return names, apex, explicit measures and the derived base angle."""
    folded = _fold_geometry_notation(_drawing_facts_text(text))
    folded = re.sub(r"\s+", " ", folded).strip()
    match = re.search(
        r"TAM GIAC (?:NHON )?CAN ([A-Z]{3}) TAI ([A-Z])"
        r"|TAM GIAC (?:NHON )?([A-Z]{3}) (?:LA )?CAN TAI ([A-Z])",
        folded,
    )
    if not match:
        return None
    names = match.group(1) or match.group(3)
    apex = match.group(2) or match.group(4)
    if len(set(names)) != 3 or apex not in names:
        return None
    measures: dict[str, float] = {}
    for angle in re.finditer(
        rf"(?:(?:GOC|M)\s*)?([{re.escape(names)}])\s*(?:=|BANG)\s*"
        r"(\d+(?:[.,]\d+)?)\s*(?:°|DO)",
        folded,
    ):
        measures[angle.group(1)] = float(angle.group(2).replace(",", "."))
    if any(not 5.0 <= value <= 175.0 for value in measures.values()):
        return None
    base_vertices = [name for name in names if name != apex]
    base_values = [measures[name] for name in base_vertices if name in measures]
    if base_values and max(base_values) - min(base_values) > 0.05:
        return None
    if base_values:
        base_angle = base_values[0]
    elif apex in measures:
        base_angle = (180.0 - measures[apex]) / 2.0
    else:
        base_angle = 55.0
    if not 5.0 <= base_angle <= 87.5:
        return None
    if apex in measures and abs(measures[apex] + 2.0 * base_angle - 180.0) > 0.05:
        return None
    return names, apex, measures, base_angle


def _isosceles_triangle_scene(problem: str, animate: bool) -> str | None:
    """Draw a stated isosceles triangle with its defining side and base-angle marks."""
    facts = _isosceles_triangle_facts(problem)
    if facts is None:
        return None
    names, apex, measures, base_angle = facts
    bases = [name for name in names if name != apex]
    folded = re.sub(r"\s+", " ", _fold_geometry_notation(problem)).strip()
    midpoint_matches = [
        (match.group(1).upper(), tuple(sorted(match.group(2).upper())))
        for match in re.finditer(
            r"\b([A-Z])\s+LA\s+TRUNG\s+DIEM\s+(?:CUA\s+)?([A-Z]{2})\b",
            folded,
        )
    ]
    base_parent = tuple(sorted(bases))
    unsupported_midpoints = [
        relation for relation in midpoint_matches if relation[1] != base_parent
    ]
    if unsupported_midpoints:
        return None
    base_midpoint = next(
        (midpoint for midpoint, parent in midpoint_matches if parent == base_parent),
        None,
    )
    half_base = 3.0
    height = half_base * math.tan(math.radians(base_angle))
    scale = min(1.0, 3.8 / max(height, 0.1))
    half_base *= scale
    height *= scale
    coordinates = {
        apex: (0.0, height / 2.0),
        bases[0]: (-half_base, -height / 2.0),
        bases[1]: (half_base, -height / 2.0),
    }
    point_lines = "\n".join(
        f"        {name} = np.array([{coordinates[name][0]:.8f}, "
        f"{coordinates[name][1]:.8f}, 0.0])"
        for name in names
    )
    marker_lines = []
    for base in bases:
        degrees = f", degrees={measures[base]:g}" if base in measures else ""
        marker_lines.append(
            f"            interior_angle_marker([{', '.join(names)}], {names.index(base)}"
            f"{degrees}, mark_count=1),"
        )
    if apex in measures:
        apex_count = 1 if abs(measures[apex] - base_angle) <= 0.05 else 2
        marker_lines.append(
            f"            interior_angle_marker([{', '.join(names)}], {names.index(apex)}, "
            f"degrees={measures[apex]:g}, mark_count={apex_count}),"
        )
    markers = "\n".join(marker_lines)
    labels = "\n".join(
        f'            safe_point_label({name}, "{name}", '
        f"{', '.join(other for other in names if other != name)}, "
        f"avoid_points=({', '.join(other for other in names if other != name)},)),"
        for name in names
    )
    midpoint_definition = ""
    midpoint_objects = ""
    midpoint_import = ""
    if base_midpoint is not None:
        midpoint_import = ", midpoint_marker"
        midpoint_definition = (
            f"\n        {base_midpoint} = ({bases[0]} + {bases[1]}) / 2.0"
        )
        midpoint_objects = f'''\n            midpoint_marker({base_midpoint}, {bases[0]}, {bases[1]},
                            other_points=({apex},), count=2),
            Dot({base_midpoint}),
            safe_point_label({base_midpoint}, "{base_midpoint}", {apex}, {bases[0]}, {bases[1]},
                             avoid_points=({apex}, {bases[0]}, {bases[1]}), distance=0.38),'''
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, equal_segment_marks, fit_scene_to_frame, interior_angle_marker, safe_point_label{midpoint_import}

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
{point_lines}{midpoint_definition}
        self.add(
            Line({names[0]}, {names[1]}), Line({names[1]}, {names[2]}), Line({names[2]}, {names[0]}),
            Dot({names[0]}), Dot({names[1]}), Dot({names[2]}),
            equal_segment_marks(({apex}, {bases[0]}), ({apex}, {bases[1]}), count=1),
{markers}
{labels}
{midpoint_objects}
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _isosceles_two_altitudes_diameter_circle_scene(
    problem: str, animate: bool,
) -> str | None:
    """Build the standard ABC isosceles configuration with BH, CK and (O; BC)."""
    facts = _isosceles_triangle_facts(problem)
    folded = re.sub(r"\s+", " ", _fold_geometry_notation(problem)).strip()
    if facts is None:
        return None
    names, apex, _measures, _base_angle = facts
    if names != "ABC" or apex != "A":
        return None
    has_two_altitudes = bool(re.search(
        r"TU B VA C KE LAN LUOT(?: HAI)? DUONG CAO BH VA CK",
        folded,
    ))
    has_diameter_circle = bool(re.search(
        r"DUONG TRON TAM O DUONG KINH BC",
        folded,
    ))
    if not (has_two_altitudes and has_diameter_circle):
        return None

    apex_measure = re.search(
        r"(?:GOC\s*)?BAC\s*(?:=|BANG)\s*(\d+(?:[.,]\d+)?)\s*(?:°|DO)?",
        folded,
    )
    apex_angle = float(apex_measure.group(1).replace(",", ".")) if apex_measure else 50.0
    if not 10.0 <= apex_angle < 90.0:
        return None
    half_base = 2.6
    height = half_base / math.tan(math.radians(apex_angle / 2.0))
    base_y = -height / 2.0
    apex_y = height / 2.0
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, altitude_segment, equal_segment_marks, fit_scene_to_frame, interior_angle_marker, safe_point_label

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        A = np.array([0.0, {apex_y:.8f}, 0.0])
        B = np.array([-{half_base:.8f}, {base_y:.8f}, 0.0])
        C = np.array([{half_base:.8f}, {base_y:.8f}, 0.0])
        O = (B + C) / 2
        H = A + np.dot(B - A, C - A) / np.dot(C - A, C - A) * (C - A)
        K = A + np.dot(C - A, B - A) / np.dot(B - A, B - A) * (B - A)
        circle = Circle(radius=np.linalg.norm(C - B) / 2, color=BLACK).move_to(O)
        self.add(
            circle,
            Line(A, B), Line(B, C), Line(C, A),
            altitude_segment(B, H, A, C),
            altitude_segment(C, K, A, B),
            equal_segment_marks((A, B), (A, C), count=1),
            interior_angle_marker([A, B, C], 0, degrees={apex_angle:g}, mark_count=2),
            interior_angle_marker([A, B, C], 1, mark_count=1),
            interior_angle_marker([A, B, C], 2, mark_count=1),
            Dot(A), Dot(B), Dot(C), Dot(H), Dot(K), Dot(O),
            safe_point_label(A, "A", B, C, H, K),
            safe_point_label(B, "B", A, C, H, O),
            safe_point_label(C, "C", A, B, K, O),
            safe_point_label(H, "H", A, B, C, O, distance=0.42),
            safe_point_label(K, "K", A, B, C, O, distance=0.42),
            safe_point_label(O, "O", B, C, H, K, distance=0.42),
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _right_isosceles_altitude_midpoints_scene(
    problem: str, animate: bool,
) -> str | None:
    """Build the right-isosceles ABC configuration with H, O, D and E exactly."""
    compact = re.sub(r"\s+", "", _fold_geometry_notation(problem))
    if not (
        "TAMGIACABCVUONGCANTAIA" in compact
        and "DUONGCAOAH" in compact
        and ("OTRUNGDIEMCUAAC" in compact or "OLATRUNGDIEMCUAAC" in compact)
        and "TIADOICUATIAOB" in compact
        and "OD=OB" in compact
        and ("ETRUNGDIEMCUAAB" in compact or "ELATRUNGDIEMCUAAB" in compact)
    ):
        return None
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, altitude_segment, equal_segment_marks, fit_scene_to_frame, interior_angle_marker, midpoint_marker, opposite_ray_point, safe_point_label

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        A = np.array([0.0, 1.5, 0.0])
        B = np.array([3.6, 1.5, 0.0])
        C = np.array([0.0, -2.1, 0.0])
        O = (A + C) / 2
        E = (A + B) / 2
        H = B + np.dot(A - B, C - B) / np.dot(C - B, C - B) * (C - B)
        D = opposite_ray_point(O, B)
        self.add(
            Line(A, B), Line(B, C), Line(C, D), Line(D, A),
            Line(A, C), Line(B, D),
            altitude_segment(A, H, B, C), Line(O, H), Line(H, E),
            interior_angle_marker([A, B, C], 0, degrees=90, mark_count=1),
            interior_angle_marker([A, B, C], 1, mark_count=2),
            interior_angle_marker([A, B, C], 2, mark_count=2),
            equal_segment_marks((A, B), (A, C), count=3),
            equal_segment_marks((O, B), (O, D), count=1),
            midpoint_marker(O, A, C, other_points=(B, D, E, H), count=2),
            midpoint_marker(E, A, B, other_points=(C, D, O, H), count=2),
            Dot(A), Dot(B), Dot(C), Dot(D), Dot(E), Dot(H), Dot(O),
            safe_point_label(A, "A", B, C, D, H, E, O),
            safe_point_label(B, "B", A, C, D, E, O),
            safe_point_label(C, "C", A, B, D, O, H),
            safe_point_label(D, "D", A, B, C, O),
            safe_point_label(E, "E", A, B, H, distance=0.38),
            safe_point_label(H, "H", A, B, C, E, O, distance=0.38),
            safe_point_label(O, "O", A, B, C, D, H, distance=0.38),
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _triangle_point_with_two_parallels_scene(
    problem: str, animate: bool,
) -> str | None:
    """Build ABC with D on BC and the two parallels through D exactly.

    This common grade-7 configuration is simple enough to construct locally.  Keeping it
    deterministic prevents repeated AI repair attempts from preserving a globally tilted
    triangle after the upright-layout validator rejects it.
    """
    compact = re.sub(r"[^A-Z0-9]+", "", _fold_geometry_notation(problem))
    if not (
        "TAMGIACABC" in compact
        and ("DNAMGIUABVAC" in compact or "DLA1DIEMNAMGIUABVAC" in compact
             or "DLAMOTDIEMNAMGIUABVAC" in compact)
        and "QUAD" in compact
        and ("SONGSONGVOIABAC" in compact
             or ("SONGSONGVOIAB" in compact and "SONGSONGVOIAC" in compact))
        and "CATCACCANHACABLANLUOTTAIEF" in compact
    ):
        return None

    # A deliberately scalene triangle with horizontal BC.  D is an interior point of BC.
    # Affine interpolation then guarantees DE || AB and DF || AC exactly.
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, fit_scene_to_frame, parallel_segment_marks, safe_point_label

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        A = np.array([-1.0, 3.2, 0.0])
        B = np.array([-4.0, 0.0, 0.0])
        C = np.array([4.5, 0.0, 0.0])
        t = 0.56
        D = B + t * (C - B)
        E = A + t * (C - A)
        F = A + (1.0 - t) * (B - A)
        self.add(
            Line(A, B), Line(B, C), Line(C, A),
            Line(D, E), Line(D, F),
            parallel_segment_marks((D, E), (A, B), count=1),
            parallel_segment_marks((D, F), (A, C), count=2),
            Dot(A), Dot(B), Dot(C), Dot(D), Dot(E), Dot(F),
            safe_point_label(A, "A", B, C, E, F),
            safe_point_label(B, "B", A, C, D, F),
            safe_point_label(C, "C", A, B, D, E),
            safe_point_label(D, "D", B, C, E, F),
            safe_point_label(E, "E", A, C, D),
            safe_point_label(F, "F", A, B, D),
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _triangle_median_with_trisected_side_scene(
    problem: str, animate: bool,
) -> str | None:
    """Build a triangle with median AM and A-D-E-B trisecting side AB exactly."""
    compact = re.sub(r"[^A-Z0-9]+", "", _fold_geometry_notation(problem))
    if not (
        "TAMGIACABC" in compact
        and "TRUNGTUYENAM" in compact
        and ("HAIDIEMDVAETRENCANHAB" in compact or "DIEMDVAETRENCANHAB" in compact)
        and "ADDEEB" in compact
        and "DNAMGIUAHAIDIEMAE" in compact
    ):
        return None

    draws_dc_em = "DCEM" in compact
    draws_intersection_i = "DCCATAMTAII" in compact
    auxiliary_definitions = ""
    auxiliary_lines = ""
    auxiliary_points = ""
    auxiliary_labels = ""
    other_points = "(A, D, E)"
    if draws_dc_em or draws_intersection_i:
        auxiliary_lines = "            Line(D, C), Line(E, M),\n"
    if draws_intersection_i:
        auxiliary_definitions = "        I = ray_intersection(D, C - D, A, M - A)\n"
        auxiliary_points = " Dot(I),"
        auxiliary_labels = (
            '            safe_point_label(I, "I", A, C, D, M, distance=0.34),\n'
        )
        other_points = "(A, D, E, I)"

    # Keep BC horizontal and use affine division so all incidences and equalities are exact.
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, equal_segment_marks, fit_scene_to_frame, median_segment, midpoint_marker, ray_intersection, safe_point_label

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        A = np.array([-1.0, 3.2, 0.0])
        B = np.array([-4.0, 0.0, 0.0])
        C = np.array([4.5, 0.0, 0.0])
        M = (B + C) / 2.0
        D = A + (B - A) / 3.0
        E = A + 2.0 * (B - A) / 3.0
{auxiliary_definitions}        self.add(
{auxiliary_lines}            Line(A, B), Line(B, C), Line(C, A),
            median_segment(A, M, B, C),
            midpoint_marker(M, B, C, other_points={other_points}, count=1),
            equal_segment_marks((A, D), (D, E), (E, B), count=2),
            Dot(A), Dot(B), Dot(C), Dot(M), Dot(D), Dot(E),{auxiliary_points}
            safe_point_label(A, "A", B, C, M, D, E),
            safe_point_label(B, "B", A, C, M, D, E),
            safe_point_label(C, "C", A, B, M),
            safe_point_label(M, "M", A, B, C, distance=0.38),
            safe_point_label(D, "D", A, B, E, distance=0.34),
            safe_point_label(E, "E", A, B, D, distance=0.34),
{auxiliary_labels}        )
        fit_scene_to_frame(self)
        {wait}
'''


def _shared_side_congruent_triangles_scene(
    first: str, second: str, animate: bool,
) -> str | None:
    """Draw congruent triangles whose corresponding side is the same physical side."""
    shared_positions = [index for index in range(3) if first[index] == second[index]]
    if len(shared_positions) != 2 or len(set(first + second)) != 4:
        return None
    distinct_index = next(index for index in range(3) if index not in shared_positions)
    coordinates: list[str | None] = [None, None, None]
    coordinates[shared_positions[0]] = "np.array([-2.6, 0.0, 0.0])"
    coordinates[shared_positions[1]] = "np.array([2.6, 0.0, 0.0])"
    coordinates[distinct_index] = "np.array([0.0, 2.1, 0.0])"
    mirrored = "np.array([0.0, -2.1, 0.0])"
    assignments = [
        f"        {name} = {coordinates[index]}"
        for index, name in enumerate(first)
    ]
    assignments.append(f"        {second[distinct_index]} = {mirrored}")

    first_sides = ((0, 1), (1, 2), (2, 0))
    line_calls = []
    drawn_sides: set[frozenset[str]] = set()
    for triangle in (first, second):
        for left, right in first_sides:
            side = frozenset((triangle[left], triangle[right]))
            if side in drawn_sides:
                continue
            drawn_sides.add(side)
            line_calls.append(f"            Line({triangle[left]}, {triangle[right]}),")
    equality_calls = []
    count = 1
    for left, right in first_sides:
        first_side = (first[left], first[right])
        second_side = (second[left], second[right])
        if set(first_side) == set(second_side):
            continue  # the common side is visibly identical to itself; do not double-mark it
        equality_calls.append(
            f"            equal_segment_marks(({first_side[0]}, {first_side[1]}), "
            f"({second_side[0]}, {second_side[1]}), count={count}),"
        )
        count += 1

    unique_names = list(dict.fromkeys(first + second))
    neighbours = {name: set() for name in unique_names}
    for triangle in (first, second):
        for left, right in first_sides:
            neighbours[triangle[left]].add(triangle[right])
            neighbours[triangle[right]].add(triangle[left])
    label_calls = [
        f'            safe_point_label({name}, "{name}", '
        + ", ".join(sorted(neighbours[name])) + "),"
        for name in unique_names
    ]
    angle_calls = []
    for index in range(3):
        angle_calls.extend((
            f"            interior_angle_marker([{', '.join(first)}], {index}, "
            f"mark_count={index + 1}),",
            f"            interior_angle_marker([{', '.join(second)}], {index}, "
            f"mark_count={index + 1}),",
        ))
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, equal_segment_marks, fit_scene_to_frame, interior_angle_marker, safe_point_label, upright_polygon_check

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
{chr(10).join(assignments)}
        upright_polygon_check([{', '.join(first)}], names="{first}")
        upright_polygon_check([{', '.join(second)}], names="{second}")
        self.add(
{chr(10).join(line_calls)}
{chr(10).join(equality_calls)}
{chr(10).join(angle_calls)}
            *[Dot(point) for point in ({', '.join(unique_names)})],
{chr(10).join(label_calls)}
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _congruent_triangles_scene(problem: str, animate: bool) -> str | None:
    """Draw two explicitly requested congruent triangles with full correspondence marks."""
    congruent_pairs = _explicit_congruent_triangles(problem)
    if not congruent_pairs:
        return None
    first, second = congruent_pairs[0]

    shared_scene = _shared_side_congruent_triangles_scene(first, second, animate)
    if shared_scene is not None:
        return shared_scene
    if len(set(first + second)) != 6:
        return None

    A, B, C = first
    D, E, F = second
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, equal_segment_marks, fit_scene_to_frame, interior_angle_marker, safe_point_label, upright_polygon_check

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        {A} = np.array([-3.4, 1.5, 0.0])
        {B} = np.array([-4.0, -1.5, 0.0])
        {C} = np.array([0.0, -1.5, 0.0])
        offset = np.array([4.8, 0.0, 0.0])
        {D} = {A} + offset
        {E} = {B} + offset
        {F} = {C} + offset
        upright_polygon_check([{A}, {B}, {C}], names="{first}")
        upright_polygon_check([{D}, {E}, {F}], names="{second}")
        self.add(
            Line({A}, {B}), Line({B}, {C}), Line({C}, {A}),
            Line({D}, {E}), Line({E}, {F}), Line({F}, {D}),
            equal_segment_marks(({A}, {B}), ({D}, {E}), count=1),
            equal_segment_marks(({B}, {C}), ({E}, {F}), count=2),
            equal_segment_marks(({C}, {A}), ({F}, {D}), count=3),
            interior_angle_marker([{A}, {B}, {C}], 0, mark_count=1),
            interior_angle_marker([{D}, {E}, {F}], 0, mark_count=1),
            interior_angle_marker([{A}, {B}, {C}], 1, mark_count=2),
            interior_angle_marker([{D}, {E}, {F}], 1, mark_count=2),
            interior_angle_marker([{A}, {B}, {C}], 2, mark_count=3),
            interior_angle_marker([{D}, {E}, {F}], 2, mark_count=3),
            *[Dot(point) for point in ({A}, {B}, {C}, {D}, {E}, {F})],
            safe_point_label({A}, "{A}", {B}, {C}),
            safe_point_label({B}, "{B}", {A}, {C}),
            safe_point_label({C}, "{C}", {A}, {B}),
            safe_point_label({D}, "{D}", {E}, {F}),
            safe_point_label({E}, "{E}", {D}, {F}),
            safe_point_label({F}, "{F}", {D}, {E}),
        )
        fit_scene_to_frame(self)
        {wait}
'''


def _right_trapezoid_with_perpendicular_diagonal_scene(
    problem: str, animate: bool,
) -> str | None:
    """Build the exact AD-parallel-BC right trapezoid used by textbook problems."""
    folded = _fold_geometry_notation(problem)
    compact = re.sub(r"\s+", "", folded).replace("∥", "//")
    has_shape = "HINHTHANGABCD" in compact
    has_parallel = "AD//BC" in compact or "BC//AD" in compact
    right_names: set[str] = set()
    for match in re.finditer(r"((?:A|B|ACD)(?:=(?:A|B|ACD))*)=90(?:°|DO)?", compact):
        right_names.update(match.group(1).split("="))
    has_right_a = "A" in right_names
    has_right_b = "B" in right_names
    has_right_acd = "ACD" in right_names
    wants_altitude = "DUONGCAOCE" in compact
    if not (has_shape and has_parallel and has_right_a and has_right_b
            and has_right_acd and wants_altitude):
        return None

    def length(segment: str) -> float | None:
        match = re.search(
            rf"\b{segment}\s*=\s*(\d+(?:[.,]\d+)?)\s*(?:CM)?\b",
            _normalize_geometry_notation(problem).upper(),
        )
        return float(match.group(1).replace(",", ".")) if match else None

    ad, bc = length("AD"), length("BC")
    if ad is None or bc is None or ad <= bc or bc <= 0:
        return None

    # A=(0,0), B=(0,h), C=(BC,h), D=(AD,0).  ACD=90° gives
    # h²=BC(AD-BC), and the altitude foot is exactly E=(BC,0).
    scale = 8.0 / ad
    ad_draw = ad * scale
    bc_draw = bc * scale
    height = (bc * (ad - bc)) ** 0.5 * scale
    wait = "self.wait(0.5)" if animate else "self.wait(0.1)"
    return f'''from manim import *
import numpy as np
from geo_draw.geometry_primitives import apply_light_theme, altitude_segment, interior_angle_marker, parallel_segment_marks, safe_point_label, fit_scene_to_frame

class GeoScene(Scene):
    def construct(self):
        apply_light_theme(self)
        A = np.array([-4.0, {-height / 2:.8f}, 0.0])
        B = np.array([-4.0, {height / 2:.8f}, 0.0])
        C = np.array([{-4.0 + bc_draw:.8f}, {height / 2:.8f}, 0.0])
        D = np.array([{ad_draw - 4.0:.8f}, {-height / 2:.8f}, 0.0])
        E = np.array([{-4.0 + bc_draw:.8f}, {-height / 2:.8f}, 0.0])
        self.add(
            Line(A, B), Line(B, C), Line(C, D), Line(D, A), Line(A, C),
            altitude_segment(C, E, A, D),
            interior_angle_marker([A, B, C, D], 0, degrees=90, mark_count=1),
            interior_angle_marker([A, B, C, D], 1, degrees=90, mark_count=1),
            interior_angle_marker([A, C, D], 1, degrees=90, mark_count=1),
            parallel_segment_marks((A, D), (B, C), count=1),
            Text("{ad:g} cm", font_size=24).next_to(Line(A, D), DOWN, buff=0.18),
            Text("{bc:g} cm", font_size=24).next_to(Line(B, C), UP, buff=0.18),
            Dot(A), Dot(B), Dot(C), Dot(D), Dot(E),
            safe_point_label(A, "A", B, D, C),
            safe_point_label(B, "B", A, C),
            safe_point_label(C, "C", B, D, A, E),
            safe_point_label(D, "D", A, C),
            safe_point_label(E, "E", C, A, D, distance=0.36),
        )
        fit_scene_to_frame(self)
        {wait}
'''


def load_dotenv(path: Path) -> None:
    """Load simple KEY=VALUE entries without overriding the process environment."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def settings_from_env() -> AiSettings:
    return AiSettings(
        api_key=os.environ.get("DEEPSEEK_API_KEY", "").strip(),
        model=os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash").strip()
        or "deepseek-v4-flash",
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        .strip().rstrip("/"),
        vision_model=os.environ.get(
            "DEEPSEEK_VISION_MODEL", "deepseek-v4-flash-vision-exp"
        ).strip() or "deepseek-v4-flash-vision-exp",
    )


def extract_python(text: str) -> str:
    fences = re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.S | re.I)
    if fences:
        return max(fences, key=len).strip()
    if "class GeoScene" in text:
        start = text.find("from manim")
        if start < 0:
            start = text.find("class GeoScene")
        return text[start:].strip()
    raise ValueError("AI không trả về class GeoScene.")


def _expand_perpendicular_foot_facts(text: str) -> str:
    """Make Vietnamese perpendicular-foot constructions explicit for the drawer.

    Textbooks often compress two projections into a single ``lần lượt`` clause,
    for example ``E và K lần lượt là chân đường vuông góc hạ từ M và B xuống
    AC``. A language model can otherwise mistake E/K for unnamed feet. Keep
    the original wording, then append the equivalent incidence and
    perpendicular relations used by both code generation and validation.
    """
    expanded = [text]
    explicit: list[str] = []

    grouped_pattern = (
        r"\b([A-Z])\s+và\s+([A-Z])\s+lần\s+lượt\s+là\s+chân\s+"
        r"(?:các\s+)?đường\s+vuông\s+góc\s+hạ\s+từ\s+([A-Z])\s+"
        r"và\s+(?:từ\s+)?([A-Z])\s+"
        r"(?:xuống|tới|đến|vuông(?:\s+góc\s+với)?)\s+([A-Z]{2})\b"
    )
    for match in re.finditer(grouped_pattern, text, re.I):
        first_foot, second_foot, first_apex, second_apex, reference = (
            value.upper() for value in match.groups()
        )
        explicit.extend((
            f"{first_apex}{first_foot} vuông góc với {reference} tại {first_foot}",
            f"{first_foot} thuộc {reference}",
            f"{second_apex}{second_foot} vuông góc với {reference} tại {second_foot}",
            f"{second_foot} thuộc {reference}",
        ))

    singular_pattern = (
        r"\b([A-Z])\s+là\s+chân\s+(?:của\s+)?(?:đường\s+)?vuông\s+góc\s+"
        r"hạ\s+từ\s+([A-Z])\s+"
        r"(?:xuống|tới|đến|vuông(?:\s+góc\s+với)?)\s+([A-Z]{2})\b"
    )
    for match in re.finditer(singular_pattern, text, re.I):
        foot, apex, reference = (value.upper() for value in match.groups())
        explicit.extend((
            f"{apex}{foot} vuông góc với {reference} tại {foot}",
            f"{foot} thuộc {reference}",
        ))

    existing = {item.casefold() for item in expanded}
    for fact in explicit:
        if fact.casefold() not in existing:
            expanded.append(fact)
            existing.add(fact.casefold())
    return ". ".join(expanded)


def _drawing_facts_text(problem: str) -> str:
    """Return givens and constructions while excluding proof conclusions."""
    facts = []
    in_proof = False
    in_figure_description = False
    for clause in re.split(r"[.;?\n]+", problem):
        clause = clause.strip()
        if not clause:
            continue
        task_text = re.sub(r"^[a-z0-9]+\s*[)\].:/-]\s*", "", clause, flags=re.I)
        if (
            re.search(r"\blà\s+[^.]{0,80}\bgì\s*$", task_text, re.I)
            or re.search(
                r"\bcó\s+phải\s+là\s+[^.]{0,120}\bkhông\s*$",
                task_text,
                re.I,
            )
            or re.match(
            r"^(?:tính|tìm|xác\s+định|so\s+sánh|suy\s+ra|kết\s+luận)\b",
            task_text,
            re.I,
            )
        ):
            # Questions and requested conclusions are not construction facts.  In
            # particular, "Tam giác OAB là tam giác gì?" must not turn OAB into
            # an ordinary-triangle constraint before the student proves it is right.
            continue
        parts = re.split(
            r"\b(?:chứng\s+minh|prove|show\s+that)\b",
            clause,
            maxsplit=1,
            flags=re.I,
        )
        if len(parts) == 2:
            given = parts[0].strip()
            if not in_proof and given:
                facts.append(given)
            # A proof goal can introduce a fully specified reference object that
            # the remaining exercise parts need in order to be readable. Keep
            # only the circle construction itself, never the claimed incidence
            # that follows it. This is deliberately narrower than accepting a
            # generic "cùng thuộc một đường tròn" conclusion.
            reference_circle = re.search(
                r"đường\s+tròn\s+(?:tâm\s+[A-Z]|\(\s*[A-Z]\s*\))\s*,?\s*"
                r"(?:có\s+)?đường\s+kính\s+[A-Z]{2}\b",
                parts[1],
                flags=re.I,
            )
            if reference_circle:
                construction = re.sub(r"\s+", " ", reference_circle.group(0)).strip()
                if construction not in facts:
                    facts.append(construction)
            in_proof = True
        elif not in_proof:
            facts.append(clause)
        elif re.match(r"^theo\s+hình\s+vẽ\s*:", clause, re.I):
            # OCR may append an explicit description of the referenced figure
            # after all proof goals. This is source evidence, not a conclusion.
            facts.append(clause)
            in_figure_description = True
        elif in_figure_description:
            facts.append(clause)
        elif re.match(r"^[a-z]\s*[)/]|^\d+\s*[)/]", clause, re.I) and re.search(
            r"\b(?:kẻ|vẽ|dựng|gọi|lấy|cho\s+điểm)\b", clause, re.I,
        ):
            # A later exercise part can introduce a new construction.
            facts.append(clause)
            in_proof = False
        # A theorem of the form "chứng minh rằng nếu X thì Y" uses X as an
        # additional hypothesis.  Keep that antecedent for the diagram while
        # still excluding the conclusion Y.
        if len(parts) == 2:
            conditional = re.search(
                r"\b(?:rằng\s+)?nếu\s+(.+?)\s+thì\b",
                parts[1],
                flags=re.I,
            )
            if conditional:
                facts.append(conditional.group(1).strip(" ,:"))
    return _expand_perpendicular_foot_facts(". ".join(facts))


_UPPERCASE_VIETNAMESE_WORDS = {
    "BAN", "BANG", "BINH", "CAN", "CANH", "CHO", "CHU", "DEU", "DIEM",
    "DUONG", "GOC", "HA", "HANH", "HAY", "HIEU", "HINH", "KI", "LAI",
    "NHAT", "NOI", "TAI", "TAM", "THANG", "THEM", "THOI", "THUOC", "TU",
    "VE", "VA", "VOI", "VUONG",
}


def _uppercase_geometry_tokens(text: str, max_length: int = 12) -> list[str]:
    """Return compact uppercase geometry names, never fragments of Vietnamese words."""
    # ``[^\W\d_]`` is any Unicode letter. Unlike ``\w``, this still permits
    # geometry notation adjacent to a number (for example ``2AB``), while
    # refusing the ASCII fragments inside Vietnamese words such as HÌNH/HIỆU.
    tokens = re.findall(
        rf"(?<![^\W\d_])([A-Z]{{2,{max_length}}})(?![^\W\d_])",
        text,
    )
    return [token for token in tokens if token not in _UPPERCASE_VIETNAMESE_WORDS]


def missing_reference_figure_points(problem: str) -> list[str]:
    """Find proof-only points whose placement depends on an unseen numbered figure."""
    if not re.search(r"\b(?:trong|theo|xem)\s+hình\s*\d+\b", problem, re.I):
        return []
    proof = re.search(r"\b(?:chứng\s+minh|prove|show\s+that)\b", problem, re.I)
    if not proof:
        return []
    givens = _drawing_facts_text(problem)
    given_tokens = _uppercase_geometry_tokens(givens, max_length=6)
    goal_tokens = _uppercase_geometry_tokens(problem[proof.end():], max_length=6)
    given_points = {point for token in given_tokens for point in token}
    given_points.update(re.findall(r"\b[A-Z]\b", givens))
    goal_points = {point for token in goal_tokens for point in token}
    return sorted(goal_points - given_points)


def validate_code(code: str, problem: str | None = None) -> None:
    if len(code) > 60_000:
        raise ValueError("Mã AI quá dài.")
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise ValueError(f"Mã AI sai cú pháp ở dòng {exc.lineno}: {exc.msg}") from exc

    allowed_top_level = (ast.Import, ast.ImportFrom, ast.ClassDef, ast.FunctionDef, ast.Assign, ast.AnnAssign)
    if any(not isinstance(node, allowed_top_level) for node in tree.body):
        raise ValueError("Mã AI chứa lệnh thực thi ở cấp module.")

    scene_classes = []
    functions = []
    called_names = set()
    direct_angle_calls = 0
    direct_arc_calls = 0
    interior_angle_calls = 0
    interior_angle_nodes = []
    degree_text_calls = 0
    parallel_marker_calls = 0
    parallel_segment_calls = []
    equal_segment_calls = []
    midpoint_calls = []
    angle_bisector_calls = []
    perpendicular_intersection_calls = []
    equilateral_triangle_calls = []
    circle_calls = []
    for node in ast.walk(tree):
        if isinstance(node, BLOCKED_NODES):
            raise ValueError(f"Mã AI chứa cấu trúc không được phép: {type(node).__name__}")
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] not in ALLOWED_IMPORTS for alias in node.names):
                raise ValueError("Mã AI import thư viện không được phép.")
        if isinstance(node, ast.ImportFrom):
            if node.level or (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                raise ValueError("Mã AI import thư viện không được phép.")
        if isinstance(node, ast.Name) and node.id in BLOCKED_NAMES:
            raise ValueError(f"Mã AI dùng tên không an toàn: {node.id}")
        if isinstance(node, ast.Name) and node.id == "DashedLine":
            raise ValueError("Không dùng DashedLine; mọi đường hình học phải là nét liền.")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ValueError("Mã AI truy cập thuộc tính đặc biệt không an toàn.")
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            assignment_targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(
                isinstance(target, ast.Attribute) and target.attr == "background_color"
                for target in assignment_targets
            ):
                raise ValueError(
                    "Không đặt background_color trực tiếp; hãy dùng apply_light_theme(self) "
                    "để có nền trắng và nét đen."
                )
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "np" and node.func.attr == "cross"):
            raise ValueError("Không dùng np.cross; hãy dùng hàm hình học đã kiểm chứng.")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Angle":
            direct_angle_calls += 1
            if not any(keyword.arg == "other_angle" for keyword in node.keywords):
                raise ValueError(
                    "Ký hiệu Angle của đa giác phải chỉ định other_angle để nằm phía trong."
                )
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "RightAngle"):
            raise ValueError(
                "Không tạo RightAngle trực tiếp; mỗi cặp đường vuông góc tại một giao điểm "
                "chỉ dùng một perpendicular_intersection_marker hoặc helper đường phụ phù hợp."
            )
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "Circle":
                circle_calls.append(node)
            if node.func.id == "Arc":
                direct_arc_calls += 1
            elif node.func.id == "interior_angle_marker":
                interior_angle_calls += 1
                interior_angle_nodes.append(node)
            elif node.func.id == "parallel_segment_marks":
                parallel_marker_calls += 1
                parallel_segment_calls.append(node)
            elif node.func.id == "Text" and node.args:
                first_arg = node.args[0]
                if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                    if "°" in first_arg.value or re.search(r"\bdegrees?\b", first_arg.value, re.I):
                        degree_text_calls += 1
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called_names.add(node.func.id)
            helper_name = node.func.id
            if helper_name == "Line" and any(
                isinstance(child, ast.BinOp)
                for argument in node.args[:2]
                for child in ast.walk(argument)
            ):
                raise ValueError(
                    "Không kéo Line bằng tọa độ cộng/trừ tùy ý; hãy nối trực tiếp các điểm "
                    "đã đặt tên hoặc dùng line_through_intersection."
                )
            if helper_name == "equal_segment_marks":
                equal_segment_calls.append(node)
            if helper_name == "midpoint_marker":
                midpoint_calls.append(node)
            if helper_name == "angle_bisector_segment":
                angle_bisector_calls.append(node)
            if helper_name == "perpendicular_intersection_marker":
                perpendicular_intersection_calls.append(node)
            if helper_name == "equilateral_triangle_check":
                equilateral_triangle_calls.append(node)
            if helper_name in {"equal_segment_marks", "parallel_segment_marks"}:
                valid_pairs = (
                    len(node.args) >= 2
                    and all(isinstance(arg, (ast.Tuple, ast.List)) and len(arg.elts) == 2
                            for arg in node.args)
                )
                if not valid_pairs:
                    raise ValueError(
                        f"Sai cách gọi {helper_name}: dùng {helper_name}((A, B), (C, D))."
                    )
            if helper_name == "perpendicular_intersection_marker":
                valid_perpendicular_marker = (
                    len(node.args) >= 3
                    and all(
                        isinstance(argument, (ast.Tuple, ast.List))
                        and len(argument.elts) == 2
                        for argument in node.args[:2]
                    )
                    and isinstance(node.args[2], ast.Name)
                )
                if not valid_perpendicular_marker:
                    raise ValueError(
                        "Sai cách gọi perpendicular_intersection_marker: dùng "
                        "perpendicular_intersection_marker((A, C), (B, D), O)."
                    )
            minimum_args = {
                "interior_angle_marker": 2,
                "midpoint_marker": 3,
                "median_segment": 4,
                "altitude_segment": 4,
                "angle_bisector_segment": 4,
                "perpendicular_bisector": 2,
                "perpendicular_through_point": 3,
                "perpendicular_intersection_marker": 3,
                "equilateral_triangle_check": 3,
                "opposite_ray_point": 2,
                "ray": 2,
                "infinite_line": 2,
                "line_through_intersection": 3,
                "layout_spacing_check": 2,
                "safe_point_label": 2,
                "fit_scene_to_frame": 1,
            }
            if helper_name in minimum_args and len(node.args) < minimum_args[helper_name]:
                raise ValueError(
                    f"Sai cách gọi {helper_name}: cần ít nhất {minimum_args[helper_name]} đối số."
                )
            if helper_name == "layout_spacing_check":
                numeric_keywords = {
                    keyword.arg: keyword.value.value
                    for keyword in node.keywords
                    if keyword.arg in {
                        "minimum_ratio", "minimum_distance", "maximum_aspect_ratio"
                    }
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, (int, float))
                }
                if numeric_keywords.get("minimum_ratio", 0.09) < 0.09:
                    raise ValueError("Không được giảm chuẩn khoảng cách tương đối của bố cục.")
                if numeric_keywords.get("minimum_distance", 0.65) < 0.65:
                    raise ValueError("Không được giảm khoảng cách tối thiểu giữa các điểm phụ.")
                if numeric_keywords.get("maximum_aspect_ratio", 2.0) > 2.0:
                    raise ValueError("Không được nới tỷ lệ rộng/cao tối đa của bố cục quá 2.0.")
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "Circle"
        ):
            circle_calls.append(node)
        if isinstance(node, ast.ClassDef):
            scene_classes.append(node)
        if isinstance(node, ast.Lambda):
            raise ValueError("Mã AI không được dùng lambda.")
        if isinstance(node, ast.FunctionDef):
            functions.append(node)
            if node.name.startswith("__") or node.decorator_list:
                raise ValueError("Hàm hình học phụ không hợp lệ.")

    if len(functions) > 12:
        raise ValueError("Mã AI định nghĩa quá nhiều hàm phụ.")

    equality_groups = []
    seen_equal_segments = set()
    for call in equal_segment_calls:
        count_node = next((kw.value for kw in call.keywords if kw.arg == "count"), None)
        count_value = 1 if count_node is None else (
            count_node.value if isinstance(count_node, ast.Constant) else None
        )
        if not isinstance(count_value, int) or not 1 <= count_value <= 3:
            raise ValueError("Mỗi nhóm đoạn bằng nhau phải dùng count từ 1 đến 3.")
        segment_keys = set()
        for argument in call.args:
            if (isinstance(argument, (ast.Tuple, ast.List)) and len(argument.elts) == 2
                    and all(isinstance(point, ast.Name) for point in argument.elts)):
                segment_keys.add(tuple(sorted(point.id for point in argument.elts)))
        overlap = segment_keys & seen_equal_segments
        if overlap:
            repeated = ", ".join("".join(segment) for segment in sorted(overlap))
            raise ValueError(
                "Một đoạn không được nhận hai bộ ký hiệu bằng nhau; hãy gộp cùng một lần gọi: "
                + repeated
            )
        seen_equal_segments.update(segment_keys)
        equality_groups.append((segment_keys, count_value))
    used_counts = {}
    for segment_keys, count_value in equality_groups:
        if segment_keys and count_value in used_counts:
            raise ValueError(
                "Các nhóm đoạn bằng nhau khác nhau phải dùng số vạch khác nhau; "
                "hãy đổi count hoặc gộp nhóm nếu chúng có quan hệ bắc cầu."
            )
        if segment_keys:
            used_counts[count_value] = segment_keys

    midpoint_call_info = []
    for call in midpoint_calls:
        if not all(isinstance(argument, ast.Name) for argument in call.args[:3]):
            raise ValueError("midpoint_marker phải nhận ba tên điểm: midpoint_marker(M, A, B).")
        midpoint, start, end = (argument.id for argument in call.args[:3])
        count_node = next((kw.value for kw in call.keywords if kw.arg == "count"), None)
        count_value = 1 if count_node is None else (
            count_node.value if isinstance(count_node, ast.Constant) else None
        )
        if not isinstance(count_value, int) or not 1 <= count_value <= 3:
            raise ValueError("Ký hiệu trung điểm phải dùng count từ 1 đến 3.")
        half_segments = {
            tuple(sorted((start, midpoint))),
            tuple(sorted((midpoint, end))),
        }
        overlap = half_segments & seen_equal_segments
        if overlap:
            repeated = ", ".join("".join(segment) for segment in sorted(overlap))
            raise ValueError(
                "Không được chồng thêm ký hiệu khác lên hai nửa của một đoạn có trung điểm: "
                + repeated
            )
        seen_equal_segments.update(half_segments)
        midpoint_call_info.append({
            "midpoint": midpoint,
            "parent": tuple(sorted((start, end))),
            "halves": half_segments,
            "count": count_value,
            "other_points": {
                element.id
                for keyword in call.keywords if keyword.arg == "other_points"
                for element in (
                    keyword.value.elts
                    if isinstance(keyword.value, (ast.Tuple, ast.List)) else []
                )
                if isinstance(element, ast.Name)
            },
        })

    for segment_keys, equality_count in equality_groups:
        for midpoint_info in midpoint_call_info:
            if segment_keys and equality_count == midpoint_info["count"]:
                raise ValueError(
                    "Nhóm cạnh bằng nhau và hai nửa của một đoạn có trung điểm phải dùng "
                    "số vạch khác nhau; cùng kiểu vạch sẽ khẳng định sai rằng mọi đoạn đều bằng nhau."
                )

    perpendicular_marker_keys = set()
    for call in perpendicular_intersection_calls:
        first, second, intersection = call.args[:3]
        if not all(
            isinstance(point, ast.Name)
            for segment in (first, second)
            for point in segment.elts
        ):
            raise ValueError(
                "Hai đường của perpendicular_intersection_marker phải được ghi bằng tên điểm."
            )
        first_key = tuple(sorted(point.id for point in first.elts))
        second_key = tuple(sorted(point.id for point in second.elts))
        key = (tuple(sorted((first_key, second_key))), intersection.id)
        if key in perpendicular_marker_keys:
            raise ValueError(
                "Mỗi cặp đường vuông góc tại một giao điểm chỉ được ký hiệu một góc vuông."
            )
        perpendicular_marker_keys.add(key)

    if len(scene_classes) != 1 or scene_classes[0].name != "GeoScene":
        raise ValueError("Mã AI phải có đúng một class GeoScene(Scene).")
    bases = scene_classes[0].bases
    if len(bases) != 1 or not isinstance(bases[0], ast.Name) or bases[0].id != "Scene":
        raise ValueError("GeoScene phải kế thừa trực tiếp từ Scene.")
    methods = [n for n in scene_classes[0].body if isinstance(n, ast.FunctionDef)]
    if sum(method.name == "construct" for method in methods) != 1:
        raise ValueError("GeoScene phải có đúng một phương thức construct.")

    if problem:
        request = problem.casefold()
        drawing_facts = _drawing_facts_text(problem)
        drawing_request = drawing_facts.casefold()
        circle_is_given = bool(re.search(
            r"\b(?:đường\s+tròn|circle|nội\s+tiếp|ngoại\s+tiếp)\b",
            drawing_facts,
            re.I,
        ))
        if circle_calls and not circle_is_given:
            raise ValueError(
                "Không được vẽ đường tròn chỉ xuất hiện trong phần cần chứng minh; "
                "chỉ vẽ đường tròn khi nó thuộc giả thiết hoặc phép dựng của đề."
            )
        point_tokens = _uppercase_geometry_tokens(problem)
        point_tokens += re.findall(
            r"(?:tam\s+giác|tứ\s+giác|ngũ\s+giác|lục\s+giác|đa\s+giác|"
            r"hình\s+(?:vuông|chữ\s+nhật|thoi|bình\s+hành|thang))"
            r"(?:\s+(?:vuông|cân|đều|thường))*\s+([a-z]{2,12})\b",
            problem,
            re.I,
        )
        point_tokens += re.findall(
            r"(?:góc|điểm|tâm|tại|gọi|lấy)\s+([A-Z])\b", problem, re.I
        )
        expected_points = {letter for token in point_tokens for letter in token.upper()}
        expected_extended_labels = _extended_point_labels(problem)

        stated_equilateral_triangles = [
            match.group(1).upper()
            for pattern in (
                r"tam\s+giác\s+đều\s+(?:\\?\(\s*)?([A-Z]{3})(?:\s*\\?\))?",
                r"equilateral\s+triangle\s+(?:\\?\(\s*)?([A-Z]{3})(?:\s*\\?\))?",
            )
            for match in re.finditer(pattern, drawing_facts, re.I)
        ]
        for vertices in stated_equilateral_triangles:
            verified = any(
                len(call.args) >= 3
                and all(isinstance(argument, ast.Name) for argument in call.args[:3])
                and tuple(argument.id for argument in call.args[:3]) == tuple(vertices)
                for call in equilateral_triangle_calls
            )
            if not verified:
                raise ValueError(
                    f"Tam giác đều {vertices} phải được dựng với ba cạnh bằng nhau và kiểm tra "
                    f"bằng equilateral_triangle_check({', '.join(vertices)})."
                )

        if perpendicular_intersection_calls:
            directly_stated_perpendicular = any(
                phrase in drawing_request
                for phrase in (
                    "vuông góc", "góc vuông", "tam giác vuông", "hình chữ nhật",
                    "hình vuông", "đường cao", "trung trực",
                )
            )
            stated_perpendicular_diagonals = (
                any(shape in drawing_request for shape in ("hình thoi", "hình vuông"))
                and "đường chéo" in drawing_request
                and ("cắt" in drawing_request or "giao" in drawing_request)
            )
            if not (directly_stated_perpendicular or stated_perpendicular_diagonals):
                raise ValueError(
                    "Không tự ký hiệu góc vuông từ kết luận cần chứng minh; chỉ vẽ ô vuông "
                    "khi quan hệ vuông góc thuộc dữ kiện của đề."
                )

        required_midpoints = []
        for match in re.finditer(
            r"\b([A-Z])\s*,\s*([A-Z])\s+lần\s+lượt\s+là\s+trung\s+điểm\s+"
            r"(?:của\s+)?([A-Z]{2})\s+và\s+([A-Z]{2})\b",
            drawing_facts,
            re.I,
        ):
            first_midpoint, second_midpoint, first_parent, second_parent = (
                value.upper() for value in match.groups()
            )
            required_midpoints.extend((
                (first_midpoint, tuple(sorted(first_parent))),
                (second_midpoint, tuple(sorted(second_parent))),
            ))
        for match in re.finditer(
            r"\b([A-Z])\s+là\s+trung\s+điểm\s+(?:của\s+)?([A-Z]{2})\b",
            drawing_facts,
            re.I,
        ):
            relation = (match.group(1).upper(), tuple(sorted(match.group(2).upper())))
            if relation not in required_midpoints:
                required_midpoints.append(relation)

        midpoint_call_by_relation = {
            (info["midpoint"], info["parent"]): info for info in midpoint_call_info
        }
        for midpoint_relation in required_midpoints:
            if midpoint_relation not in midpoint_call_by_relation:
                midpoint, parent = midpoint_relation
                raise ValueError(
                    f"{midpoint} là trung điểm của {''.join(parent)} nên phải dùng "
                    f"midpoint_marker({midpoint}, {parent[0]}, {parent[1]})."
                )
            midpoint, parent = midpoint_relation
            other_named_points = expected_points - {midpoint, *parent}
            supplied_points = midpoint_call_by_relation[midpoint_relation]["other_points"]
            if other_named_points and not other_named_points <= supplied_points:
                raise ValueError(
                    f"midpoint_marker({midpoint}, {parent[0]}, {parent[1]}) phải nhận tất cả "
                    "điểm còn lại qua other_points để tự ẩn ký hiệu dễ gây hiểu lầm."
                )

        stated_equalities = [
            (tuple(sorted(left)), tuple(sorted(right)))
            for left, right in _explicit_segment_equality_pairs(drawing_facts)
        ]
        given_equal_pairs = list(stated_equalities)
        for first, second in _explicit_congruent_triangles(drawing_facts):
            given_equal_pairs.extend((
                (tuple(sorted((first[0], first[1]))), tuple(sorted((second[0], second[1])))),
                (tuple(sorted((first[1], first[2]))), tuple(sorted((second[1], second[2])))),
                (tuple(sorted((first[2], first[0]))), tuple(sorted((second[2], second[0])))),
            ))
        parent_equalities = {frozenset((left, right)) for left, right in stated_equalities}
        for match in re.finditer(
            r"tam\s+giác\s+(?:(?:nhọn\s+)?(?:vuông\s+)?cân\s+([A-Z]{3})\s+tại\s+([A-Z])"
            r"|(?:nhọn\s+)?([A-Z]{3})\s+(?:là\s+)?(?:vuông\s+)?cân\s+tại\s+([A-Z]))",
            drawing_facts,
            re.I,
        ):
            vertices = (match.group(1) or match.group(3)).upper()
            apex = (match.group(2) or match.group(4)).upper()
            others = [vertex for vertex in vertices if vertex != apex]
            if len(others) == 2:
                isosceles_pair = (
                    tuple(sorted((apex, others[0]))),
                    tuple(sorted((apex, others[1]))),
                )
                parent_equalities.add(frozenset(isosceles_pair))
                given_equal_pairs.append(isosceles_pair)

        for match in re.finditer(r"hình\s+thang\s+cân\s+([A-Z]{4})", drawing_facts, re.I):
            first, second, third, fourth = match.group(1).upper()
            given_equal_pairs.append((
                tuple(sorted((first, fourth))),
                tuple(sorted((second, third))),
            ))

        required_midpoint_info = [
            midpoint_call_by_relation[relation]
            for relation in required_midpoints
            if relation in midpoint_call_by_relation
        ]
        for index, first in enumerate(required_midpoint_info):
            for second in required_midpoint_info[index + 1:]:
                parents_equal = (
                    first["parent"] == second["parent"]
                    or frozenset((first["parent"], second["parent"])) in parent_equalities
                )
                if parents_equal and first["count"] != second["count"]:
                    raise ValueError(
                        "Các trung điểm của hai đoạn bằng nhau phải dùng cùng kiểu vạch."
                    )
                if not parents_equal and first["count"] == second["count"]:
                    raise ValueError(
                        "Các nhóm trung điểm chưa được chứng minh bằng nhau phải dùng số vạch khác nhau."
                    )

        allowed_equality_components = []
        for left, right in given_equal_pairs:
            touching = [
                component for component in allowed_equality_components
                if left in component or right in component
            ]
            merged = {left, right}
            for component in touching:
                merged.update(component)
                allowed_equality_components.remove(component)
            allowed_equality_components.append(merged)
        for midpoint, parent in required_midpoints:
            halves = {
                tuple(sorted((parent[0], midpoint))),
                tuple(sorted((midpoint, parent[1]))),
            }
            allowed_equality_components.append(halves)
        for segment_keys, _count in equality_groups:
            if segment_keys and not any(
                segment_keys <= component for component in allowed_equality_components
            ):
                raise ValueError(
                    "Không tự đánh dấu cạnh bằng nhau hoặc quan hệ chỉ xuất hiện trong phần "
                    "chứng minh; chỉ đánh dấu đẳng thức được nêu trong dữ kiện."
                )
        visible_helpers = {
            "interior_angle_marker", "equal_segment_marks", "midpoint_marker",
            "median_segment", "altitude_segment", "angle_bisector_segment",
            "perpendicular_bisector", "perpendicular_through_point", "ray", "infinite_line",
            "perpendicular_intersection_marker", "line_through_intersection", "safe_point_label",
        }
        assigned_visible_helpers = {}
        added_names = set()
        added_call_ids = set()
        construct = next(method for method in methods if method.name == "construct")
        defined_points = {
            node.id for node in ast.walk(construct)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
            and len(node.id) == 1 and node.id.isupper()
        }
        defined_points.update(
            key.value.upper()
            for node in ast.walk(construct)
            if isinstance(node, ast.Dict)
            for key in node.keys
            if (isinstance(key, ast.Constant) and isinstance(key.value, str)
                and len(key.value) == 1 and key.value.isupper())
        )
        for node in ast.walk(construct):
            if not isinstance(node, (ast.Tuple, ast.List)):
                continue
            labels_in_pair = {
                element.value.upper() for element in node.elts
                if (isinstance(element, ast.Constant) and isinstance(element.value, str)
                    and len(element.value) == 1 and element.value.isupper())
            }
            if labels_in_pair and any(isinstance(element, (ast.Name, ast.Subscript))
                                      for element in node.elts):
                defined_points.update(labels_in_pair)
        literal_labels = set()
        for node in ast.walk(construct):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            value = node.value.strip()
            if re.fullmatch(r"[A-Z]{1,12}", value):
                literal_labels.update(value)
            elif _EXTENDED_POINT_LABEL.fullmatch(value):
                literal_labels.add(value.upper())
        for node in ast.walk(construct):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "safe_point_label"
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
                and isinstance(node.args[1].value, str)
                and (
                    (len(node.args[1].value) == 1 and node.args[1].value.isupper())
                    or _EXTENDED_POINT_LABEL.fullmatch(node.args[1].value)
                )
            ):
                continue
            label = node.args[1].value.upper()
            defined_points.add(label)
            literal_labels.add(label)
        has_dot = any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "Dot"
            for node in ast.walk(construct)
        )
        has_label_drawing = any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in {"Text", "safe_point_label"}
            for node in ast.walk(construct)
        )
        if has_dot and has_label_drawing and expected_points <= literal_labels:
            defined_points.update(expected_points)
        missing_points = sorted(expected_points - defined_points)
        missing_labels = sorted((expected_points | expected_extended_labels) - literal_labels)
        for node in ast.walk(construct):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                value = node.value
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
                        and value.func.id in visible_helpers):
                    for target in targets:
                        if isinstance(target, ast.Name):
                            assigned_visible_helpers[id(value)] = target.id
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "self" and node.func.attr == "add"):
                for argument in node.args:
                    for child in ast.walk(argument):
                        if isinstance(child, ast.Name):
                            added_names.add(child.id)
                        if (isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
                                and child.func.id in visible_helpers):
                            added_call_ids.add(id(child))
        for node in ast.walk(construct):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in visible_helpers and id(node) not in added_call_ids):
                assigned_name = assigned_visible_helpers.get(id(node))
                if assigned_name not in added_names:
                    raise ValueError(
                        f"Kết quả {node.func.id} chưa được thêm vào hình bằng self.add(...)."
                    )
        polygon_words = ("tam giác", "tứ giác", "hình thang", "hình bình hành", "hình chữ nhật",
                         "hình thoi", "hình vuông", "hình diều", "đa giác")
        explicit_angles = {
            match.group(1).upper()
            for match in re.finditer(
                r"góc\s+([A-Z](?:[A-Z]{2})?)\s*(?:bằng|=)\s*\d+(?:[.,]\d+)?\s*(?:độ|°)?",
                problem,
                re.I,
            )
        }
        # Textbooks commonly compress equal numeric angles as
        # "Â = B̂ = ACD = 90°".  OCR may preserve the circumflex as a
        # combining mark, so fold accents before parsing the equality chain.
        folded_angles = _fold_geometry_notation(problem)
        folded_angles = re.sub(r"\s+", " ", folded_angles)
        for match in re.finditer(
            r"(?<![A-Z])((?:[A-Z]{1,3})(?:\s*=\s*(?:[A-Z]{1,3}))*)"
            r"\s*=\s*\d+(?:[.,]\d+)?\s*(?:°|DO)",
            folded_angles,
        ):
            explicit_angles.update(re.split(r"\s*=\s*", match.group(1)))
        # A stated right triangle carries an explicit 90-degree angle even when
        # the textbook writes only "vuông tại A" / "vuông cân tại A".
        for _names, _isosceles_apex, right_vertex in _stated_triangle_conditions(problem):
            if right_vertex:
                explicit_angles.add(right_vertex)
        isosceles_base_pairs: list[tuple[str, str]] = []
        for triangle_names, isosceles_apex, _right_vertex in _stated_triangle_conditions(problem):
            if isosceles_apex:
                bases = tuple(name for name in triangle_names if name != isosceles_apex)
                if len(bases) == 2:
                    isosceles_base_pairs.append(bases)
        required_angle_vertices = set(explicit_angles)
        for bases in isosceles_base_pairs:
            required_angle_vertices.update(bases)
        if required_angle_vertices and any(word in request for word in polygon_words):
            if (
                "tam giác" in request
                and len(explicit_angles) >= 2
                and not any(shape in request for shape in (
                    "tứ giác", "hình thang", "hình bình hành", "hình chữ nhật",
                    "hình thoi", "hình vuông", "hình diều",
                ))
                and "ray_intersection" not in called_names
            ):
                raise ValueError(
                    "Tam giác có từ hai góc đã biết phải dựng đỉnh bằng ray_intersection "
                    "để chọn đúng giao điểm phía trước của hai tia."
                )
            if "interior_angle_marker" not in called_names:
                raise ValueError("Góc trong đa giác phải dùng interior_angle_marker tại đúng đỉnh.")
            if direct_angle_calls:
                raise ValueError("Không dùng Angle trực tiếp cho góc đa giác; hãy dùng bộ kiểm tra góc trong.")
            if direct_arc_calls:
                raise ValueError("Không dùng Arc trực tiếp cho góc đa giác; mỗi góc chỉ dùng một interior_angle_marker.")
            if degree_text_calls:
                raise ValueError(
                    "interior_angle_marker đã có nhãn số đo; không được thêm Text số đo góc lần hai."
                )
            if interior_angle_calls != len(required_angle_vertices):
                raise ValueError(
                    f"Mỗi góc chỉ được ký hiệu một lần: hình cần {len(required_angle_vertices)} góc "
                    f"nhưng mã tạo {interior_angle_calls} ký hiệu."
                )
            if len(explicit_angles) > 1:
                styles_by_degrees = {}
                for call in interior_angle_nodes:
                    degrees_node = next(
                        (kw.value for kw in call.keywords if kw.arg == "degrees"),
                        call.args[2] if len(call.args) > 2 else None,
                    )
                    count_node = next(
                        (kw.value for kw in call.keywords if kw.arg == "mark_count"), None
                    )
                    if not (isinstance(count_node, ast.Constant)
                            and isinstance(count_node.value, int)):
                        raise ValueError(
                            "Khi hình có nhiều góc, mỗi ký hiệu phải ghi rõ mark_count."
                        )
                    if degrees_node is None:
                        continue
                    if not (isinstance(degrees_node, ast.Constant)
                            and isinstance(degrees_node.value, (int, float))):
                        raise ValueError("Số đo góc trong degrees phải là một hằng số.")
                    degree_value = float(degrees_node.value)
                    count_value = count_node.value
                    previous_count = styles_by_degrees.setdefault(degree_value, count_value)
                    if previous_count != count_value:
                        raise ValueError("Các góc bằng nhau phải dùng cùng số cung ký hiệu.")
                # A degree label already distinguishes unequal measured angles. Reusing one clean
                # arc is necessary when four or more different values are stated, because the
                # verified helper intentionally supports at most three stacked arcs.
            marker_styles_by_vertex: dict[str, int] = {}
            for call in interior_angle_nodes:
                if len(call.args) < 2:
                    continue
                vertices_node, index_node = call.args[0], call.args[1]
                count_node = next(
                    (kw.value for kw in call.keywords if kw.arg == "mark_count"), None,
                )
                if not (isinstance(vertices_node, (ast.List, ast.Tuple))
                        and isinstance(index_node, ast.Constant)
                        and isinstance(index_node.value, int)
                        and isinstance(count_node, ast.Constant)
                        and isinstance(count_node.value, int)):
                    continue
                vertex_names = [
                    item.id for item in vertices_node.elts if isinstance(item, ast.Name)
                ]
                if 0 <= index_node.value < len(vertex_names):
                    marker_styles_by_vertex[vertex_names[index_node.value]] = count_node.value
            for first_base, second_base in isosceles_base_pairs:
                if marker_styles_by_vertex.get(first_base) != marker_styles_by_vertex.get(second_base):
                    raise ValueError(
                        "Hai góc kề đáy của tam giác cân phải dùng cùng kiểu cung ký hiệu."
                    )
        elif ("phân giác" in request or "bisector" in request) and not explicit_angles:
            if direct_angle_calls or direct_arc_calls or "interior_angle_marker" in called_names:
                raise ValueError(
                    "Tia phân giác dùng hai cung bằng nhau từ angle_bisector_segment; "
                    "không ký hiệu thêm toàn bộ góc khi đề không cho số đo."
                )
        elif ("GOC" not in _fold_geometry_notation(drawing_request)
              and "ANGLE" not in _fold_geometry_notation(drawing_request)
              and "∠" not in drawing_request and "∡" not in drawing_request
              and not _explicit_congruent_triangles(drawing_facts)):
            if direct_angle_calls or direct_arc_calls or "interior_angle_marker" in called_names:
                raise ValueError("Đề không yêu cầu góc nên không được tự thêm ký hiệu góc.")
        required_helpers = (
            (("tam giác cân", "isosceles triangle"),
             ("equal_segment_marks", "interior_angle_marker")),
            (("hình thang cân", "isosceles trapezoid"),
             ("equal_segment_marks", "parallel_segment_marks")),
            (("trung điểm", "midpoint"), ("midpoint_marker",)),
            (("trung tuyến", "median"), ("median_segment",)),
            (("đường cao", "altitude"), ("altitude_segment",)),
            (("phân giác", "bisector"), ("angle_bisector_segment",)),
            (("trung trực", "perpendicular bisector"), ("perpendicular_bisector",)),
        )
        for phrases, helpers in required_helpers:
            if any(phrase in drawing_request for phrase in phrases):
                missing = [helper for helper in helpers if helper not in called_names]
                if missing:
                    raise ValueError("Thiếu phép dựng đã kiểm chứng: " + ", ".join(missing))
        for triangle_names, isosceles_apex, _right_vertex in _stated_triangle_conditions(problem):
            if not isosceles_apex:
                continue
            bases = [name for name in triangle_names if name != isosceles_apex]
            required_sides = {
                tuple(sorted((isosceles_apex, bases[0]))),
                tuple(sorted((isosceles_apex, bases[1]))),
            }
            if not any(required_sides <= segment_keys for segment_keys, _count in equality_groups):
                raise ValueError(
                    "Tam giác cân phải đánh dấu hai cạnh bên bằng nhau bằng equal_segment_marks."
                )
        if len(angle_bisector_calls) > 1:
            for call in angle_bisector_calls:
                boundary_node = next(
                    (keyword.value for keyword in call.keywords
                     if keyword.arg == "boundary_segments"),
                    None,
                )
                numbered_node = next(
                    (keyword.value for keyword in call.keywords if keyword.arg == "numbered"),
                    None,
                )
                if not isinstance(boundary_node, (ast.Tuple, ast.List)) or not boundary_node.elts:
                    raise ValueError(
                        "Bài có nhiều tia phân giác: mỗi tia phải dùng boundary_segments để "
                        "kéo dài liên tục tới cạnh của hình."
                    )
                if isinstance(numbered_node, ast.Constant) and numbered_node.value is False:
                    raise ValueError(
                        "Bài có nhiều góc con tại đỉnh nên không được tắt đánh số góc 1, 2."
                    )

        compact_intersection_points = set()
        for match in re.finditer(
            r"(?:cắt|Cắt)\s+nhau\s+tại\s+các\s+điểm\s+((?:[A-Z]\s*,\s*)+[A-Z])",
            problem,
        ):
            compact_intersection_points.update(re.findall(r"[A-Z]", match.group(1).upper()))
        for point_name in compact_intersection_points:
            label_calls = [
                node for node in ast.walk(construct)
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "safe_point_label" and len(node.args) >= 2
                    and isinstance(node.args[0], ast.Name) and node.args[0].id == point_name
                    and isinstance(node.args[1], ast.Constant)
                    and node.args[1].value == point_name)
            ]
            compact_distance = None
            if label_calls:
                compact_distance = next(
                    (keyword.value.value for keyword in label_calls[0].keywords
                     if keyword.arg == "distance"
                     and isinstance(keyword.value, ast.Constant)
                     and isinstance(keyword.value.value, (int, float))),
                    None,
                )
            if compact_distance is None or not 0.28 <= float(compact_distance) <= 0.42:
                raise ValueError(
                    f"Nhãn điểm trong {point_name} phải bám gần điểm bằng "
                    "safe_point_label(..., distance=0.32 đến 0.42)."
                )
        perpendicular_clauses = list(re.finditer(
            r"(?:qua|từ)\s+([A-Z])\b[^.]{0,100}?vuông\s+góc\s+với\s+([A-Z]{2})\b",
            drawing_facts,
            re.I,
        ))
        for relation in perpendicular_clauses:
            through = relation.group(1).upper()
            reference = relation.group(2).upper()
            clause_end = drawing_facts.find(".", relation.end())
            if clause_end < 0:
                clause_end = len(drawing_facts)
            clause = drawing_facts[relation.start():clause_end]
            named_end_match = re.search(
                r"cắt\s+(?:đường\s+thẳng\s+)?[A-Z]{2}\s+tại\s+([A-Z])\b",
                clause,
                re.I,
            )
            named_end = named_end_match.group(1).upper() if named_end_match else None
            verified = False
            for node in ast.walk(construct):
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id == "perpendicular_through_point"
                        and len(node.args) >= 3
                        and all(isinstance(argument, ast.Name) for argument in node.args[:3])):
                    continue
                same_relation = (
                    node.args[0].id == through
                    and {node.args[1].id, node.args[2].id} == set(reference)
                )
                includes_named_end = (
                    named_end is None
                    or (len(node.args) >= 4 and isinstance(node.args[3], ast.Name)
                        and node.args[3].id == named_end)
                )
                if same_relation and includes_named_end:
                    verified = True
                    break
            if not verified:
                detail = f" và đi qua {named_end}" if named_end else ""
                raise ValueError(
                    f"Đường phụ qua {through} vuông góc với {reference}{detail} phải dùng "
                    "perpendicular_through_point để vẽ ký hiệu góc vuông riêng."
                )
        explicit_perpendiculars = re.finditer(
            r"\b([A-Z])([A-Z])\s+vuông\s+góc\s+với\s+([A-Z]{2})\s+tại\s+([A-Z])\b",
            drawing_facts,
            re.I,
        )
        for relation in explicit_perpendiculars:
            first_start, first_end, reference, intersection = (
                value.upper() for value in relation.groups()
            )
            apex = first_start if first_end == intersection else first_end
            verified = False
            for node in ast.walk(construct):
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id in {"altitude_segment", "perpendicular_through_point"}
                        and len(node.args) >= 4
                        and all(isinstance(argument, ast.Name) for argument in node.args[:4])):
                    continue
                if node.func.id == "altitude_segment":
                    matches = (
                        node.args[0].id == apex
                        and node.args[1].id == intersection
                        and {node.args[2].id, node.args[3].id} == set(reference)
                    )
                else:
                    matches = (
                        node.args[0].id == apex
                        and {node.args[1].id, node.args[2].id} == set(reference)
                        and node.args[3].id == intersection
                    )
                if matches:
                    verified = True
                    break
            if not verified:
                raise ValueError(
                    f"Thiếu đường {first_start}{first_end} và ký hiệu vuông góc riêng tại "
                    f"{intersection} với {reference}."
                )
        grouped_perpendiculars = re.finditer(
            r"\b([A-Z]{2})(?:\s+và\s+([A-Z]{2}))\s+vuông\s+góc\s+với\s+([A-Z]{2})\b",
            drawing_facts,
            re.I,
        )
        for relation in grouped_perpendiculars:
            first, second, reference = (value.upper() for value in relation.groups())
            for segment in (first, second):
                apex, intersection = segment
                verified = any(
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "altitude_segment"
                    and len(node.args) >= 4
                    and all(isinstance(argument, ast.Name) for argument in node.args[:4])
                    and node.args[0].id == apex
                    and node.args[1].id == intersection
                    and {node.args[2].id, node.args[3].id} == set(reference)
                    for node in ast.walk(construct)
                )
                if not verified:
                    raise ValueError(
                        f"Thiếu đường {segment} và ký hiệu vuông góc riêng tại "
                        f"{intersection} với {reference}."
                    )
        grouped_feet = {
            segment[1]
            for relation in re.finditer(
                r"\b([A-Z]{2})(?:\s+và\s+([A-Z]{2}))\s+vuông\s+góc\s+với\s+([A-Z]{2})\b",
                drawing_facts,
                re.I,
            )
            for segment in (relation.group(1).upper(), relation.group(2).upper())
        }
        stated_equalities = [
            (tuple(sorted(left)), tuple(sorted(right)))
            for left, right in _explicit_segment_equality_pairs(drawing_facts)
        ]
        if stated_equalities:
            if "equal_segment_marks" not in called_names:
                raise ValueError("Đẳng thức hai đoạn thẳng phải có ký hiệu bằng nhau.")
        standard_shapes = ("hình bình hành", "hình chữ nhật", "hình vuông", "hình thoi")
        explicit_mark_request = any(
            phrase in drawing_request
            for phrase in (
                "đánh dấu cạnh", "đánh dấu các cạnh", "ký hiệu cạnh", "kí hiệu cạnh",
                "đánh dấu đoạn", "ký hiệu đoạn", "kí hiệu đoạn",
            )
        )
        if any(shape in drawing_request for shape in standard_shapes) and not explicit_mark_request:
            equality_components = []
            for left, right in stated_equalities:
                touching = [
                    component for component in equality_components
                    if left in component or right in component
                ]
                merged = {left, right}
                for component in touching:
                    merged.update(component)
                    equality_components.remove(component)
                equality_components.append(merged)
            for segment_keys, _count in equality_groups:
                if segment_keys and not any(
                    segment_keys <= component for component in equality_components
                ):
                    raise ValueError(
                        "Không tự đánh dấu cạnh bằng nhau của hình bình hành, hình chữ nhật, "
                        "hình vuông hoặc hình thoi khi đề không cho đẳng thức đó."
                    )
        if (_has_positive_parallel_relation(drawing_facts)
                and "parallel_segment_marks" not in called_names):
            raise ValueError(
                "Thiếu kiểm tra quan hệ song song được nêu trực tiếp trong đề bằng "
                "parallel_segment_marks((A, B), (C, D))."
            )
        if any(phrase in request for phrase in ("tia đối", "opposite ray")):
            if "opposite_ray_point" not in called_names:
                raise ValueError("Điểm trên tia đối phải được dựng bằng opposite_ray_point.")
        paired_intersection_matches = re.findall(
            r"\b([A-Z]{2})\s+cắt\s+([A-Z]{2})\s+tại\s+([A-Z])\b",
            problem,
            re.I,
        )
        paired_intersection_matches += re.findall(
            r"\b([A-Z]{2})\s+và\s+([A-Z]{2})\s+cắt\s+nhau\s+tại\s+([A-Z])\b",
            problem,
            re.I,
        )
        paired_intersections = list(dict.fromkeys(
            (left.upper(), right.upper(), intersection.upper())
            for left, right, intersection in paired_intersection_matches
        ))
        if any(shape in drawing_request for shape in ("hình thoi", "hình vuông")):
            for left, right, intersection in paired_intersections:
                marker_key = (
                    tuple(sorted((tuple(sorted(left)), tuple(sorted(right))))),
                    intersection,
                )
                if marker_key not in perpendicular_marker_keys:
                    raise ValueError(
                        f"Hai đường chéo {left} và {right} của hình thoi hoặc hình vuông "
                        f"vuông góc tại {intersection}; chỉ vẽ đúng một ký hiệu bằng "
                        "perpendicular_intersection_marker."
                    )
        focus_intersections = {intersection for _left, _right, intersection in paired_intersections}
        required_focus = grouped_feet | focus_intersections
        if len(required_focus) >= 3:
            spacing_calls = [
                node for node in ast.walk(construct)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "layout_spacing_check"
            ]
            covers_focus = any(
                required_focus <= {
                    argument.id for argument in call.args if isinstance(argument, ast.Name)
                }
                for call in spacing_calls
            )
            if not covers_focus:
                raise ValueError(
                    "Các điểm phụ " + ", ".join(sorted(required_focus))
                    + " phải được kiểm tra độ thoáng bằng layout_spacing_check."
                )

        def carrier_is_drawn(carrier: str, intersection: str) -> bool:
            drawn_line_pairs = set()
            for assignment in ast.walk(construct):
                if not isinstance(assignment, ast.Assign):
                    continue
                if not (
                    isinstance(assignment.value, ast.Call)
                    and isinstance(assignment.value.func, ast.Name)
                    and assignment.value.func.id in {"Line", "line_through_intersection"}
                    and len(assignment.value.args) >= 2
                    and all(isinstance(value, ast.Name) for value in assignment.value.args[:2])
                ):
                    continue
                assigned_names = {
                    target.id for target in assignment.targets if isinstance(target, ast.Name)
                }
                if not assigned_names & added_names:
                    continue
                if assignment.value.func.id == "Line":
                    drawn_line_pairs.add(tuple(sorted((
                        assignment.value.args[0].id,
                        assignment.value.args[1].id,
                    ))))
                    continue
                if ({assignment.value.args[0].id, assignment.value.args[1].id} == set(carrier)
                        and len(assignment.value.args) >= 3
                        and isinstance(assignment.value.args[2], ast.Name)
                        and assignment.value.args[2].id == intersection):
                    return True
            for add_call in ast.walk(construct):
                if not (
                    isinstance(add_call, ast.Call)
                    and isinstance(add_call.func, ast.Attribute)
                    and isinstance(add_call.func.value, ast.Name)
                    and add_call.func.value.id == "self"
                    and add_call.func.attr == "add"
                ):
                    continue
                for argument in add_call.args:
                    for child in ast.walk(argument):
                        if not (
                            isinstance(child, ast.Call)
                            and isinstance(child.func, ast.Name)
                            and child.func.id in {"Line", "line_through_intersection"}
                            and len(child.args) >= 2
                            and all(isinstance(value, ast.Name) for value in child.args[:2])
                        ):
                            continue
                        if child.func.id == "Line":
                            drawn_line_pairs.add(tuple(sorted((
                                child.args[0].id,
                                child.args[1].id,
                            ))))
                            continue
                        if ({child.args[0].id, child.args[1].id} == set(carrier)
                                and len(child.args) >= 3 and isinstance(child.args[2], ast.Name)
                                and child.args[2].id == intersection):
                            return True
            full_carrier = tuple(sorted(carrier))
            if full_carrier in drawn_line_pairs:
                return True
            first_half = tuple(sorted((carrier[0], intersection)))
            second_half = tuple(sorted((intersection, carrier[1])))
            if first_half in drawn_line_pairs and second_half in drawn_line_pairs:
                return True
            for node in ast.walk(construct):
                if not (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in {"median_segment", "altitude_segment"}
                    and len(node.args) >= 2
                    and all(isinstance(argument, ast.Name) for argument in node.args[:2])
                    and {node.args[0].id, node.args[1].id} == set(carrier)
                ):
                    continue
                assigned_name = assigned_visible_helpers.get(id(node))
                if id(node) in added_call_ids or assigned_name in added_names:
                    return True
            return False

        for left, right, intersection in paired_intersections:
            for carrier in (left, right):
                if not carrier_is_drawn(carrier, intersection):
                    raise ValueError(
                        f"Hai đoạn {left} và {right} cắt nhau tại {intersection} nên phải vẽ "
                        f"đầy đủ đoạn {carrier} đi qua giao điểm."
                    )

        paired_right_sides = {
            (right, intersection) for _left, right, intersection in paired_intersections
        }
        intersections = re.findall(
            r"cắt\s+(?:đường\s+thẳng\s+)?([A-Z]{2})\s+tại\s+([A-Z])\b",
            problem,
            re.I,
        )
        for carrier_name, intersection_name in intersections:
            carrier = carrier_name.upper()
            intersection = intersection_name.upper()
            if (carrier, intersection) in paired_right_sides:
                continue
            has_extension = any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "line_through_intersection"
                and len(node.args) >= 3
                and all(isinstance(argument, ast.Name) for argument in node.args[:3])
                and {node.args[0].id, node.args[1].id} == set(carrier)
                and node.args[2].id == intersection
                for node in ast.walk(construct)
            )
            if not has_extension:
                raise ValueError(
                    f"Đường thẳng {carrier} phải được kéo dài tới giao điểm {intersection} "
                    "bằng line_through_intersection."
                )
        through_parallel = re.search(
            r"qua\s+([A-Z])\s*,?\s*song\s+song\s+với\s+([A-Z]{2}).*?"
            r"cắt\s+(?:đường\s+thẳng\s+)?[A-Z]{2}\s+tại\s+([A-Z])\b",
            problem,
            re.I | re.S,
        )
        if through_parallel:
            through, reference, intersection = (value.upper() for value in through_parallel.groups())
            required_segments = {
                tuple(sorted((through, intersection))),
                tuple(sorted(reference)),
            }
            verified = False
            for call in parallel_segment_calls:
                segments = {
                    tuple(sorted(point.id for point in argument.elts))
                    for argument in call.args
                    if (isinstance(argument, (ast.Tuple, ast.List))
                        and len(argument.elts) == 2
                        and all(isinstance(point, ast.Name) for point in argument.elts))
                }
                if required_segments <= segments:
                    verified = True
                    break
            if not verified:
                raise ValueError(
                    f"Phải kiểm tra trực tiếp {through}{intersection} song song với {reference} "
                    "trong cùng một lần gọi parallel_segment_marks."
                )
        if "fit_scene_to_frame" not in called_names:
            raise ValueError("Thiếu fit_scene_to_frame(self) để giữ toàn bộ hình trong khung.")
        if missing_points:
            raise ValueError(
                "Thiếu điểm được nêu trong đề: " + ", ".join(missing_points)
                + ". Hãy khai báo từng điểm bằng biến chữ hoa riêng và gắn Dot + nhãn rõ ràng."
            )
        if missing_labels:
            raise ValueError("Thiếu nhãn điểm trên hình: " + ", ".join(missing_labels))


def _explicit_parallel_relations(problem: str | None) -> list[tuple[str, str]]:
    """Return segment pairs that the givens explicitly state are parallel."""
    if not problem:
        return []
    facts = _normalize_geometry_notation(_drawing_facts_text(problem))
    patterns = (
        r"\b([A-Z]{2})\s*(?://|∥|\\parallel)\s*([A-Z]{2})\b",
        r"\b([A-Z]{2})\s+song\s+song(?:\s+với)?\s+([A-Z]{2})\b",
    )
    relations: list[tuple[str, str]] = []
    for pattern in patterns:
        for match in re.finditer(pattern, facts, re.I):
            relation = (match.group(1).upper(), match.group(2).upper())
            if relation not in relations and relation[::-1] not in relations:
                relations.append(relation)
    return relations


def _ensure_explicit_parallel_verifiers(code: str, problem: str | None) -> str:
    """Deterministically add omitted invisible checks for stated parallel sides.

    DeepSeek occasionally constructs genuinely parallel coordinates but forgets the
    required verifier call.  That omission should not consume several API retries or
    prevent an otherwise complete diagram from rendering.
    """
    relations = _explicit_parallel_relations(problem)
    if not relations:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    scene_class = next(
        (node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "GeoScene"),
        None,
    )
    construct = next(
        (
            node for node in (scene_class.body if scene_class else [])
            if isinstance(node, ast.FunctionDef) and node.name == "construct"
        ),
        None,
    )
    if construct is None:
        return code

    defined_points = {
        target.id
        for node in ast.walk(construct)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name) and re.fullmatch(r"[A-Z]", target.id)
    }

    def relation_key(left: str, right: str) -> frozenset[tuple[str, str]]:
        return frozenset((tuple(sorted(left)), tuple(sorted(right))))

    verified = set()
    for node in ast.walk(construct):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "parallel_segment_marks"
        ):
            continue
        segments = []
        for argument in node.args:
            if (
                isinstance(argument, (ast.Tuple, ast.List))
                and len(argument.elts) == 2
                and all(isinstance(point, ast.Name) for point in argument.elts)
            ):
                segments.append(tuple(sorted(point.id for point in argument.elts)))
        for index, first in enumerate(segments):
            for second in segments[index + 1:]:
                verified.add(frozenset((first, second)))

    missing = [
        (left, right) for left, right in relations
        if relation_key(left, right) not in verified
        and set(left + right) <= defined_points
    ]
    if not missing:
        return code

    fit_call = next(
        (
            node for node in ast.walk(construct)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "fit_scene_to_frame"
        ),
        None,
    )
    if fit_call is None:
        return code

    lines = code.rstrip().splitlines()
    insertion_index = fit_call.lineno - 1
    indent = re.match(r"\s*", lines[insertion_index]).group(0)
    verifier_lines = [
        f"{indent}self.add(parallel_segment_marks(({left[0]}, {left[1]}), "
        f"({right[0]}, {right[1]}), count=1))"
        for left, right in missing
    ]
    lines[insertion_index:insertion_index] = verifier_lines

    imports_helper = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "geo_draw.geometry_primitives"
        and any(alias.name in {"parallel_segment_marks", "*"} for alias in node.names)
        for node in tree.body
    )
    if not imports_helper:
        import_nodes = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        import_index = max((node.end_lineno or node.lineno) for node in import_nodes)
        lines.insert(
            import_index,
            "from geo_draw.geometry_primitives import parallel_segment_marks",
        )
    return "\n".join(lines) + "\n"


def _ordinary_polygons(problem: str | None) -> list[str]:
    """Find original polygons described without a special type in the givens."""
    if not problem:
        return []
    facts = _drawing_facts_text(problem)
    folded = _fold_geometry_notation(facts)
    explicit_angle_names: set[str] = set()
    for match in re.finditer(
        r"(?<![A-Z])((?:[A-Z]{1,3})(?:\s*=\s*(?:[A-Z]{1,3}))*)"
        r"\s*=\s*\d+(?:[.,]\d+)?\s*(?:°|DO)",
        folded,
    ):
        explicit_angle_names.update(re.split(r"\s*=\s*", match.group(1)))
    found = []
    for kind, size in (("tam\\s+giác", 3), ("tứ\\s+giác", 4)):
        pattern = rf"\b{kind}\s+(?:\\?\(\s*)?([A-Z]{{{size}}})(?![A-Z])"
        for match in re.finditer(pattern, facts, re.I):
            names = match.group(1).upper()
            if len(set(names)) != size or names in found:
                continue
            if size == 3 and any(
                len(angle) == 3 and set(angle) == set(names)
                for angle in explicit_angle_names
            ):
                continue
            if size == 3:
                special = (
                    rf"tam\s+giác\s+(?:cân|đều|vuông)\s+{names}\b",
                    rf"tam\s+giác\s+{names}\s+(?:là\s+)?(?:cân|đều|vuông)\b",
                )
            else:
                special = (
                    rf"(?:tứ\s+giác\s+)?{names}\s+là\s+hình\s+"
                    r"(?:thang|bình\s+hành|chữ\s+nhật|vuông|thoi|diều)\b",
                )
            if not any(re.search(special_pattern, problem, re.I) for special_pattern in special):
                found.append(names)
    return found


def _stated_triangle_conditions(problem: str | None) -> list[tuple[str, str | None, str | None]]:
    """Return (triangle names, isosceles apex, right vertex) from stated givens."""
    if not problem:
        return []
    facts = _fold_geometry_notation(_drawing_facts_text(problem))
    conditions: list[tuple[str, str | None, str | None]] = []
    patterns = (
        r"TAM\s+GIAC\s+([A-Z]{3})\s+VUONG\s+CAN\s+TAI\s+([A-Z])",
        r"TAM\s+GIAC\s+VUONG\s+CAN\s+([A-Z]{3})\s+TAI\s+([A-Z])",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, facts):
            item = (match.group(1), match.group(2), match.group(2))
            if item not in conditions:
                conditions.append(item)
    for match in re.finditer(
        r"TAM\s+GIAC\s+(?:NHON\s+)?CAN\s+([A-Z]{3})\s+TAI\s+([A-Z])", facts,
    ):
        item = (match.group(1), match.group(2), None)
        if item not in conditions:
            conditions.append(item)
    triangle_names = {
        match.group(1)
        for match in re.finditer(
            r"TAM\s+GIAC\s+(?:NHON\s+)?([A-Z]{3})(?![A-Z])", facts,
        )
    }
    for names in triangle_names:
        isosceles = re.search(
            rf"TAM\s+GIAC\s+(?:NHON\s+)?{names}\s+(?:LA\s+)?CAN\s+TAI\s+([A-Z])",
            facts,
        )
        right = re.search(
            rf"TAM\s+GIAC\s+(?:NHON\s+)?{names}\s+(?:LA\s+)?VUONG\s+TAI\s+([A-Z])",
            facts,
        )
        if isosceles or right:
            item = (
                names,
                isosceles.group(1) if isosceles else None,
                right.group(1) if right else None,
            )
            if item not in conditions:
                conditions.append(item)
    return conditions


def _ensure_triangle_shape_checks(code: str, problem: str | None) -> str:
    """Inject trusted numerical checks for every stated right/isosceles triangle."""
    conditions = _stated_triangle_conditions(problem)
    if not conditions:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    scene_class = next(
        (node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "GeoScene"),
        None,
    )
    construct = next(
        (node for node in (scene_class.body if scene_class else [])
         if isinstance(node, ast.FunctionDef) and node.name == "construct"),
        None,
    )
    if construct is None:
        return code
    fit_call = next(
        (node for node in ast.walk(construct)
         if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
         and node.func.id == "fit_scene_to_frame"),
        None,
    )
    if fit_call is None:
        return code
    defined = {
        target.id
        for node in ast.walk(construct)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name) and re.fullmatch(r"[A-Z]", target.id)
    }
    existing = {
        keyword.value.value
        for node in ast.walk(construct)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "triangle_shape_check"
        for keyword in node.keywords
        if keyword.arg == "names" and isinstance(keyword.value, ast.Constant)
    }
    checks = []
    for names, apex, right in conditions:
        if not set(names) <= defined or names in existing:
            continue
        args = ", ".join(names)
        checks.append(
            f"triangle_shape_check({args}, names={names!r}, "
            f"isosceles_apex={apex!r}, right_vertex={right!r})"
        )
    if not checks:
        return code
    lines = code.rstrip().splitlines()
    insertion_index = fit_call.lineno - 1
    indent = re.match(r"\s*", lines[insertion_index]).group(0)
    lines[insertion_index:insertion_index] = [f"{indent}{check}" for check in checks]
    imports_helper = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "geo_draw.geometry_primitives"
        and any(alias.name in {"triangle_shape_check", "*"} for alias in node.names)
        for node in tree.body
    )
    if not imports_helper:
        import_nodes = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        import_index = max(node.end_lineno or node.lineno for node in import_nodes)
        lines.insert(import_index, "from geo_draw.geometry_primitives import triangle_shape_check")
    return "\n".join(lines) + "\n"


def _ensure_stated_right_angle_markers(code: str, problem: str | None) -> str:
    """Add a visible square for every right-triangle vertex stated in the givens."""
    conditions = _stated_triangle_conditions(problem)
    required = [(names, right) for names, _apex, right in conditions if right]
    if not required:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    scene_class = next(
        (node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "GeoScene"),
        None,
    )
    construct = next(
        (node for node in (scene_class.body if scene_class else [])
         if isinstance(node, ast.FunctionDef) and node.name == "construct"),
        None,
    )
    if construct is None:
        return code
    fit_call = next(
        (node for node in ast.walk(construct)
         if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
         and node.func.id == "fit_scene_to_frame"),
        None,
    )
    if fit_call is None:
        return code
    defined = {
        target.id
        for node in ast.walk(construct)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name) and re.fullmatch(r"[A-Z]", target.id)
    }
    existing_vertices: set[str] = set()
    for node in ast.walk(construct):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "interior_angle_marker" and len(node.args) >= 2):
            continue
        points, index = node.args[0], node.args[1]
        if isinstance(points, (ast.List, ast.Tuple)) and isinstance(index, ast.Constant):
            names = [item.id for item in points.elts if isinstance(item, ast.Name)]
            if isinstance(index.value, int) and 0 <= index.value < len(names):
                existing_vertices.add(names[index.value])
    additions = []
    for names, right in required:
        if set(names) <= defined and right not in existing_vertices:
            additions.append(
                f"self.add(interior_angle_marker([{', '.join(names)}], {names.index(right)}, "
                "degrees=90, mark_count=1))"
            )
            existing_vertices.add(right)
    if not additions:
        return code
    lines = code.rstrip().splitlines()
    insertion_index = fit_call.lineno - 1
    indent = re.match(r"\s*", lines[insertion_index]).group(0)
    lines[insertion_index:insertion_index] = [f"{indent}{line}" for line in additions]
    imports_helper = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "geo_draw.geometry_primitives"
        and any(alias.name in {"interior_angle_marker", "*"} for alias in node.names)
        for node in tree.body
    )
    if not imports_helper:
        import_nodes = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        import_index = max(node.end_lineno or node.lineno for node in import_nodes)
        lines.insert(import_index, "from geo_draw.geometry_primitives import interior_angle_marker")
    return "\n".join(lines) + "\n"


def _ensure_isosceles_triangle_property_marks(code: str, problem: str | None) -> str:
    """Inject the defining equal-leg ticks and equal-base-angle arcs when omitted."""
    conditions = [
        (names, apex) for names, apex, _right in _stated_triangle_conditions(problem)
        if apex
    ]
    if not conditions:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    scene_class = next(
        (node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "GeoScene"),
        None,
    )
    construct = next(
        (node for node in (scene_class.body if scene_class else [])
         if isinstance(node, ast.FunctionDef) and node.name == "construct"),
        None,
    )
    if construct is None:
        return code
    fit_call = next(
        (node for node in ast.walk(construct)
         if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
         and node.func.id == "fit_scene_to_frame"),
        None,
    )
    if fit_call is None:
        return code

    equality_groups: list[tuple[set[tuple[str, str]], int]] = []
    used_equality_counts: set[int] = set()
    angle_styles: dict[str, int] = {}
    for node in ast.walk(construct):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
            continue
        count_node = next((kw.value for kw in node.keywords if kw.arg == "count"), None)
        count = count_node.value if isinstance(count_node, ast.Constant) else 1
        if node.func.id == "equal_segment_marks":
            segments = {
                tuple(sorted(item.id for item in argument.elts))
                for argument in node.args
                if (isinstance(argument, (ast.Tuple, ast.List))
                    and len(argument.elts) == 2
                    and all(isinstance(item, ast.Name) for item in argument.elts))
            }
            equality_groups.append((segments, count))
            if isinstance(count, int):
                used_equality_counts.add(count)
        elif node.func.id == "midpoint_marker" and isinstance(count, int):
            used_equality_counts.add(count)
        elif node.func.id == "interior_angle_marker" and len(node.args) >= 2:
            vertices_node, index_node = node.args[:2]
            mark_node = next((kw.value for kw in node.keywords if kw.arg == "mark_count"), None)
            if not (isinstance(vertices_node, (ast.List, ast.Tuple))
                    and isinstance(index_node, ast.Constant)
                    and isinstance(index_node.value, int)
                    and isinstance(mark_node, ast.Constant)
                    and isinstance(mark_node.value, int)):
                continue
            vertices = [item.id for item in vertices_node.elts if isinstance(item, ast.Name)]
            if 0 <= index_node.value < len(vertices):
                angle_styles[vertices[index_node.value]] = mark_node.value

    folded = _fold_geometry_notation(_drawing_facts_text(problem or ""))
    explicit_measures = {
        match.group(1): float(match.group(2).replace(",", "."))
        for match in re.finditer(
            r"(?:(?:GOC|M)\s*)?([A-Z])\s*(?:=|BANG)\s*"
            r"(\d+(?:[.,]\d+)?)\s*(?:°|DO)",
            folded,
        )
    }
    additions: list[str] = []
    for names, apex in conditions:
        bases = [name for name in names if name != apex]
        required_sides = {
            tuple(sorted((apex, bases[0]))),
            tuple(sorted((apex, bases[1]))),
        }
        if not any(required_sides <= segments for segments, _count in equality_groups):
            count = next((value for value in range(1, 4) if value not in used_equality_counts), 1)
            additions.append(
                f"self.add(equal_segment_marks(({apex}, {bases[0]}), "
                f"({apex}, {bases[1]}), count={count}))"
            )
            used_equality_counts.add(count)
        base_style = angle_styles.get(bases[0]) or angle_styles.get(bases[1]) or 1
        for base in bases:
            if base in angle_styles:
                continue
            degree = (
                f", degrees={explicit_measures[base]:g}"
                if base in explicit_measures else ""
            )
            additions.append(
                f"self.add(interior_angle_marker([{', '.join(names)}], "
                f"{names.index(base)}{degree}, mark_count={base_style}))"
            )
            angle_styles[base] = base_style
    if not additions:
        return code
    lines = code.rstrip().splitlines()
    insertion_index = fit_call.lineno - 1
    indent = re.match(r"\s*", lines[insertion_index]).group(0)
    lines[insertion_index:insertion_index] = [f"{indent}{line}" for line in additions]
    imported = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom)
        and node.module == "geo_draw.geometry_primitives"
        for alias in node.names
    }
    missing_imports = [
        name for name in ("equal_segment_marks", "interior_angle_marker")
        if name not in imported and "*" not in imported
    ]
    if missing_imports:
        import_nodes = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        import_index = max(node.end_lineno or node.lineno for node in import_nodes)
        lines.insert(
            import_index,
            "from geo_draw.geometry_primitives import " + ", ".join(missing_imports),
        )
    return "\n".join(lines) + "\n"


def _classification_shapes(problem: str | None) -> list[str]:
    """Return every explicitly named polygon whose boundary must be visible."""
    if not problem:
        return []
    folded = _fold_geometry_notation(problem)
    found: list[str] = []
    patterns = (
        r"\bTU\s+GIAC\s+([A-Z]{4})(?![A-Z])",
        r"\bTAM\s+GIAC\s+([A-Z]{3})(?![A-Z])",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, folded):
            names = match.group(1)
            if len(set(names)) == len(names) and names not in found:
                found.append(names)
    return found


def _stated_polygons(problem: str | None) -> list[str]:
    """Return every triangle/quadrilateral introduced in the problem givens."""
    if not problem:
        return []
    facts = _fold_geometry_notation(_drawing_facts_text(problem))
    found: list[str] = []
    for size, word in ((3, r"TAM\s+GIAC"), (4, r"TU\s+GIAC")):
        for match in re.finditer(rf"\b{word}\s+([A-Z]{{{size}}})(?![A-Z])", facts):
            names = match.group(1)
            if len(set(names)) == size and names not in found:
                found.append(names)
    for match in re.finditer(
        r"\bTAM\s+GIAC\s+(?:VUONG\s+)?CAN\s+([A-Z]{3})(?![A-Z])", facts,
    ):
        names = match.group(1)
        if len(set(names)) == 3 and names not in found:
            found.append(names)
    return found


def _ensure_upright_polygon_checks(code: str, problem: str | None) -> str:
    """Inject an invisible check that rejects globally tilted main figures."""
    polygons = _stated_polygons(problem)
    if not polygons:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    scene_class = next(
        (node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "GeoScene"),
        None,
    )
    construct = next(
        (node for node in (scene_class.body if scene_class else [])
         if isinstance(node, ast.FunctionDef) and node.name == "construct"),
        None,
    )
    if construct is None:
        return code
    fit_call = next(
        (node for node in ast.walk(construct)
         if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
         and node.func.id == "fit_scene_to_frame"),
        None,
    )
    if fit_call is None:
        return code
    defined = {
        target.id
        for node in ast.walk(construct)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name) and re.fullmatch(r"[A-Z]", target.id)
    }
    existing = {
        keyword.value.value
        for node in ast.walk(construct)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "upright_polygon_check"
        for keyword in node.keywords
        if keyword.arg == "names" and isinstance(keyword.value, ast.Constant)
    }
    additions = [
        f"upright_polygon_check([{', '.join(names)}], names={names!r})"
        for names in polygons if set(names) <= defined and names not in existing
    ]
    if not additions:
        return code
    lines = code.rstrip().splitlines()
    insertion_index = fit_call.lineno - 1
    indent = re.match(r"\s*", lines[insertion_index]).group(0)
    lines[insertion_index:insertion_index] = [f"{indent}{line}" for line in additions]
    imports_helper = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "geo_draw.geometry_primitives"
        and any(alias.name in {"upright_polygon_check", "*"} for alias in node.names)
        for node in tree.body
    )
    if not imports_helper:
        import_nodes = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        import_index = max(node.end_lineno or node.lineno for node in import_nodes)
        lines.insert(import_index, "from geo_draw.geometry_primitives import upright_polygon_check")
    return "\n".join(lines) + "\n"


def _ensure_classification_shape_edges(code: str, problem: str | None) -> str:
    """Draw every boundary edge of each triangle/quadrilateral explicitly named in the task."""
    shapes = _classification_shapes(problem)
    if not shapes:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    scene_class = next(
        (node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "GeoScene"),
        None,
    )
    construct = next(
        (node for node in (scene_class.body if scene_class else [])
         if isinstance(node, ast.FunctionDef) and node.name == "construct"),
        None,
    )
    if construct is None:
        return code
    fit_call = next(
        (node for node in ast.walk(construct)
         if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
         and node.func.id == "fit_scene_to_frame"),
        None,
    )
    if fit_call is None:
        return code
    defined = {
        target.id
        for node in ast.walk(construct)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name) and re.fullmatch(r"[A-Z]", target.id)
    }
    existing_edges: set[frozenset[str]] = set()
    for node in ast.walk(construct):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
            continue
        if node.func.id == "Line" and len(node.args) >= 2:
            if all(isinstance(arg, ast.Name) for arg in node.args[:2]):
                existing_edges.add(frozenset((node.args[0].id, node.args[1].id)))
        elif node.func.id == "Polygon":
            vertices = [arg.id for arg in node.args if isinstance(arg, ast.Name)]
            if len(vertices) >= 3:
                for index, first in enumerate(vertices):
                    existing_edges.add(frozenset((first, vertices[(index + 1) % len(vertices)])))
    missing: list[tuple[str, str]] = []
    for names in shapes:
        if not set(names) <= defined:
            continue
        for index, first in enumerate(names):
            second = names[(index + 1) % len(names)]
            edge = frozenset((first, second))
            if edge not in existing_edges:
                missing.append((first, second))
                existing_edges.add(edge)
    if not missing:
        return code
    lines = code.rstrip().splitlines()
    insertion_index = fit_call.lineno - 1
    indent = re.match(r"\s*", lines[insertion_index]).group(0)
    edge_calls = ", ".join(f"Line({first}, {second})" for first, second in missing)
    lines.insert(insertion_index, f"{indent}self.add({edge_calls})")
    return "\n".join(lines) + "\n"


def _ensure_ordinary_polygon_checks(code: str, problem: str | None) -> str:
    """Insert trusted numerical checks for ordinary base polygons, not proof goals."""
    polygons = _ordinary_polygons(problem)
    if not polygons:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    scene_class = next(
        (node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "GeoScene"),
        None,
    )
    construct = next(
        (node for node in (scene_class.body if scene_class else [])
         if isinstance(node, ast.FunctionDef) and node.name == "construct"),
        None,
    )
    if construct is None:
        return code
    defined = {
        target.id
        for node in ast.walk(construct)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name) and re.fullmatch(r"[A-Z]", target.id)
    }
    fit_call = next(
        (node for node in ast.walk(construct)
         if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
         and node.func.id == "fit_scene_to_frame"),
        None,
    )
    if fit_call is None:
        return code

    facts = _drawing_facts_text(problem or "")
    equality_pairs = _explicit_segment_equality_pairs(facts)
    measured = [
        (match.group(1).upper(), float(match.group(2).replace(",", ".")))
        for match in re.finditer(
            r"\b([A-Z]{2})\s*(?:=|bằng)\s*(\d+(?:[.,]\d+)?)", facts, re.I,
        )
    ]
    for index, (first, value) in enumerate(measured):
        for second, other_value in measured[index + 1:]:
            if abs(value - other_value) < 1e-9:
                equality_pairs.append((first, second))
    right_vertices = {
        match.group(1).upper()
        for match in re.finditer(r"\bvuông\s+tại\s+([A-Z])\b", facts, re.I)
    }
    right_vertices.update(
        match.group(1).upper()
        for match in re.finditer(
            r"\bgóc\s+([A-Z])\s*(?:=|bằng)\s*90\s*(?:°|độ)?", facts, re.I,
        )
    )
    folded_facts = _fold_geometry_notation(facts)
    right_vertices.update(
        match.group(1)
        for match in re.finditer(
            r"(?:(?:GOC|M)\s*)?([A-Z])\s*(?:=|BANG)\s*90\s*(?:°|DO)",
            folded_facts,
        )
    )
    for match in re.finditer(
        r"\b([A-Z]{2})\s*(?:vuông\s+góc\s+với|⊥|\\perp)\s*([A-Z]{2})\b",
        facts, re.I,
    ):
        shared = set(match.group(1).upper()) & set(match.group(2).upper())
        if len(shared) == 1:
            right_vertices.update(shared)
    parallel_pairs = _explicit_parallel_relations(problem)
    angle_facts = _quadrilateral_angle_facts(facts)
    if angle_facts is not None:
        angle_names, angle_values = angle_facts
        for index in range(4):
            if abs(angle_values[index] + angle_values[(index + 1) % 4] - 180.0) > 0.05:
                continue
            # Two consecutive supplementary interior angles force the two outer sides
            # to be parallel (for A+B=180°, DA ∥ BC). This is not an accidental special case.
            first = angle_names[(index - 1) % 4] + angle_names[index]
            second = angle_names[(index + 1) % 4] + angle_names[(index + 2) % 4]
            relation = (first, second)
            if relation not in parallel_pairs and relation[::-1] not in parallel_pairs:
                parallel_pairs.append(relation)
    already_checked = {
        keyword.value.value
        for node in ast.walk(construct)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "ordinary_polygon_check"
        for keyword in node.keywords
        if keyword.arg == "names" and isinstance(keyword.value, ast.Constant)
        and isinstance(keyword.value.value, str)
    }

    checks = []
    for names in polygons:
        if not set(names) <= defined or names in already_checked:
            continue
        edges = {
            "".join(sorted((names[i], names[(i + 1) % len(names)])))
            for i in range(len(names))
        }
        allowed_equals = [
            pair for pair in equality_pairs
            if all("".join(sorted(edge)) in edges for edge in pair)
        ]
        allowed_parallels = [
            pair for pair in parallel_pairs
            if all("".join(sorted(edge)) in edges for edge in pair)
        ]
        allowed_rights = tuple(name for name in names if name in right_vertices)
        vertices = ", ".join(names)
        checks.append(
            f"ordinary_polygon_check(({vertices}), names={names!r}, "
            f"allowed_equal_pairs={tuple(allowed_equals)!r}, "
            f"allowed_right_vertices={allowed_rights!r}, "
            f"allowed_parallel_pairs={tuple(allowed_parallels)!r})"
        )
    if not checks:
        return code

    lines = code.rstrip().splitlines()
    insertion_index = fit_call.lineno - 1
    indent = re.match(r"\s*", lines[insertion_index]).group(0)
    lines[insertion_index:insertion_index] = [f"{indent}{check}" for check in checks]
    imports_helper = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "geo_draw.geometry_primitives"
        and any(alias.name in {"ordinary_polygon_check", "*"} for alias in node.names)
        for node in tree.body
    )
    if not imports_helper:
        import_nodes = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        import_index = max(node.end_lineno or node.lineno for node in import_nodes)
        lines.insert(
            import_index,
            "from geo_draw.geometry_primitives import ordinary_polygon_check",
        )
    return "\n".join(lines) + "\n"


def sanitize_code(code: str, animate: bool, problem: str | None = None) -> str:
    del animate
    code = code.strip() + "\n"
    code = _ensure_explicit_parallel_verifiers(code, problem)
    code = _ensure_classification_shape_edges(code, problem)
    code = _ensure_ordinary_polygon_checks(code, problem)
    code = _ensure_triangle_shape_checks(code, problem)
    code = _ensure_stated_right_angle_markers(code, problem)
    code = _ensure_isosceles_triangle_property_marks(code, problem)
    code = _ensure_upright_polygon_checks(code, problem)
    validate_code(code, problem=problem)
    return code


def _ensure_light_theme(code: str) -> str:
    """Inject the trusted light-theme setup into an AI module when it omitted it."""
    code = code.strip() + "\n"
    if not re.search(r"\bapply_light_theme\s*\(\s*self\s*\)", code):
        try:
            parsed = ast.parse(code)
        except SyntaxError as exc:
            raise ValueError(f"Mã AI sai cú pháp ở dòng {exc.lineno}: {exc.msg}") from exc
        import_nodes = [node for node in parsed.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        if not import_nodes:
            raise ValueError("Mã AI thiếu phần import cần thiết cho giao diện hình học.")
        lines = code.splitlines()
        insertion_line = max(node.end_lineno or node.lineno for node in import_nodes)
        lines.insert(insertion_line, "from geo_draw.geometry_primitives import apply_light_theme")
        code = "\n".join(lines) + "\n"
        code, replacements = re.subn(
            r"(^\s{4}def\s+construct\s*\(\s*self\s*\)\s*:\s*$)",
            r"\1\n        apply_light_theme(self)",
            code,
            count=1,
            flags=re.M,
        )
        if replacements != 1:
            raise ValueError("Không tìm thấy construct(self) để áp dụng nền trắng, nét đen.")
    return code


def _open_chat(settings: AiSettings, payload: dict, timeout: int):
    """POST a chat completion request; HTTP and network errors become Vietnamese ValueErrors."""
    if not settings.api_key:
        raise ValueError("Máy chủ chưa cấu hình khóa AI (DEEPSEEK_API_KEY).")
    request = urllib.request.Request(
        settings.base_url + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {settings.api_key}"},
        method="POST",
    )
    try:
        return urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(detail).get("error", {}).get("message", detail)
        except json.JSONDecodeError:
            pass
        raise ValueError(f"Máy chủ AI trả về lỗi HTTP {exc.code}: {str(detail)[:500]}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(f"Không kết nối được máy chủ AI: {exc.reason}") from exc
    except TimeoutError as exc:
        raise ValueError("Máy chủ AI phản hồi quá thời gian chờ.") from exc


def _request_chat(
    settings: AiSettings,
    messages: list[dict],
    timeout: int = 120,
    model: str | None = None,
    max_tokens: int = 6000,
) -> str:
    payload = {"model": model or settings.model, "messages": messages, "stream": False,
               "max_tokens": max_tokens, "thinking": {"type": "disabled"}}
    try:
        with _open_chat(settings, payload, timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except TimeoutError as exc:
        raise ValueError("Máy chủ AI phản hồi quá thời gian chờ.") from exc
    try:
        content = body["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise TypeError
        return content
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("Phản hồi của AI không có nội dung mã hợp lệ.") from exc


def stream_chat(
    settings: AiSettings,
    messages: list[dict],
    timeout: int = 120,
    model: str | None = None,
    max_tokens: int = 4000,
) -> Iterator[str]:
    """Yield a chat reply piece by piece (OpenAI-style ``stream: true`` server-sent events)."""
    payload = {"model": model or settings.model, "messages": messages, "stream": True,
               "max_tokens": max_tokens, "thinking": {"type": "disabled"}}
    try:
        with _open_chat(settings, payload, timeout) as response:
            for raw in response:
                line = raw.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue  # blank separators and ": keep-alive" comments
                data = line[len("data:"):].strip()
                if data == "[DONE]":
                    return
                try:
                    choice = json.loads(data)["choices"][0]
                except (ValueError, KeyError, IndexError, TypeError):
                    continue
                piece = (choice.get("delta") or {}).get("content")
                if piece:
                    yield piece
    except (TimeoutError, urllib.error.URLError) as exc:
        raise ValueError("Mất kết nối với máy chủ AI khi đang trả lời. Hãy thử lại.") from exc


def extract_problem_from_images(
    images: list[tuple[bytes, str]],
    settings: AiSettings,
) -> str:
    """Read up to four ordered images belonging to one Vietnamese math exercise."""
    supported = {"image/png", "image/jpeg", "image/webp", "image/gif"}
    if not images:
        raise ValueError("Tệp ảnh đang trống.")
    if len(images) > 4:
        raise ValueError("Mỗi lượt nhận tối đa 4 ảnh; hãy chia đề thành nhiều lượt nếu cần.")
    if sum(len(image_bytes) for image_bytes, _mime_type in images) > 40 * 1024 * 1024:
        raise ValueError("Tổng dung lượng ảnh lớn hơn 40 MB; hãy cắt gọn rồi thử lại.")
    normalized = []
    for image_bytes, mime_type in images:
        mime_type = (mime_type or "").casefold()
        if mime_type not in supported:
            raise ValueError("Ảnh phải có định dạng PNG, JPG, JPEG, WEBP hoặc GIF.")
        if not image_bytes:
            raise ValueError("Tệp ảnh đang trống.")
        if len(image_bytes) > 20 * 1024 * 1024:
            raise ValueError("Ảnh lớn hơn 20 MB; hãy cắt gọn vùng chứa đề bài rồi thử lại.")
        normalized.append((image_bytes, mime_type))

    content = [{
        "type": "text",
        "text": (
            "Đọc chính xác một đề bài Toán từ các ảnh theo đúng thứ tự đã gửi; các ảnh có thể là "
            "nhiều trang của cùng một đề hoặc một ảnh đề kèm một ảnh hình minh họa. Ghép nội dung "
            "liên tục nhưng không lặp lại phần giao nhau giữa hai ảnh. Đề thuộc bất kỳ phân môn "
            "THCS–THPT nào như số học, đại số, hình học, hàm số, giải tích, xác suất hoặc thống kê. "
            "Chỉ trả về nguyên văn đề bài, không giải, không nhận xét, không thêm Markdown. Giữ "
            "nguyên tên điểm, số đo, đơn vị, biểu thức, phân số, căn, số mũ, chỉ số, dấu tích phân, "
            "ma trận, bảng số liệu, ký hiệu bằng nhau, song song, vuông góc và thứ tự các ý a), b), "
            "c). Chuẩn hóa lỗi xuống dòng nhưng không tự bổ sung dữ kiện không nhìn thấy. Nếu đề "
            "nhắc đến một Hình đánh số và hình đó cũng hiện rõ trong một ảnh, sau nguyên văn đề bài "
            "thêm một dòng bắt đầu bằng 'Theo hình vẽ:' mô tả vị trí các điểm, đoạn và quan hệ nhìn "
            "thấy được. Không suy đoán quan hệ bị khuất hoặc hình không có trong ảnh."
        ),
    }]
    for image_bytes, mime_type in normalized:
        encoded = base64.b64encode(image_bytes).decode("ascii")
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:{mime_type};base64,{encoded}", "detail": "original"},
        })
    messages = [{
        "role": "user",
        "content": content,
    }]
    text = _request_chat(
        settings,
        messages,
        model=settings.vision_model,
        max_tokens=2500,
    ).strip()
    text = re.sub(r"^```(?:text)?\s*|\s*```$", "", text, flags=re.I | re.S).strip()
    if len(text) < 5:
        raise ValueError("Không đọc được đề bài rõ ràng từ ảnh; hãy dùng ảnh nét và cắt sát phần đề.")
    return text


def extract_problem_from_image(
    image_bytes: bytes,
    mime_type: str,
    settings: AiSettings,
) -> str:
    """Backward-compatible single-image wrapper."""
    return extract_problem_from_images([(image_bytes, mime_type)], settings)


DRAWING_INCOMPLETE = (f"{APP_NAME} chưa dựng được hình khớp với mọi dữ kiện của đề. Hãy thử yêu cầu "
                      "vẽ lại, hoặc ghi rõ hơn vị trí các điểm.")


def generate_manim_code(problem: str, settings: AiSettings, animate: bool,
                        repair_log: str | None = None,
                        previous_code: str | None = None) -> AiResult:
    deterministic = (
        _isosceles_two_altitudes_diameter_circle_scene(problem, animate)
        or _isosceles_triangle_scene(problem, animate)
        or _parallelogram_ray_ratio_scene(problem, animate)
        or _quadrilateral_with_angles_scene(problem, animate)
        or _transversal_numbered_angles_scene(problem, animate)
        or _primed_parallel_transversal_scene(problem, animate)
        or _basic_nonparallel_transversal_scene(problem, animate)
        or _congruent_triangles_scene(problem, animate)
        or _right_isosceles_altitude_midpoints_scene(problem, animate)
        or _triangle_point_with_two_parallels_scene(problem, animate)
        or _triangle_median_with_trisected_side_scene(problem, animate)
        or _midradius_perpendicular_chord_tangent_scene(problem, animate)
        or _radius_chord_external_point_scene(problem, animate)
        or _right_trapezoid_with_perpendicular_diagonal_scene(problem, animate)
    )
    if deterministic is not None:
        try:
            code = sanitize_code(deterministic, animate=animate, problem=problem)
        except ValueError as exc:
            return AiResult(code="", raw=deterministic, ok=False, error=str(exc))
        return AiResult(code=code, raw=deterministic, ok=True)

    missing_points = missing_reference_figure_points(problem)
    if missing_points:
        return AiResult(
            code="", raw="", ok=False,
            error=(
                "Đề nhắc đến hình minh họa nhưng chưa nêu vị trí các điểm "
                + ", ".join(missing_points)
                + ". Hãy cung cấp hình vẽ đầy đủ hoặc mô tả vị trí các điểm trước khi vẽ."
            ),
        )
    mode = ("Use self.play animations and finish with self.wait(0.5)." if animate else
            "Do not use self.play. Add all mobjects with self.add(...) and finish with self.wait(0.1).")
    drawing_facts = _drawing_facts_text(problem)
    user = (
        f"Animation mode: {mode}\n\nGeometry problem:\n{problem.strip()}\n\n"
        "Authoritative drawing facts (the only objects and relationship marks permitted in "
        f"the diagram):\n{drawing_facts}\n\n"
        "Everything after a proof command is context for which named segments may be useful, "
        "but its claimed circle, incidence, equality, parallelism, perpendicularity, special "
        "shape, or angle relation must not be shown as already true."
    )
    if previous_code:
        # Chat follow-ups: the problem now ends with "Yêu cầu bổ sung"; update the last drawing.
        user += ("\n\nThe current drawing was made for an earlier version of this problem. "
                 "Return a complete updated module that satisfies the whole problem above, "
                 "including every numbered 'Yêu cầu bổ sung'. Keep the existing coordinates, "
                 "labels and objects unless a request changes them. Current module:\n"
                 + previous_code[-9000:])
    if repair_log:
        user += ("\n\nA previous render failed. Return a complete corrected module for the same problem. "
                 "If GEOMETRY_LAYOUT_CROWDED or GEOMETRY_ACCIDENTAL_SPECIAL appears, "
                 "change the main figure coordinates and "
                 "recompute every dependent point; never weaken or remove the layout check. "
                 "Fix this error and improve the previous module:\n" + repair_log[-12000:])
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
    try:
        raw = _request_chat(settings, messages)
    except ValueError as exc:
        return AiResult(code="", raw="", ok=False, error=str(exc))

    first_raw = raw
    for repair_attempt in range(4):
        try:
            themed_code = _ensure_light_theme(extract_python(raw))
            code = sanitize_code(themed_code, animate=animate, problem=problem)
            return AiResult(code=code, raw=raw, ok=True)
        except ValueError as validation_error:
            if repair_attempt == 3:
                # The validator's messages are written for the model, not for students.
                return AiResult(code="", raw=first_raw, ok=False, error=DRAWING_INCOMPLETE,
                                detail=str(validation_error))
            messages.extend([
                {"role": "assistant", "content": raw[-12000:]},
                {
                    "role": "user",
                    "content": (
                        "Your module failed the app's geometry, completeness, or safety validation: "
                        f"{validation_error}. Return a full corrected module. Re-audit every clause "
                        "of the original problem and keep all earlier objects while fixing this error. "
                        "Use the exact verified-helper signatures in the system instructions. Pass each "
                        "named point as its own uppercase variable (A, B, C, ...), never only inside "
                        "a container or lowercase alias. Add an explicit Dot and safe_point_label for it. "
                        "Pass each "
                        "segment as a two-point tuple; for example "
                        "parallel_segment_marks((A, B), (C, D)) in one call. Every visible helper "
                        "result must be included in self.add(...), and fit_scene_to_frame(self) must "
                        "run after all visible objects have been added."
                    ),
                },
            ])
            try:
                raw = _request_chat(settings, messages)
            except ValueError as exc:
                return AiResult(code="", raw=first_raw, ok=False, error=str(exc))
    return AiResult(code="", raw=first_raw, ok=False, error=DRAWING_INCOMPLETE)
