// Vinyl Stream (appended to ~/.surf/script.js on the Pi). Only acts on paulmercur.io.
// Fits the page to the 640x480 screen and lets the iPod's play/pause button (sent as a
// "p" key press) move the tonearm: it replays the same mouse drag a person would make, so the page's own code
// decides when the record spins and the stream plays.
(function () {
  if (location.hostname !== "paulmercur.io" || location.pathname.indexOf("/vinyl-streamer") !== 0) return;

  var CSS = [
    "html, body { overflow: hidden !important; cursor: none !important; }",
    "#chatWindow, .slider-container, #audioElement, #listener-count-container { display: none !important; }",
    "#tonearmImage { transition: transform 0.8s ease-in-out !important; }"
  ].join("\n");

  var down = false, rot = 0;
  var DROP = 20;           // degrees; the page plays once the arm passes 5.5
  var PX = 7;              // page: 1 degree per 7 px of drag on wide screens

  function mouse(type, target, x, y) {
    target.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y, view: window }));
  }

  // One drag in a single step (timers crawl on the Pi while the record spins);
  // a CSS transition animates the swing itself.
  function swing(toDeg) {
    var arm = document.getElementById("tonearmImage");
    if (!arm) return;
    var r = arm.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    mouse("mousedown", arm, x, y);
    mouse("mousemove", document, x - (toDeg - rot) * PX, y);   // dragging left raises the angle
    mouse("mouseup", document, x - (toDeg - rot) * PX, y);
    rot = toDeg;
  }

  // Say so when nothing is being broadcast (the stream URL answers 404 then)
  function notice(text) {
    var n = document.getElementById("ipod-notice");
    if (!n) {
      n = document.createElement("div");
      n.id = "ipod-notice";
      n.style.cssText = "position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:99;" +
        "background:rgba(0,0,0,0.75);color:#f3c35b;font:bold 22px sans-serif;padding:10px 22px;" +
        "border-radius:12px;white-space:nowrap;";
      document.body.appendChild(n);
    }
    n.textContent = text;
    n.style.display = text ? "block" : "none";
  }

  function checkLive() {
    var ctl = new AbortController();
    fetch("/stream/stream", { signal: ctl.signal, cache: "no-store" }).then(function (r) {
      ctl.abort();                                   // only needed the answer, not the audio
      if (!r.ok && down) notice("The stream is off the air right now");
    }).catch(function () {});
  }

  // the iPod sends a real "p" key press for play/pause
  document.addEventListener("keydown", function (e) {
    if (e.key !== "p" || e.ctrlKey || e.altKey || e.metaKey) return;
    e.preventDefault();
    down = !down;
    swing(down ? DROP : 0);
    if (down) checkLive(); else notice("");
  }, true);

  // test mode (?ipodtest): keep the stream muted and show the page state in a corner
  if (location.search.indexOf("ipodtest") >= 0) {
    setInterval(function () {
      var au = document.getElementById("audioElement"), rec = document.getElementById("vinyl-image-container");
      if (!au) return;
      au.muted = true;
      var box = document.getElementById("ipodtest") || document.body.appendChild(Object.assign(
        document.createElement("div"), { id: "ipodtest" }));
      box.style.cssText = "position:fixed;left:4px;bottom:4px;color:#8f8;font:14px sans-serif;z-index:99";
      box.textContent = "arm " + Math.round(rot) + " spin " + !rec.classList.contains("paused") +
        " paused " + au.paused + " t " + au.currentTime.toFixed(1);
    }, 500);
  }

  function init() {
    var s = document.createElement("style");
    s.textContent = CSS;
    document.head.appendChild(s);
  }
  if (document.body) init(); else document.addEventListener("DOMContentLoaded", init);
})();
