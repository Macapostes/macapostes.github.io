// Los navegadores de escritorio conservan los dos botones.
(() => {
  const ua = navigator.userAgent;
  const ipad = /Macintosh/i.test(ua) && navigator.maxTouchPoints > 1;
  if (/Android/i.test(ua)) {
    location.replace(document.getElementById("android").href);
  } else if (/iPhone|iPad|iPod/i.test(ua) || ipad) {
    location.replace(document.getElementById("ios").href);
  }
})();
