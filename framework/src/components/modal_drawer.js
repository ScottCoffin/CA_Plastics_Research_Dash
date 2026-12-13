const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function createModalDrawer(drawer, documentImpl = document, exempt = []) {
  let previous = [];
  // Late data can replace the focused control; focus then falls to the page, so bring it back.
  const Observer = documentImpl.defaultView?.MutationObserver;
  const observer = Observer && new Observer(() => {
    if (documentImpl.activeElement && documentImpl.activeElement !== documentImpl.body) return;
    (focusable()[0] || drawer).focus();
  });
  function focusable() {
    return [...drawer.querySelectorAll(FOCUSABLE)].filter((node) => !node.hidden && node.getClientRects().length && !node.closest('[inert]'));
  }
  function restore() {
    observer?.disconnect();
    for (const [node, wasInert] of previous) node.inert = wasInert;
    previous = [];
  }
  function open() {
    restore();
    for (let current = drawer; current.parentElement; current = current.parentElement) {
      for (const sibling of current.parentElement.children) {
        if (sibling !== current && !exempt.includes(sibling)) {
          previous.push([sibling, sibling.inert]);
          sibling.inert = true;
        }
      }
    }
    observer?.observe(drawer, {childList: true, subtree: true});
  }
  function keydown(event) {
    if (event.key !== "Tab") return;
    const items = focusable();
    if (!items.length) { event.preventDefault(); drawer.focus(); return; }
    const first = items[0], last = items.at(-1);
    if (!drawer.contains(documentImpl.activeElement) || (event.shiftKey && documentImpl.activeElement === first)) {
      event.preventDefault(); (event.shiftKey ? last : first).focus();
    } else if (!event.shiftKey && documentImpl.activeElement === last) {
      event.preventDefault(); first.focus();
    }
  }
  return {open, close: restore, keydown};
}
