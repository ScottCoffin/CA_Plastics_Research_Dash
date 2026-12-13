const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function createModalDrawer(drawer, documentImpl = document, exempt = []) {
  let previous = [];
  function restore() {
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
  }
  function keydown(event) {
    if (event.key !== "Tab") return;
    const items = [...drawer.querySelectorAll(FOCUSABLE)].filter((node) => !node.hidden && node.getClientRects().length && !node.closest('[inert]'));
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
