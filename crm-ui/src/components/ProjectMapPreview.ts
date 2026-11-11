import type { Marker } from 'leaflet';

/** Keep the hover card reachable across the small gap above its marker. */
export function bindProjectMapPreview(marker: Marker, container: HTMLElement, canPreview = () => true) {
  const element = marker.getElement();
  if (!element) return () => {};
  let timer: ReturnType<typeof setTimeout> | undefined;
  let popup: HTMLElement | undefined;
  let restoringFocus = false;
  let touchFocus = false;
  const cancel = () => { clearTimeout(timer); timer = undefined; };
  const hasFocus = () => element.matches(':focus-visible') || !!popup?.contains(document.activeElement);
  const closeLater = () => {
    if (timer !== undefined) return;
    timer = setTimeout(() => { timer = undefined; if (!hasFocus()) marker.closePopup(); }, 280);
  };
  const open = () => { cancel(); if (!marker.isPopupOpen()) marker.openPopup(); };
  const pointerDown = (event: PointerEvent) => { touchFocus = event.pointerType === 'touch'; };
  const enter = (event: PointerEvent) => {
    touchFocus = event.pointerType === 'touch';
    if (!touchFocus && !event.buttons && canPreview()) open();
  };
  const focus = () => { if (!touchFocus && !restoringFocus && canPreview() && element.matches(':focus-visible')) open(); };
  const keyboard = () => { touchFocus = false; };
  const move = (event: PointerEvent) => {
    if (event.pointerType === 'touch') return;
    const target = event.target as Node | null;
    if (target && (element.contains(target) || popup?.contains(target))) cancel(); else closeLater();
  };
  const escape = (event: KeyboardEvent) => {
    if (event.key !== 'Escape') return;
    const restore = !!popup?.contains(document.activeElement);
    marker.closePopup();
    if (restore) {
      restoringFocus = true;
      element.focus({ preventScroll: true });
      restoringFocus = false;
    }
  };
  const closed = () => {
    cancel(); element.setAttribute('aria-expanded', 'false');
    container.removeEventListener('pointermove', move, true);
    container.removeEventListener('pointerleave', closeLater);
    document.removeEventListener('keydown', escape);
    popup?.removeEventListener('focusin', cancel);
    popup?.removeEventListener('focusout', closeLater);
    popup = undefined;
  };
  const opened = () => {
    popup = marker.getPopup()?.getElement();
    element.setAttribute('aria-expanded', 'true');
    // Follow actual pointer movement, not marker mouseout: Leaflet auto-pan can
    // move the marker under a stationary pointer when a card is near the edge.
    container.addEventListener('pointermove', move, true);
    container.addEventListener('pointerleave', closeLater);
    document.addEventListener('keydown', escape);
    popup?.addEventListener('focusin', cancel);
    popup?.addEventListener('focusout', closeLater);
  };
  element.setAttribute('aria-expanded', 'false');
  element.addEventListener('pointerenter', enter);
  element.addEventListener('pointerdown', pointerDown);
  element.addEventListener('keydown', keyboard);
  element.addEventListener('focusin', focus);
  element.addEventListener('focusout', closeLater);
  // A tap/click must not toggle closed a preview just opened by hover or focus.
  marker.on('popupopen', opened).on('popupclose', closed).on('click', open);
  return () => {
    closed();
    element.removeEventListener('pointerenter', enter);
    element.removeEventListener('pointerdown', pointerDown);
    element.removeEventListener('keydown', keyboard);
    element.removeEventListener('focusin', focus);
    element.removeEventListener('focusout', closeLater);
    marker.off('popupopen', opened).off('popupclose', closed).off('click', open);
  };
}
