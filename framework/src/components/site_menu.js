const boundSiteMenu = Symbol("boundSiteMenu");

export function bindSiteMenus(root = document) {
  for (const menu of root.querySelectorAll("details.gm-mobile-menu")) {
    if (menu[boundSiteMenu]) continue;
    menu[boundSiteMenu] = true;

    const summary = menu.querySelector("summary");
    menu.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !menu.open || !menu.contains(menu.ownerDocument.activeElement)) return;
      event.preventDefault();
      menu.open = false;
      summary?.focus();
    });

    root.addEventListener("pointerdown", (event) => {
      if (menu.open && !menu.contains(event.target)) menu.open = false;
    });

    menu.addEventListener("focusout", (event) => {
      if (menu.open && event.relatedTarget !== null && !menu.contains(event.relatedTarget)) menu.open = false;
    });
  }
}
