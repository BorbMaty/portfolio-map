/**
 * Round map crops for the mobile journey path: one shared image (/map/preview.webp), zoomed and positioned with CSS
 * so each crop shows the area around a landmark.
 */

/** How far the crops zoom into the map: each square crop shows 1/CROP_ZOOM of the map width. */
export const CROP_ZOOM = 3;

/**
 * CSS background-position that centres a landmark in a square crop whose background is CROP_ZOOM times the crop's
 * width. A position of p shifts the background by p * (crop size - background size); solving "landmark at the crop
 * centre" for p gives p = (Z*x - 0.5) / (Z - 1) across, and the same with Z*aspect down (the background is
 * Z*aspect crops tall). Clamped to 0-100 % so a crop never shows past the map edge (the landmark then sits
 * off-centre).
 * @param x landmark x, 0-1 of the map width
 * @param y landmark y, 0-1 of the map height
 * @param aspect map height / width
 * @returns e.g. "48.5% 61.0%"
 */
export function cropPosition(x: number, y: number, aspect: number): string {
  const clamp = (p: number) => Math.min(100, Math.max(0, p * 100)).toFixed(1);
  const px = (CROP_ZOOM * x - 0.5) / (CROP_ZOOM - 1);
  const py = (CROP_ZOOM * aspect * y - 0.5) / (CROP_ZOOM * aspect - 1);
  return `${clamp(px)}% ${clamp(py)}%`;
}
