import type { ReactNode } from "react";
import cubesPhoto from "./cubes.webp";
import factorialsPhoto from "./factorials.webp";
import grasshoppersPhoto from "./grasshoppers.webp";
import parkingPhoto from "./parking.webp";
import shapePhoto from "./shape.webp";

/** One whiteboard challenge from the hackathon side quest: what the board says and how we solved it. */
export type Puzzle = {
  id: string;
  /** Number written in the board's corner. */
  board: number;
  /** Tag circled on the board (P₁, P_G, …). */
  tag: string;
  title: string;
  photo: string;
  statement: ReactNode;
  answer: ReactNode;
  solution: ReactNode;
};

const H = Math.sqrt(3) / 2;

/** The board-2 shape (3×1 strip with a unit triangle on top and one cut out below) and its 7 congruent strips. */
function ShapeCut() {
  const s = 100;
  const top = 1 + H;
  const pt = (x: number, y: number) => `${(x + 0.1) * s},${(top - y + 0.1) * s}`;
  const zig = (dy: number) => [pt(0, dy), pt(1, dy), pt(1.5, H + dy), pt(2, dy), pt(3, dy)];
  const outline = [...zig(0), pt(3, 1), pt(2, 1), pt(1.5, top), pt(1, 1), pt(0, 1)].join(" ");
  const piece = [...zig(0), ...zig(1 / 7).reverse()].join(" ");
  return (
    <svg viewBox={`0 0 ${3.2 * s} ${(top + 0.2) * s}`} className="w-full max-w-md" role="img" aria-label="The shape cut into seven zigzag strips">
      <polygon points={piece} className="fill-accent-line/25" />
      {[1, 2, 3, 4, 5, 6].map((k) => (
        <polyline key={k} points={zig(k / 7).join(" ")} fill="none" className="stroke-accent-line" strokeWidth={1.5} />
      ))}
      <polygon points={outline} fill="none" className="stroke-foreground" strokeWidth={2} strokeLinejoin="round" />
    </svg>
  );
}

/** Top-down view of the two cube layers: bottom triangle filled, top triangle (same, turned 120°) outlined. */
function CubesTopDown() {
  const squares = (t: number): [number, number][] => [[0, 0], [1, 0], [t, 1]];
  const corners = ([x, y]: [number, number]): [number, number][] => [[x, y], [x + 1, y], [x + 1, y + 1], [x, y + 1]];
  const [cx, cy, th] = [1, 5 / 6, (2 * Math.PI) / 3];
  const turn = ([x, y]: [number, number]): [number, number] => [
    Math.cos(th) * (x - cx) - Math.sin(th) * (y - cy) + cx,
    Math.sin(th) * (x - cx) + Math.cos(th) * (y - cy) + cy,
  ];
  const s = 90;
  const pts = (ps: [number, number][]) => ps.map(([x, y]) => `${(x + 0.6) * s},${(2.4 - y) * s}`).join(" ");
  const bottom = squares(0.5).map(corners);
  const tops = bottom.map((sq) => sq.map(turn));
  const hues = ["fill-accent-line/25", "fill-good/25", "fill-warn/25"];
  const strokes = ["stroke-accent-line", "stroke-good", "stroke-warn"];
  return (
    <svg viewBox={`0 0 ${3.2 * s} ${3 * s}`} className="w-full max-w-sm" role="img" aria-label="Two layers of three cubes, top layer turned 120 degrees">
      {bottom.map((sq, i) => <polygon key={i} points={pts(sq)} className={`${hues[i]} stroke-foreground/40`} strokeWidth={1} />)}
      {tops.map((sq, i) => <polygon key={i} points={pts(sq)} fill="none" className={strokes[i]} strokeWidth={2} strokeDasharray="6 4" />)}
    </svg>
  );
}

const M = ({ children }: { children: ReactNode }) => <span className="font-mono text-[0.95em]">{children}</span>;

export const PUZZLES: Puzzle[] = [
  {
    id: "parking",
    board: 1,
    tag: "P₁",
    title: "Parking on a one-way street",
    photo: parkingPhoto,
    statement: (
      <>
        <p>N employees are each randomly assigned a parking space from 1…N (two can get the same one). They park on a one-way street:</p>
        <ol className="list-decimal space-y-1 pl-5">
          <li>Drive to your space and park if it is free.</li>
          <li>If it is taken, park in the first empty space further along.</li>
          <li>If there is none before the end of the street, go home.</li>
        </ol>
        <p>What are the odds that all employees park?</p>
        <p className="text-muted-foreground">Bonus on the same board: <M>8 _ 3 _ 8 _ 3 = 24</M> using + − × ÷ and brackets.</p>
      </>
    ),
    answer: (
      <>
        <p>
          <M>P(N) = (N+1)^(N−1) / N^N</M> → 1, 3/4, 16/27, 125/256, … ≈ e/(N+1) for large N.
        </p>
        <p>Bonus: <M>8 ÷ (3 − 8 ÷ 3) = 8 ÷ ⅓ = 24</M></p>
      </>
    ),
    solution: (
      <>
        <p>Pollak's circle trick. Add a space N+1 and join the street into a circle, and let assignments come from 1…N+1. On a circle everyone always parks and exactly one space stays empty.</p>
        <p>Rotating every assignment by one rotates the empty space, so each of the N+1 spaces is equally likely to be the empty one. Everybody parks on the real street exactly when the empty space is N+1 (nobody had to pass through it).</p>
        <p>
          Good assignments: <M>(N+1)^N / (N+1) = (N+1)^(N−1)</M> out of <M>N^N</M>. Brute force agrees for N ≤ 5.
        </p>
      </>
    ),
  },
  {
    id: "shape",
    board: 2,
    tag: "P₂",
    title: "Cut the shape into 7 equal parts",
    photo: shapePhoto,
    statement: (
      <>
        <p>Can you cut this shape into 7 equal parts (equal shapes)?</p>
        <p>All sides are unit length and the angles are as shown: a 3×1 strip with a unit equilateral triangle on top of the middle and the same triangle cut out of the bottom.</p>
      </>
    ),
    answer: <p>Yes. Cut it into 7 zigzag strips of height 1/7, each a copy of the bottom edge shifted up.</p>,
    solution: (
      <>
        <p>The top edge is the bottom edge moved up by exactly 1 (the bump on top matches the notch below), so every vertical slice of the shape has height 1.</p>
        <p>Draw the bottom edge again at heights 1/7, 2/7, …, 6/7. The 7 strips between them are translates of each other, so they are congruent, each with area 3/7.</p>
        <ShapeCut />
      </>
    ),
  },
  {
    id: "grasshoppers",
    board: 3,
    tag: "P_G",
    title: "Grasshoppers on a square",
    photo: grasshoppersPhoto,
    statement: (
      <>
        <p>4 grasshoppers sit on the corners of a square. A grasshopper can jump over another one, landing the same distance on the other side.</p>
        <p>Q1: Can they jump to a bigger square?</p>
        <p>Q2: Can 3 of them lie on a line?</p>
      </>
    ),
    answer: <p>Q1: No. Q2: No.</p>,
    solution: (
      <>
        <p>Put the square at <M>(0,0), (1,0), (0,1), (1,1)</M>. Jumping x over y lands at <M>2y − x</M>, so everyone stays on integer points.</p>
        <p>
          <span className="font-medium">Q1.</span> A jump is undone by the same jump back, so if a square of side s &gt; 1 were reachable, the unit square would be reachable from it. Run the same argument in the big square's own grid: from it, everyone stays on its lattice, whose points are at least s apart. A unit square can't fit there. Contradiction.
        </p>
        <p>
          <span className="font-medium">Q2.</span> <M>2y − x ≡ x (mod 2)</M>, so each grasshopper keeps its parity class. They start in the 4 different classes (even,even), (odd,even), (even,odd), (odd,odd) and stay that way. The integer points on a line are <M>A + k·d</M> with d primitive, which covers only 2 parity classes. Three on a line would need 3 classes.
        </p>
      </>
    ),
  },
  {
    id: "factorials",
    board: 4,
    tag: "P_F",
    title: "Cross out a factorial",
    photo: factorialsPhoto,
    statement: (
      <p>
        In the product <M>1!·2!·3!·…·2015!·2016!</M> of factorials from 1 to 2016, cross out one to get a perfect square.
      </p>
    ),
    answer: <p>Cross out <M>1008!</M> (the only one that works).</p>,
    solution: (
      <>
        <p>Pair the factors: <M>(2k−1)!·(2k)! = ((2k−1)!)²·2k</M>. So</p>
        <p className="pl-4">
          <M>1!·2!·…·2016! = [1!·3!·…·2015!]² · 2^1008 · 1008!</M>
        </p>
        <p>
          <M>2^1008</M> is a square, so removing <M>1008!</M> leaves a square. A prime-exponent check over all m ≤ 2016 confirms m = 1008 is the only choice.
        </p>
      </>
    ),
  },
  {
    id: "cubes",
    board: 5,
    tag: "P₂",
    title: "Six cubes, all touching",
    photo: cubesPhoto,
    statement: (
      <>
        <p>Can you arrange six identical cubes so that every two of them touch?</p>
        <p>They have to share parts of their faces; touching corners or edges doesn't count. (In Euclidean space.)</p>
      </>
    ),
    answer: <p>Yes. Two layers of three, the top layer turned by 120°.</p>,
    solution: (
      <>
        <p>
          <span className="font-medium">Bottom layer:</span> two cubes side by side, the third centred against both (a little pyramid of three). Every pair shares part of a side face.
        </p>
        <p>
          <span className="font-medium">Top layer:</span> the same arrangement stacked on top, turned 120° about the centre of the layer <M>(1, 5/6)</M>. Each top cube sits mostly on one bottom cube and overlaps the other two by thin slivers (smallest ≈ 1.3% of a face), so all 9 top–bottom pairs share face area.
        </p>
        <CubesTopDown />
        <p className="text-muted-foreground">
          Turning is essential: with all cubes axis-parallel, each axis's touching pairs form a complete bipartite graph, and K₆ can't be split into 3 of those (Graham–Pollak needs 5).
        </p>
      </>
    ),
  },
];
