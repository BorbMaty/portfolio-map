/**
 * Map island. The server renders the terrain preview with landmark links placed by normalised coordinates, so the
 * map works without JS. Hydrated with `client:visible`: once the map scrolls into view, OpenSeadragon (loaded as a
 * separate chunk) shows the deep-zoom tiles over the preview, and the landmarks follow every pan and zoom.
 * Clicking a landmark flies the view onto it, then follows the link; the browser cross-fades into the project page
 * (CSS view transitions in global.css).
 * Hidden below 768 px by CSS (so it never becomes visible and never loads); small screens get the journey path.
 */
import { useEffect, useRef } from 'preact/hooks';
import type OpenSeadragon from 'openseadragon';
import './map.css';
import { VISITED_KEY } from './regions';

export interface Landmark {
  id: string;
  name: string;
  /** Short description used in the accessible name, e.g. the project title. */
  label: string;
  href: string;
  /** Normalised 0–1 position on the map image. */
  x: number;
  y: number;
  /** Zoom level the map flies to for this landmark (1 = whole map). */
  zoom: number;
}

/** A fog-of-war patch over a region (landmarks.ts getFog). */
export interface FogPatch {
  /** Region id (regions.ts). */
  id: string;
  /** Normalised 0–1 position of the region's centre on the map image. */
  x: number;
  y: number;
  /** dense: nothing to see yet (drafts); mist: a published landmark not visited in this session. */
  density: 'dense' | 'mist';
}

/**
 * Fog patch radius as a fraction of the map width. A dense patch hides a whole site: the Harvest Fields patchwork
 * reaches 3.2 km (0.05, 67 % of 0.075), where core and clouds together cover at least ~78 % (map.css), and solid
 * further in.
 */
const FOG_RADIUS = { dense: 0.075, mist: 0.04 };
/** A dense patch's clouds spread this much wider than its solid core, so the bank frays out instead of ending in a disc. */
const DENSE_CLOUD_SPREAD = 1.6;


interface Props {
  landmarks: Landmark[];
  fog: FogPatch[];
  /** Full render size in px (from terrain.dzi); sets the frame's aspect ratio so landmarks land on the right pixels. */
  width: number;
  height: number;
}

/** Zoom factor of one button press. */
const ZOOM_STEP = 1.6;

/** Longest a flight may take before the link is followed anyway (animation 1.2 s plus margin), in ms. */
const FLIGHT_TIMEOUT_MS = 1600;

/** True when the visitor asked the OS for less motion: no flights, no animated zoom. */
const prefersReducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

export default function MapIsland({ landmarks, fog, width, height }: Props) {
  const frame = useRef<HTMLDivElement>(null);
  const fogEl = useRef<HTMLDivElement>(null);
  const viewerEl = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const viewer = useRef<OpenSeadragon.Viewer | null>(null);
  // The latest clicked landmark's link and its fallback timer: a second click retargets the flight.
  const flight = useRef<{ href: string; timer: number } | null>(null);

  useEffect(() => {
    let cancelled = false;
    // Visited regions lose their mist (fading out, unless reduced motion). sessionStorage can throw (privacy mode).
    // Anything but a list (a future format, an extension) counts as no visits: it must never stop the map.
    let visited: unknown[] = [];
    try {
      const stored: unknown = JSON.parse(sessionStorage.getItem(VISITED_KEY) ?? '[]');
      if (Array.isArray(stored)) visited = stored;
    } catch {}
    // Only mist clears: a dense patch (a draft) stays until the project is published.
    fogEl.current?.querySelectorAll<HTMLElement>('.mist[data-region]').forEach((patch) => {
      if (visited.includes(patch.dataset.region ?? '')) patch.classList.add('cleared');
    });
    let themeWatch: MutationObserver | undefined;
    // Dynamic import: OpenSeadragon (~87 KB gzipped) is its own chunk, fetched only once the map is visible.
    import('openseadragon').then(({ default: OSD }) => {
      if (cancelled || !viewerEl.current) return;
      const reduceMotion = prefersReducedMotion();
      // Day and night renders as two stacked layers, the theme's one opaque. OpenSeadragon loads no tiles for a layer
      // at opacity 0 (since 2.1), so a visitor only downloads the theme they see.
      const night = () => document.documentElement.dataset.theme === 'night';
      const v = OSD({
        element: viewerEl.current,
        tileSources: '/map/terrain.dzi', // the day layer; the night layer is added on open (below)
        showNavigationControl: false, // own buttons below; the default ones load extra images
        // The wheel scrolls the page, not the map: a landing page must not trap scrolling (decided 2026-11-28).
        // Zoom is by buttons, double-click or pinch; a single click does nothing, so clicking around is safe.
        gestureSettingsMouse: { scrollToZoom: false, clickToZoom: false, dblClickToZoom: true },
        animationTime: reduceMotion ? 0 : 1.2,
        visibilityRatio: 1, // the map can't be dragged out of its frame
        constrainDuringPan: true,
        minZoomLevel: 1, // the frame has the image's aspect ratio, so zoom 1 is the whole map
      });
      viewer.current = v;

      // The canvas is a tab stop (OpenSeadragon's keyboard panning): give it a name. Its built-in flip (f) and
      // rotate (r) keys would turn the terrain under the landmark labels, so they are switched off.
      v.canvas.setAttribute('aria-label', 'Map: drag or use the arrow keys to pan');
      v.addHandler('canvas-key', (e) => {
        // `key` is the typed letter (OpenSeadragon acts on that), so this holds on any keyboard layout; R also covers
        // Shift+R.
        const key = (e.originalEvent as KeyboardEvent).key.toLowerCase();
        if (key === 'f' || key === 'r') e.preventDefaultAction = true;
      });

      // Landmarks stay in their own list (accessible, owned by Preact); on every frame drawn, each marker moves
      // to the screen pixel of its map point.
      const items = Array.from(list.current?.querySelectorAll<HTMLLIElement>('li') ?? []);
      // Landmarks outside the visible frame become inert: no invisible tab stops. The focused one never does (a pinch
      // or mouse zoom while it has focus would otherwise take the focus away); once focus leaves it, it is
      // re-checked at once (focusout below) instead of waiting for the next view change.
      const place = () => {
        const w = v.container.clientWidth;
        const h = v.container.clientHeight;
        items.forEach((li, i) => {
          const point = v.viewport.imageToViewportCoordinates(landmarks[i].x * width, landmarks[i].y * height);
          const px = v.viewport.pixelFromPoint(point, true);
          li.style.left = `${px.x}px`;
          li.style.top = `${px.y}px`;
          li.inert = !li.contains(document.activeElement) && (px.x < 0 || px.y < 0 || px.x > w || px.y > h);
        });
      };
      v.addHandler('update-viewport', place);
      // After focusout, document.activeElement is only updated a moment later: check on the next frame.
      list.current?.addEventListener('focusout', () => requestAnimationFrame(place));
      // Show the theme's layer (layer 0 = day, 1 = night) and hide the other, which then loads no tiles. Called on
      // open, when the night layer arrives and on every theme toggle, so a toggle at any moment ends on the right map.
      // The preview of the theme stays underneath until the visible layer's first full view is drawn: no blank
      // flash, on the first load or after a toggle to a layer with no tiles yet. whenFullyLoaded also covers a layer
      // that is already loaded (its load event would not fire again); a stale callback for a hidden layer never
      // fires, since a hidden layer loads nothing.
      const sync = () => {
        const isNight = night();
        const day = v.world.getItemAt(0);
        const nightLayer = v.world.getItemAt(1); // undefined until addTiledImage succeeds
        day?.setOpacity(isNight ? 0 : 1);
        nightLayer?.setOpacity(isNight ? 1 : 0);
        frame.current?.classList.remove('is-loaded');
        (isNight ? nightLayer : day)?.whenFullyLoaded(() => frame.current?.classList.add('is-loaded'));
      };
      v.addHandler('open', () => {
        frame.current?.classList.add('is-live');
        // The fog moves into OpenSeadragon as an overlay over the whole image (viewport units: the image is 1 wide),
        // so it pans and zooms with the terrain. Only on open: before it, the viewport has placeholder 1x1 bounds and
        // would draw the fog shrunk over the preview.
        if (fogEl.current) v.addOverlay({ element: fogEl.current, location: new OSD.Rect(0, 0, 1, height / width) });
        sync(); // before the first draw, so a night visitor never fetches day tiles
        v.addTiledImage({ tileSource: '/map-night/terrain.dzi', opacity: 0, success: sync });
      });
      // Follow the theme toggle (Base.astro sets data-theme on <html>).
      themeWatch = new MutationObserver(sync);
      themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    });
    return () => {
      cancelled = true;
      themeWatch?.disconnect();
      viewer.current?.destroy();
      viewer.current = null;
    };
  }, []);

  /**
   * Animate onto a landmark: centred, at its zoom (OpenSeadragon keeps the view inside the map near the edges).
   * @param v the viewer
   * @param l the landmark
   */
  const show = (v: OpenSeadragon.Viewer, l: Landmark) => {
    v.viewport.zoomTo(l.zoom);
    v.viewport.panTo(v.viewport.imageToViewportCoordinates(l.x * width, l.y * height));
    v.viewport.applyConstraints();
  };

  /**
   * Landmark click: fly there, then follow the link. Plain link behaviour stays for modified clicks (new tab etc.),
   * reduced motion, and a link to the page already open (the Harbor's /#contact on the landing page), where a
   * flight would only leave the map zoomed.
   * @param e the click
   * @param l the clicked landmark
   */
  const fly = (e: MouseEvent, l: Landmark) => {
    const v = viewer.current;
    if (!v || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || prefersReducedMotion()) return;
    if (new URL(l.href, location.href).pathname === location.pathname) return;
    e.preventDefault();
    // Only the latest click counts: retarget a running flight instead of racing it.
    if (flight.current) clearTimeout(flight.current.timer);
    const go = () => {
      const target = flight.current;
      if (!target) return;
      flight.current = null;
      clearTimeout(target.timer);
      location.assign(target.href);
    };
    // animation-finish never fires if the view is already there, hence the timeout as well.
    flight.current = { href: l.href, timer: window.setTimeout(go, FLIGHT_TIMEOUT_MS) };
    v.addOnceHandler('animation-finish', go);
    show(v, l);
  };

  const zoom = (factor: number) => {
    viewer.current?.viewport.zoomBy(factor);
    viewer.current?.viewport.applyConstraints();
  };

  return (
    <div class="map-frame" ref={frame} style={{ aspectRatio: `${width} / ${height}` }}>
      {/* One preview per theme; CSS shows one. With JS the hidden one (display: none, lazy) is not fetched; without
      JS lazy loading is off, so both load (~20 KB more) and the day theme's shows. */}
      <img class="day" src="/map/preview.webp" alt="" width={width} height={height} loading="lazy" decoding="async" />
      <img class="night" src="/map-night/preview.webp" alt="" width={width} height={height} loading="lazy" decoding="async" />
      <div class="map-viewer" ref={viewerEl} />
      {/* Fog of war: rendered on the server (so the preview and the no-JS map have it too), then handed to the viewer
      as an overlay. Decorative: hidden from assistive tech, and clicks pass through to the map and the labels.
      OpenSeadragon moves this element out of the frame: fine while MapIsland never re-renders (no state); with state,
      Preact would move it back, so it would then need its own ref-managed container. */}
      <div class="map-fog" ref={fogEl} aria-hidden="true">
        <div class="edge" />
        {fog.map((f) => {
          // A circle on the ground of radius r (map widths): its height is a larger share of the wider-than-tall image.
          const box = (r: number) => ({
            left: `${(f.x - r) * 100}%`,
            top: `${(f.y - (r * width) / height) * 100}%`,
            width: `${2 * r * 100}%`,
            height: `${((2 * r * width) / height) * 100}%`,
          });
          const r = FOG_RADIUS[f.density];
          if (f.density === 'mist') return <div key={f.id} class="mist" data-region={f.id} style={box(r)} />;
          // Dense: a solid core (the cloud texture alone has thin rifts that show the site below) under a wider cloud.
          return [
            <div key={`${f.id}-core`} class="core" style={box(r)} />,
            <div key={f.id} class="dense" data-region={f.id} style={box(r * DENSE_CLOUD_SPREAD)} />,
          ];
        })}
      </div>
      <ul class="map-landmarks" ref={list}>
        {landmarks.map((l) => (
          <li key={l.id} style={{ left: `${l.x * 100}%`, top: `${l.y * 100}%` }}>
            <a href={l.href} aria-label={`${l.name}: ${l.label}`} onClick={(e) => fly(e, l)}>
              {l.name}
            </a>
          </li>
        ))}
      </ul>
      <div class="map-zoom">
        <button type="button" aria-label="Zoom in" onClick={() => zoom(ZOOM_STEP)}>
          +
        </button>
        <button type="button" aria-label="Zoom out" onClick={() => zoom(1 / ZOOM_STEP)}>
          −
        </button>
      </div>
    </div>
  );
}
