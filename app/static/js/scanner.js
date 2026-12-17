/* QR-scanner op basis van de camera van het apparaat.
 * Gebruikt de BarcodeDetector-API waar beschikbaar (Chrome/Android) en valt
 * anders terug op jsQR (Safari/iOS, Firefox). Vereist HTTPS of localhost. */
(function (global) {
  'use strict';

  var stream = null, actief = false, detector = null, opties = {};
  var video, canvas, ctx, statusEl, wrap, startKnop, stopKnop;

  function status(tekst) { statusEl.textContent = tekst || ''; }

  function gevonden(waarde) {
    if (!actief) return;
    actief = false;
    status('Code gevonden, bezig met openen…');
    if (navigator.vibrate) navigator.vibrate(80);
    stop();
    // Een QR-code van dit systeem bevat een volledige URL. Open die alleen als het
    // dezelfde server is; anders via de zoekfunctie (voorkomt het openen van vreemde links).
    try {
      var url = new URL(waarde);
      if (url.origin === window.location.origin && url.pathname.indexOf('/q/') !== -1) {
        window.location.href = url.pathname;
        return;
      }
    } catch (e) { /* geen URL */ }
    window.location.href = opties.zoekUrl + '?code=' + encodeURIComponent(waarde);
  }

  function frame() {
    if (!actief) return;
    if (video.readyState === video.HAVE_ENOUGH_DATA) {
      if (detector) {
        detector.detect(video).then(function (codes) {
          if (codes && codes.length) { gevonden(codes[0].rawValue); }
          else { requestAnimationFrame(frame); }
        }).catch(function () { detector = null; requestAnimationFrame(frame); });
        return;
      }
      var b = video.videoWidth, h = video.videoHeight;
      // Verklein voor snelheid
      var schaal = Math.min(1, 640 / Math.max(b, h));
      canvas.width = Math.round(b * schaal);
      canvas.height = Math.round(h * schaal);
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      var data = ctx.getImageData(0, 0, canvas.width, canvas.height);
      var code = global.jsQR(data.data, data.width, data.height, { inversionAttempts: 'dontInvert' });
      if (code && code.data) { gevonden(code.data); return; }
    }
    requestAnimationFrame(frame);
  }

  function start() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      status('Camera niet beschikbaar in deze browser. Gebruik de camera-app van uw telefoon of voer de code handmatig in.');
      return;
    }
    if (!window.isSecureContext) {
      status('De camera werkt alleen via een beveiligde verbinding (https). Gebruik de camera-app of voer de code in.');
      return;
    }
    status('Camera wordt gestart…');
    navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
      .then(function (s) {
        stream = s;
        video.srcObject = s;
        wrap.hidden = false;
        startKnop.hidden = true;
        stopKnop.hidden = false;
        return video.play();
      })
      .then(function () {
        actief = true;
        status('Richt op de QR-code…');
        requestAnimationFrame(frame);
      })
      .catch(function (e) {
        status('Geen toegang tot de camera (' + (e && e.name ? e.name : 'onbekende fout') + '). Controleer de toestemming in uw browser.');
      });
  }

  function stop() {
    actief = false;
    if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; }
    wrap.hidden = true;
    startKnop.hidden = false;
    stopKnop.hidden = true;
  }

  global.Scanner = {
    init: function (o) {
      opties = o || {};
      video = document.getElementById('scanner-video');
      canvas = document.getElementById('scanner-canvas');
      ctx = canvas.getContext('2d', { willReadFrequently: true });
      statusEl = document.getElementById('scanner-status');
      wrap = document.getElementById('scanner-video-wrap');
      startKnop = document.getElementById('scanner-start');
      stopKnop = document.getElementById('scanner-stop');
      if ('BarcodeDetector' in global) {
        try { detector = new global.BarcodeDetector({ formats: ['qr_code'] }); } catch (e) { detector = null; }
      }
      startKnop.addEventListener('click', start);
      stopKnop.addEventListener('click', function () { stop(); status(''); });
      document.addEventListener('visibilitychange', function () { if (document.hidden) stop(); });
      // Direct starten op mobiel als de toestemming al eerder is gegeven
      if (navigator.permissions && navigator.permissions.query) {
        navigator.permissions.query({ name: 'camera' }).then(function (p) {
          if (p.state === 'granted') start();
        }).catch(function () {});
      }
    }
  };
})(window);
