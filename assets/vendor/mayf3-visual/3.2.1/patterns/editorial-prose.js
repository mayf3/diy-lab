/**
 * Mayf3 V3 Pattern: EditorialProse companion controller.
 *
 * The <= 760px mobile guard in editorial-prose.css turns wide prose tables
 * into horizontal scroll regions (display: block + overflow-x: auto).
 * A scrollable region without keyboard access fails WCAG 2.1.1
 * (axe: scrollable-region-focusable, serious), so every prose table gets
 * tabindex="0" to stay keyboard reachable. Idempotent; safe to re-run.
 * Include this script at the end of <body> (or after the prose content).
 */
(function () {
  var SELECTOR = '.mf3 .mf3-prose table, .mf3-prose table';

  function enhance(root) {
    var tables = root.querySelectorAll(SELECTOR);
    for (var i = 0; i < tables.length; i++) {
      if (!tables[i].hasAttribute('tabindex')) {
        tables[i].setAttribute('tabindex', '0');
      }
    }
  }

  enhance(document);
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () {
      enhance(document);
    });
  }
})();
