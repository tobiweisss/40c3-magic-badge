/* A menu at any place of the page: right-click menus, and the menus of buttons. */
let close = () => {};
export const closeMenu = () => close();

/** items: {label, run, key, hint, disabled, danger}; null is a line between groups. The arrow keys move through
 * the menu, Escape or a click elsewhere closes it. `owner` is the button it belongs to, if any. */
export function openMenu(x, y, items, owner = null) {
  close();
  const menu = document.createElement('div'), before = document.activeElement;
  menu.className = 'popup menu';
  menu.setAttribute('role', 'menu');
  for (const item of items) {
    if (!item) { menu.append(document.createElement('hr')); continue; }
    const b = document.createElement('button'), label = document.createElement('span');
    b.setAttribute('role', 'menuitem');
    label.textContent = item.label;
    b.append(label);
    if (item.key) { const key = document.createElement('kbd'); key.textContent = item.key; b.append(key); }
    b.title = item.hint || '';
    b.classList.toggle('danger', !!item.danger);
    b.setAttribute('aria-disabled', !!item.disabled); // it still shows why
    b.addEventListener('click', () => { if (!item.disabled) { close(); item.run(); } });
    menu.append(b);
  }
  document.body.append(menu);
  menu.style.left = `${Math.max(4, Math.min(x, innerWidth - menu.offsetWidth - 4))}px`;
  menu.style.top = `${Math.max(4, Math.min(y, innerHeight - menu.offsetHeight - 4))}px`;
  owner?.setAttribute('aria-expanded', 'true');

  const outside = e => { if (!menu.contains(e.target) && !owner?.contains(e.target)) close(); };
  const buttons = [...menu.querySelectorAll('button')];
  const move = to => buttons[(to + buttons.length) % buttons.length].focus({preventScroll: true});
  menu.addEventListener('keydown', e => {
    e.stopPropagation(); // no shortcuts meanwhile
    const i = buttons.indexOf(document.activeElement);
    if (e.key === 'Escape' || e.key === 'Tab') { e.preventDefault(); close(); } else if (e.key === 'ArrowDown') { e.preventDefault(); move(i + 1); } else if (e.key === 'ArrowUp') { e.preventDefault(); move(i < 0 ? -1 : i - 1); } else if (e.key === 'Home') { e.preventDefault(); move(0); } else if (e.key === 'End') { e.preventDefault(); move(-1); }
  });
  menu.addEventListener('contextmenu', e => e.preventDefault());
  document.addEventListener('pointerdown', outside, true);
  move(0);
  const shut = close = () => {
    close = () => {};
    const had = menu.contains(document.activeElement);
    document.removeEventListener('pointerdown', outside, true);
    window.removeEventListener('blur', shut);
    window.removeEventListener('resize', shut);
    owner?.setAttribute('aria-expanded', 'false');
    menu.remove();
    if (had && before?.isConnected) before.focus({preventScroll: true});
  };
  window.addEventListener('blur', shut);
  window.addEventListener('resize', shut);
}
