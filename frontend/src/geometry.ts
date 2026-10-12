// 2D affine helpers, mirroring backend/app/alignment/transforms.py.
// SVG order: [a, b, c, d, e, f] maps (x, y) to (a x + c y + e, b x + d y + f).
import type { Adjust } from "./types";

export type Matrix = [number, number, number, number, number, number];

export const IDENTITY: Matrix = [1, 0, 0, 1, 0, 0];
export const NO_ADJUST: Adjust = { dx: 0, dy: 0, scale: 1, rot: 0 };

/** outer after inner. */
export function compose(outer: Matrix, inner: Matrix): Matrix {
  const [a1, b1, c1, d1, e1, f1] = outer;
  const [a2, b2, c2, d2, e2, f2] = inner;
  return [
    a1 * a2 + c1 * b2,
    b1 * a2 + d1 * b2,
    a1 * c2 + c1 * d2,
    b1 * c2 + d1 * d2,
    a1 * e2 + c1 * f2 + e1,
    b1 * e2 + d1 * f2 + f1,
  ];
}

export function invert([a, b, c, d, e, f]: Matrix): Matrix {
  const det = a * d - b * c;
  return [d / det, -b / det, -c / det, a / det, (c * f - d * e) / det, (b * e - a * f) / det];
}

export function apply([a, b, c, d, e, f]: Matrix, [x, y]: [number, number]): [number, number] {
  return [a * x + c * y + e, b * x + d * y + f];
}

/** Manual adjustment: scale and rotate about the stage center, then shift. Same as the
 * backend (transforms.manual): positive angles turn clockwise on screen. */
export function manual(adjust: Adjust, refAspect: number): Matrix {
  const cx = refAspect / 2;
  const cy = 0.5;
  const rad = (adjust.rot * Math.PI) / 180;
  const a = Math.cos(rad) * adjust.scale;
  const b = Math.sin(rad) * adjust.scale;
  // [[a, -b], [b, a]] in row form, i.e. SVG (a, b, -b, a).
  const tx = cx + adjust.dx - (a * cx - b * cy);
  const ty = cy + adjust.dy - (b * cx + a * cy);
  return [a, b, -b, a, tx, ty];
}

export function isIdentity(adjust: Adjust): boolean {
  return adjust.dx === 0 && adjust.dy === 0 && adjust.scale === 1 && adjust.rot === 0;
}

export const svgTransform = (m: Matrix) => `matrix(${m.join(" ")})`;
