import type { TileEvent, TileLayer } from 'leaflet';

export type TileStatus = 'ready' | 'failed' | 'retrying';

// Track individual tiles because a completed Leaflet layer can contain failed images.
export function watchProjectTiles(layer: TileLayer, notify: (next: TileStatus) => void) {
  let status: TileStatus = 'ready';
  let timer: number | undefined;
  let disposed = false;
  let received = false;
  const failed = new Set<HTMLElement>();
  function change(next: TileStatus) {
    if (disposed || status === next) return;
    status = next;
    notify(next);
  }
  function errored({ tile }: TileEvent) {
    failed.add(tile);
    tile.style.visibility = 'hidden';
    if (status !== 'retrying') change('failed');
  }
  function unloaded({ tile }: TileEvent) { failed.delete(tile); }
  function loaded({ tile }: TileEvent) {
    received = true;
    failed.delete(tile);
  }
  function complete() {
    window.clearTimeout(timer);
    if (failed.size > 0) change('failed');
    else if (received) change('ready');
    else if (status === 'retrying') change('failed');
  }
  layer.on('tileerror', errored);
  layer.on('tileunload', unloaded);
  layer.on('tileload', loaded);
  layer.on('load', complete);
  return {
    retry() {
      if (disposed || status !== 'failed') return;
      change('retrying');
      failed.clear();
      received = false;
      timer = window.setTimeout(() => change('failed'), 12000);
      try {
        layer.redraw();
      } catch {
        window.clearTimeout(timer);
        change('failed');
      }
    },
    dispose() {
      disposed = true;
      window.clearTimeout(timer);
      layer.off('tileerror', errored);
      layer.off('tileunload', unloaded);
      layer.off('tileload', loaded);
      layer.off('load', complete);
      failed.clear();
    },
  };
}
