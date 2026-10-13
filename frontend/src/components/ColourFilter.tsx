import type { TimelineItem } from "../types";

/** Filter id for a photo, or undefined when it needs no correction. */
export const colourFilterId = (item: TimelineItem, enabled: boolean) =>
  enabled && item.colour_gain ? `even-${item.photo_id}` : undefined;

/**
 * <defs> with one colour matrix per photo: per-channel gains that bring its background
 * (wall, floor) to the reference's, evening out white balance and exposure between sessions.
 * Display only: the stored photos are untouched.
 */
export function ColourFilters({ items, enabled }: { items: TimelineItem[]; enabled: boolean }) {
  if (!enabled) return null;
  return (
    <defs>
      {items
        .filter((item) => item.colour_gain)
        .map((item) => {
          const [r, g, b] = item.colour_gain as number[];
          return (
            <filter key={item.photo_id} id={`even-${item.photo_id}`} colorInterpolationFilters="sRGB">
              <feColorMatrix type="matrix" values={`${r} 0 0 0 0  0 ${g} 0 0 0  0 0 ${b} 0 0  0 0 0 1 0`} />
            </filter>
          );
        })}
    </defs>
  );
}
