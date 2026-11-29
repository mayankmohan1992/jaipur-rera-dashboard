/* Applied from <head>, before first paint, so a reader who chose dark never sees
   a flash of light. It lives in a file rather than inline so the page can ship a
   Content-Security-Policy with no 'unsafe-inline' for scripts. */
try {
  if (localStorage.getItem('jr-theme') === 'dark') {
    document.documentElement.dataset.theme = 'dark';
  }
} catch (e) { /* storage disabled: stay light */ }
