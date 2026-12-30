import L from 'leaflet';
import { t } from '../i18n';
import { watchProjectTiles, type TileStatus } from './ProjectTiles';

// Leaflet 1.9's 250ms zoom completion and wheel debounce can outlive a route.
// Guard this map instance instead of disabling animation for every interaction.
class ProjectMap extends L.Map {
  _onZoomTransitionEnd() {
    if (!(this as unknown as { _mapPane?: HTMLElement })._mapPane) return;
    (L.Map.prototype as unknown as { _onZoomTransitionEnd(): void })._onZoomTransitionEnd.call(this);
  }
  remove(): this {
    clearTimeout((this.scrollWheelZoom as L.Handler & { _timer?: ReturnType<typeof setTimeout> })._timer);
    return super.remove();
  }
}

export function createProjectMap(container: HTMLElement, notify: (status: TileStatus) => void) {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const map = new ProjectMap(container, {
    zoomControl: false, zoomAnimation: !reduced, fadeAnimation: !reduced,
    markerZoomAnimation: !reduced, inertia: !reduced,
    zoomSnap: .5, zoomDelta: .5, wheelPxPerZoomLevel: 120,
    wheelDebounceTime: 40, minZoom: 3, maxZoom: 19,
  }).setView([25.2, 55.3], 10);
  L.control.zoom({ zoomInTitle: t('تكبير الخريطة'), zoomOutTitle: t('تصغير الخريطة') }).addTo(map);
  const imagery = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '© OpenStreetMap', maxZoom: 19, updateWhenZooming: false,
  });
  const monitor = watchProjectTiles(imagery, notify);
  imagery.addTo(map);

  let paused = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const pause = () => { clearTimeout(timer); paused = true; map.closePopup(); };
  const settle = () => { clearTimeout(timer); timer = setTimeout(() => { paused = false; }, 180); };
  const wheel = () => { pause(); settle(); };
  map.on('zoomstart dragstart', pause).on('moveend', settle);
  container.addEventListener('wheel', wheel, { passive: true, capture: true });

  // Leaflet restores window scroll on focus; our layout scrolls inside a panel.
  const focus = (event: MouseEvent) => { if (event.button === 0) container.focus({ preventScroll: true }); };
  container.addEventListener('mousedown', focus, true);
  let frame = 0;
  const observer = new ResizeObserver(() => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => map.invalidateSize({ pan: false, animate: false }));
  });
  observer.observe(container);
  return {
    map,
    canPreview: () => !paused,
    retryTiles: monitor.retry,
    dispose: () => {
      monitor.dispose();
      observer.disconnect(); cancelAnimationFrame(frame); clearTimeout(timer);
      container.removeEventListener('wheel', wheel, true);
      container.removeEventListener('mousedown', focus, true);
      map.off('zoomstart dragstart', pause).off('moveend', settle);
      map.remove();
    },
  };
}
