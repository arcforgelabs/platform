/* Optional, dependency-free enhancement. Load deferred or after the markup.
   Picker markup: a labelled native select with inherit/paper/night/sepia options.
   Listen on the root for explainer:themechange; event.detail.theme is the choice.
   No automatic picker, persistence, host mutation, or host-theme observation. */
(() => {
  'use strict';
  const rootSelector = '[data-explainer-root]';
  const pickerSelector = 'select[data-explainer-theme-picker]';
  const explicitThemes = new Set(['paper', 'night', 'sepia']);
  const guard = '__explainerThemeEngine_v1_changeListener__';
  const themeOf = root => {
    const theme = root.getAttribute('data-explainer-theme');
    return explicitThemes.has(theme) ? theme : 'inherit';
  };
  const sync = (root, theme) => {
    root.querySelectorAll(pickerSelector).forEach(picker => {
      if (picker.closest(rootSelector) === root) picker.value = theme;
    });
  };
  const initialize = () => {
    document.querySelectorAll(rootSelector).forEach(root => sync(root, themeOf(root)));
  };

  if (!document[guard]) {
    document[guard] = true;
    document.addEventListener('change', event => {
      const picker = event.target;
      if (!picker || typeof picker.matches !== 'function' || !picker.matches(pickerSelector)) return;
      const root = picker.closest(rootSelector);
      if (!root) return;
      const theme = explicitThemes.has(picker.value) ? picker.value : 'inherit';
      if (theme === 'inherit') root.removeAttribute('data-explainer-theme');
      else root.setAttribute('data-explainer-theme', theme);
      sync(root, theme);
      root.dispatchEvent(new CustomEvent('explainer:themechange', {
        bubbles: true,
        detail: { theme }
      }));
    });
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', initialize, { once: true });
    }
  }
  initialize();
})();
