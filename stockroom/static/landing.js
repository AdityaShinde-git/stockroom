(() => {
  const body = document.body;
  body.classList.add("js-ready");

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const clamp = (v, min = 0, max = 1) => Math.min(max, Math.max(min, v));
  const smooth = (t) => { const x = clamp(t); return x * x * (3 - 2 * x); };
  const pad = (n) => String(n).padStart(2, "0");

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const shortScreen = window.matchMedia("(max-height: 460px)");

  const film = $(".film");
  const stage = $(".stage");
  const scenes = $$(".scene", film);
  const n = scenes.length;

  // Each scene owns a stretch of scroll, measured in screen heights.
  const lens = scenes.map((scene) => Number(scene.dataset.len) || 1.2);
  const starts = lens.map((_, i) => lens.slice(0, i).reduce((a, b) => a + b, 0));
  const total = lens.reduce((a, b) => a + b, 0);
  film.style.setProperty("--total", total);

  const XFADE = 0.3; // half-width of every dissolve, in screen heights

  const hud = $(".hud");
  const hudNum = $(".hud-num");
  const hudStatus = $(".hud-status");
  const hudTime = $(".hud-time");
  const chapterLabel = $(".bar-chapter");
  const tlFill = $(".tl-line i");
  const timeline = $(".timeline");

  const videos = scenes.map((scene) => $("video[data-video-src]", scene));
  const videoOn = scenes.map(() => false);

  let pinned = false;
  let modeReady = false;
  let queued = false;
  let intro = reduceMotion.matches ? 1 : 0;

  /* ---------- Timeline ---------- */

  const ticks = scenes.map((scene, i) => {
    const tick = document.createElement("button");
    tick.type = "button";
    tick.className = "tl-tick";
    tick.style.left = `${(i / (n - 1)) * 100}%`;
    tick.setAttribute("aria-label", scene.dataset.chapter || `Scene ${i + 1}`);
    tick.addEventListener("click", () => goTo(i));
    timeline.appendChild(tick);
    return tick;
  });

  function goTo(i) {
    const filmTop = film.getBoundingClientRect().top + window.scrollY;
    const unit = stage.offsetHeight || window.innerHeight;
    const top = pinned
      ? filmTop + (i === 0 ? 0 : starts[i] + 0.55) * unit
      : scenes[i].getBoundingClientRect().top + window.scrollY;
    window.scrollTo({ top, behavior: reduceMotion.matches ? "auto" : "smooth" });
  }

  $$("[data-goto]").forEach((link) => {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      goTo(Number(link.dataset.goto));
    });
  });

  /* ---------- Film footage ---------- */

  function backdropFor(video) { return video.closest(".bg"); }

  function playVideo(video) {
    if (reduceMotion.matches) return;
    if (!video.src) {
      video.src = video.dataset.videoSrc;
      video.load();
    }
    const playback = video.play();
    if (playback && typeof playback.catch === "function") {
      playback.catch((error) => console.warn("Stockroom film footage could not play.", error));
    }
  }

  function setVideo(i, wanted) {
    const video = videos[i];
    if (!video || videoOn[i] === wanted) return;
    videoOn[i] = wanted;
    if (wanted) playVideo(video);
    else video.pause();
  }

  videos.forEach((video) => {
    if (!video) return;
    const bg = backdropFor(video);
    video.addEventListener("playing", () => bg.classList.add("is-playing"));
    video.addEventListener("pause", () => bg.classList.remove("is-playing"));
    video.addEventListener("error", () => {
      console.error("Stockroom film footage failed to load.", video.currentSrc || video.dataset.videoSrc);
    });
  });

  /* ---------- Live ledger in the bottom bar ---------- */

  let ledgerEl = null;
  let shownValue = null;
  let tweenFrame = 0;
  let changedTimer = 0;

  function setLedger(el) {
    if (el === ledgerEl) return;
    ledgerEl = el;
    hudStatus.textContent = el.dataset.status || "";
    hudTime.textContent = el.dataset.time || "";
    chapterLabel.textContent = el.dataset.chapter || "";

    const to = Number(el.dataset.on);
    const from = shownValue === null ? to : shownValue;
    shownValue = to;
    cancelAnimationFrame(tweenFrame);

    if (from === to || reduceMotion.matches) {
      hudNum.textContent = pad(to);
      return;
    }

    hud.classList.add("is-changed");
    clearTimeout(changedTimer);
    changedTimer = setTimeout(() => hud.classList.remove("is-changed"), 1200);

    const start = performance.now();
    const step = (now) => {
      const k = Math.min(1, (now - start) / 800);
      hudNum.textContent = pad(Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3))));
      if (k < 1) tweenFrame = requestAnimationFrame(step);
    };
    tweenFrame = requestAnimationFrame(step);
  }


  /* ---------- Product half: reveals and the feature showcase ---------- */

  const inTargets = $$("[data-in]");
  if ("IntersectionObserver" in window) {
    const inObserver = new IntersectionObserver((entries, observer) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-in");
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.25 });
    inTargets.forEach((target) => inObserver.observe(target));
  } else {
    inTargets.forEach((target) => target.classList.add("is-in"));
  }

  const feats = $$(".feat");
  const featShots = $$(".fv");
  const featTabs = $$(".feat-tabs button");
  let featActive = -1;

  function updateFeatures() {
    if (!feats.length) return;
    const mid = window.innerHeight * 0.5;
    let active = 0;
    feats.forEach((feat, i) => {
      if (feat.getBoundingClientRect().top <= mid) active = i;
    });
    if (active === featActive) return;
    featActive = active;
    featShots.forEach((shot, i) => shot.classList.toggle("is-on", i === active));
    featTabs.forEach((tab, i) => tab.classList.toggle("is-on", i === active));
  }

  featTabs.forEach((tab, i) => {
    tab.addEventListener("click", () => {
      feats[i].scrollIntoView({ behavior: reduceMotion.matches ? "auto" : "smooth", block: "center" });
    });
  });

  /* ---------- Frame update ---------- */

  function update() {
    queued = false;
    const vh = window.innerHeight;
    const rect = film.getBoundingClientRect();
    const unit = stage.offsetHeight || vh;
    let idx = 0;
    let pos = 0;

    if (pinned) {
      const s = clamp(-rect.top / unit, 0, total);

      scenes.forEach((scene, i) => {
        const a = starts[i];
        const b = a + lens[i];
        const vin = i === 0 ? 1 : smooth((s - (a - XFADE)) / (2 * XFADE));
        const vout = i === n - 1 ? 0 : smooth((s - (b - XFADE)) / (2 * XFADE));
        const vis = vin * (1 - vout);
        const off = vis < 0.002;

        scene.classList.toggle("is-off", off);
        setVideo(i, !off);
        if (off) return;

        const t = clamp((s - (a - XFADE)) / (lens[i] + 2 * XFADE));
        const text = i === 0 ? intro : smooth(clamp((s - (a - XFADE)) / 0.9));

        scene.style.setProperty("--vin", vin.toFixed(3));
        scene.style.setProperty("--vout", vout.toFixed(3));
        scene.style.setProperty("--vis", vis.toFixed(3));
        scene.style.setProperty("--t", t.toFixed(3));
        scene.style.setProperty("--in", text.toFixed(3));
        scene.classList.toggle("is-mid", vis < 0.995);
      });

      for (let i = 0; i < n; i++) if (starts[i] <= s + 1e-6) idx = i;
      pos = idx + clamp((s - starts[idx]) / lens[idx]);
    } else {
      const mid = vh * 0.5;
      scenes.forEach((scene, i) => {
        const r = scene.getBoundingClientRect();
        if (r.top <= mid) idx = i;
        setVideo(i, r.bottom > 0 && r.top < vh);
      });
      const r = scenes[idx].getBoundingClientRect();
      pos = idx + clamp((mid - r.top) / r.height);
      scenes[0].style.setProperty("--in", intro.toFixed(3));
    }

    setLedger(scenes[idx]);
    tlFill.style.transform = `scaleX(${clamp(pos / (n - 1)).toFixed(3)})`;
    ticks.forEach((tick, k) => {
      tick.classList.toggle("is-current", k === idx);
      tick.classList.toggle("is-past", k < idx);
    });

    body.classList.toggle("film-done", rect.bottom < vh * 0.55);
    updateFeatures();
  }

  function queueUpdate() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(update);
  }

  /* ---------- Opening title sequence ---------- */

  function runIntro() {
    if (reduceMotion.matches) {
      intro = 1;
      queueUpdate();
      return;
    }
    const delay = 1100;
    const duration = 2200;
    const t0 = performance.now();
    const tick = (now) => {
      const k = clamp((now - t0 - delay) / duration);
      intro = 1 - Math.pow(1 - k, 3);
      scenes[0].style.setProperty("--in", intro.toFixed(3));
      if (k < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  /* ---------- Pinned film vs stacked scenes ---------- */

  function setMode() {
    const next = !reduceMotion.matches && !shortScreen.matches;
    if (modeReady && next === pinned) return;
    modeReady = true;
    pinned = next;
    film.classList.toggle("is-pinned", pinned);
    scenes.forEach((scene) => {
      scene.classList.remove("is-off", "is-mid");
      ["--vin", "--vout", "--vis", "--t"].forEach((name) => scene.style.removeProperty(name));
      if (scene !== scenes[0]) scene.style.removeProperty("--in");
    });
    queueUpdate();
  }

  // Slight tilt on the insert shots that follows the pointer.
  if (window.matchMedia("(pointer: fine)").matches) {
    window.addEventListener("pointermove", (event) => {
      if (!pinned) return;
      stage.style.setProperty("--mx", ((event.clientX / window.innerWidth) * 2 - 1).toFixed(3));
      stage.style.setProperty("--my", ((event.clientY / window.innerHeight) * 2 - 1).toFixed(3));
    }, { passive: true });
  }

  function onPreferenceChange() {
    setMode();
    queueUpdate();
  }

  window.addEventListener("scroll", queueUpdate, { passive: true });
  window.addEventListener("resize", queueUpdate);

  [reduceMotion, shortScreen].forEach((query) => {
    if (query.addEventListener) query.addEventListener("change", onPreferenceChange);
    else query.addListener(onPreferenceChange);
  });


  /* ---------- Easter egg: the island (loads only when found) ---------- */

  let island = null;
  let islandLoading = false;

  async function openIsland() {
    if (island || islandLoading) return;
    islandLoading = true;
    try {
      const mod = await import("/static/island.js?v=1");
      island = await mod.launch({
        onClose() {
          island = null;
          if (location.hash === "#island") history.replaceState(null, "", location.pathname + location.search);
        }
      });
    } catch (error) {
      console.warn("The island could not load.", error);
    }
    islandLoading = false;
  }

  const recLight = $(".tc");
  if (recLight) {
    const hint = document.createElement("div");
    hint.className = "island-hint";
    hint.setAttribute("role", "status");
    hint.innerHTML = '<strong>Tap the red light 5 times</strong><span>There is a hidden island on this page, and a demo login on it.</span><div class="ih-pips" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></div>';
    recLight.appendChild(hint);
    const title = hint.querySelector("strong");
    const pips = [...hint.querySelectorAll(".ih-pips i")];
    let taps = 0;
    let tapTimer = 0;
    let hintTimer = 0;
    let seen = false;
    try { seen = sessionStorage.getItem("stockroomIslandHint") === "1"; } catch (error) { /* storage can be blocked */ }

    const showHint = (ms) => {
      recLight.classList.add("is-hinting");
      clearTimeout(hintTimer);
      if (ms) hintTimer = setTimeout(() => recLight.classList.remove("is-hinting"), ms);
    };
    const paint = () => {
      pips.forEach((pip, i) => pip.classList.toggle("on", i < taps));
      title.textContent = taps === 0 ? "Tap the red light 5 times" : taps < 5 ? `${5 - taps} more` : "Opening the island";
    };
    const tap = () => {
      taps += 1;
      recLight.classList.add("tap");
      setTimeout(() => recLight.classList.remove("tap"), 140);
      clearTimeout(tapTimer);
      tapTimer = setTimeout(() => { taps = 0; paint(); recLight.classList.remove("is-hinting"); }, 2400);
      showHint(0);
      paint();
      if (taps >= 5) {
        try { sessionStorage.setItem("stockroomIslandHint", "1"); } catch (error) { /* ignore */ }
        setTimeout(() => { taps = 0; paint(); recLight.classList.remove("is-hinting"); }, 900);
        openIsland();
      }
    };
    recLight.addEventListener("click", tap);
    recLight.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); tap(); }
    });
    if (!seen) {
      setTimeout(() => { if (!taps && !document.body.classList.contains("film-done")) showHint(11000); }, 5500);
    }
  }

  let typed = "";
  window.addEventListener("keydown", (event) => {
    if (island || event.metaKey || event.ctrlKey || event.altKey || event.key.length !== 1) return;
    typed = (typed + event.key.toLowerCase()).slice(-6);
    if (typed === "island") { typed = ""; openIsland(); }
  });

  if (location.hash === "#island") openIsland();
  window.addEventListener("hashchange", () => { if (location.hash === "#island") openIsland(); });

  setMode();
  update();
  runIntro();
})();