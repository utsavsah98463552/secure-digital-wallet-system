// Client-side helpers. Kept in a static file (no inline scripts) so the
// Content-Security-Policy can forbid inline JavaScript.
(function () {
  'use strict';

  var qr = document.getElementById('qrcode');
  if (qr && qr.dataset.uri && typeof QRCode !== 'undefined') {
    // eslint-disable-next-line no-new
    new QRCode(qr, { text: qr.dataset.uri, width: 192, height: 192 });
  }

  var secret = document.getElementById('otp-secret');
  if (secret) {
    secret.addEventListener('focus', function () { secret.select(); });
  }
})();
