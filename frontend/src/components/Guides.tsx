import type { Guides as GuideLevels } from "../types";

/** Horizontal guide lines through the reference's head, shoulders, hips, knees and feet.
 * They stay put across the whole timeline, so any vertical drift stands out. */
export default function Guides({ guides, width }: { guides: GuideLevels; width: number }) {
  return (
    <g aria-hidden="true" pointerEvents="none">
      {Object.entries(guides).map(([name, y]) => (
        <line
          key={name}
          x1={0}
          x2={width}
          y1={y}
          y2={y}
          stroke="var(--guide)"
          strokeWidth={1}
          vectorEffect="non-scaling-stroke"
        />
      ))}
    </g>
  );
}
