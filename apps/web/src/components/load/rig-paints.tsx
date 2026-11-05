// The gradients the side-on truck pictures paint with (skid tank, agent truck), as on the page backdrop.

type Stop = [string, string, string?]; // offset, colour, opacity

const DOWN = { x1: "0", y1: "0", x2: "0", y2: "1" };
const ACROSS = { x1: "0", y1: "0", x2: "1", y2: "0" };
const SLANT = { x1: "0", y1: "0", x2: "1", y2: "1" };
const EDGE = "#8fa1b6";

// name, direction, stops
const PAINTS: [string, typeof DOWN, Stop[]][] = [
  [
    "tank",
    DOWN,
    [
      ["0", "#ffffff"],
      ["0.4", "#f6f8fb"],
      ["0.8", "#d9e1ea"],
      ["1", "#bcc8d6"],
    ],
  ],
  [
    "ends",
    ACROSS,
    [
      ["0", EDGE, "0.45"],
      ["0.07", EDGE, "0"],
      ["0.93", EDGE, "0"],
      ["1", EDGE, "0.4"],
    ],
  ],
  [
    "red",
    DOWN,
    [
      ["0", "#ef5045"],
      ["0.55", "#d42a24"],
      ["1", "#a81c1a"],
    ],
  ],
  [
    "chrome",
    DOWN,
    [
      ["0", "#f4f6f9"],
      ["0.5", "#c9d1db"],
      ["1", "#8f9aa8"],
    ],
  ],
  [
    "glass",
    SLANT,
    [
      ["0", "#a9bdd1"],
      ["0.55", "#5f7d9c"],
      ["1", "#3d566f"],
    ],
  ],
  [
    "liquid",
    DOWN,
    [
      ["0", "#9ad8ff"],
      ["1", "#1f7fd6"],
    ],
  ],
  [
    "cylinder",
    ACROSS,
    [
      ["0", "#2aa457"],
      ["0.4", "#7ad79a"],
      ["1", "#176b34"],
    ],
  ],
];
const SHADOW: Stop[] = [
  ["0", "#0a1220", "0.32"],
  ["1", "#0a1220", "0"],
];

function Stops({ colours }: { colours: Stop[] }) {
  return colours.map(([offset, colour, opacity = "1"]) => (
    <stop key={offset} offset={offset} stopColor={colour} stopOpacity={opacity} />
  ));
}

/** The pictures' paints, named `${id}-tank`, `${id}-red` and so on; `id` keeps two pictures on a page apart. */
export function RigPaints({ id }: { id: string }) {
  return (
    <defs>
      {PAINTS.map(([name, way, stops]) => (
        <linearGradient key={name} id={`${id}-${name}`} {...way}>
          <Stops colours={stops} />
        </linearGradient>
      ))}
      <radialGradient id={`${id}-shadow`} cx="0.5" cy="0.5" r="0.5">
        <Stops colours={SHADOW} />
      </radialGradient>
    </defs>
  );
}
