/* Sécurité des appuis -- partagée entre remote.html et control.html.
 *
 * Un bouton marqué `data-guard` ne part que s'il est maintenu appuyé
 * HOLD_MS : une jauge se remplit sous le doigt, un effleurement ou un appui
 * trop court ne fait rien (la page est prévenue par l'événement
 * « guard-hint » pour afficher « Maintiens pour valider »).
 *
 * C'est un réglage PAR APPAREIL (localStorage, clé fletchtime_guard) :
 * « hold » ou « off ». Sans choix explicite : activé sur un appareil tactile
 * (pointeur « coarse », où l'on appuie par erreur sans le voir), désactivé
 * avec une souris.
 *
 * On ne touche pas aux `onclick` des pages : un clic qui n'a pas été validé
 * par un appui long est bloqué en phase de capture, et c'est le même
 * `button.click()` qu'avant qui part une fois la jauge pleine. Jamais posé
 * sur Urgence (voir les pages) : un délai sur un signal de danger est pire
 * qu'une urgence accidentelle, qui se reprend.
 */
(function () {
  "use strict";

  var KEY = "fletchtime_guard";
  var HOLD_MS = 700;

  function getMode() {
    var saved = null;
    try { saved = localStorage.getItem(KEY); } catch (e) { /* stockage bloqué */ }
    if (saved === "hold" || saved === "off") return saved;
    var coarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    return coarse ? "hold" : "off";
  }

  function setMode(mode) {
    try { localStorage.setItem(KEY, mode === "off" ? "off" : "hold"); } catch (e) { /* idem */ }
  }

  var style = document.createElement("style");
  style.textContent =
    "[data-guard] { position: relative; overflow: hidden; -webkit-touch-callout: none;" +
    " user-select: none; -webkit-user-select: none; }" +
    // scaleX plutôt qu'une largeur animée : pas de recalcul de mise en page,
    // fluide même sur un téléphone modeste.
    "[data-guard]::after { content: ''; position: absolute; left: 0; top: 0; bottom: 0;" +
    " width: 100%; background: rgba(255, 255, 255, 0.4); pointer-events: none;" +
    " transform: scaleX(0); transform-origin: left center; }" +
    "[data-guard].guarding::after { transform: scaleX(1);" +
    " transition: transform " + HOLD_MS + "ms linear; }";
  document.head.appendChild(style);

  var timer = null;
  var active = null;
  var startedAt = 0;
  var confirmed = null;  // le bouton dont l'appui long vient d'aboutir

  function isGuarded(el) {
    return !!el && !el.disabled && getMode() === "hold";
  }

  function hint(el) {
    document.dispatchEvent(new CustomEvent("guard-hint", { detail: el }));
  }

  function cancel(showHint) {
    var el = active;
    var tooShort = Date.now() - startedAt < HOLD_MS;
    clearTimeout(timer);
    timer = null;
    active = null;
    if (el) {
      el.classList.remove("guarding");
      if (showHint && tooShort) hint(el);
    }
  }

  function start(el) {
    cancel(false);
    active = el;
    startedAt = Date.now();
    // Force le recalcul de style : sans lui, retirer puis remettre la classe
    // dans la même image ne relancerait pas la transition.
    void el.offsetWidth;
    el.classList.add("guarding");
    timer = setTimeout(function () {
      var done = active;
      cancel(false);
      if (done && !done.disabled) {
        confirmed = done;
        try { done.click(); } finally { confirmed = null; }
      }
    }, HOLD_MS);
  }

  function guardedTarget(e) {
    var el = e.target && e.target.closest ? e.target.closest("[data-guard]") : null;
    return isGuarded(el) ? el : null;
  }

  document.addEventListener("pointerdown", function (e) {
    if (e.button !== undefined && e.button !== 0) return;
    var el = guardedTarget(e);
    if (el) start(el);
  }, true);

  ["pointerup", "pointercancel", "pointerleave"].forEach(function (type) {
    document.addEventListener(type, function (e) {
      if (!active) return;
      if (type === "pointerleave" && e.target !== active) return;
      cancel(type === "pointerup");
    }, true);
  });

  // Le clic natif qui suit un appui trop court (ou la fin d'un appui long)
  // est bloqué : seul le clic déclenché par la jauge pleine passe.
  document.addEventListener("click", function (e) {
    var el = guardedTarget(e);
    if (el && el !== confirmed) {
      e.stopImmediatePropagation();
      e.preventDefault();
    }
  }, true);

  // Menu contextuel d'un appui long sur mobile : inutile ici, et il
  // interromprait la jauge.
  document.addEventListener("contextmenu", function (e) {
    if (guardedTarget(e)) e.preventDefault();
  }, true);

  // Clavier : Entrée / Espace maintenus, même règle que le pointeur.
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Enter" && e.key !== " ") return;
    var el = guardedTarget(e);
    if (!el) return;
    e.preventDefault();
    if (!e.repeat && active !== el) start(el);
  }, true);
  document.addEventListener("keyup", function (e) {
    if ((e.key === "Enter" || e.key === " ") && active) cancel(true);
  }, true);

  window.FletchGuard = { getMode: getMode, setMode: setMode, HOLD_MS: HOLD_MS };
})();
