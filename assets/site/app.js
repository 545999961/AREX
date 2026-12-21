/* AREX-3 interactive behaviors: hero typing headline, 4-slide vector figure carousel,
   endogenous self-verification mode inspector & loop animation, benchmark table tabs, and series switcher. */
(() => {
  'use strict';

  const header = document.querySelector('.site-header');
  const navLinks = [...document.querySelectorAll('.site-nav a')];
  const sections = navLinks
    .map(link => document.querySelector(link.getAttribute('href')))
    .filter(Boolean);
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

  // 1. Hero typing headline
  const target = document.getElementById('typed-phrase');
  if (target) {
    const titleMarkup = target.innerHTML;
    const phrases = [
      'Advancing Long-Horizon Agents\nfor Scientific Research.',
      'Endogenous self-verification\nwithout test-time feedback.',
      'Frontier scientific reasoning\nwith 27B parameters.',
    ];
    let phraseIndex = 0;
    let characterIndex = phrases[0].length;
    let deleting = true;
    let typingTimer = 0;
    let titleVisible = true;

    const renderPhrase = () => {
      const lines = phrases[phraseIndex].slice(0, characterIndex).split('\n');
      target.replaceChildren(document.createTextNode(lines[0]));
      if (lines.length > 1) {
        const br = document.createElement('br');
        br.className = 'title-break';
        target.append(br, document.createTextNode(` ${lines[1]}`));
      }
    };

    const typeNext = () => {
      if (reducedMotion.matches) return;
      if (document.hidden || !titleVisible) {
        typingTimer = setTimeout(typeNext, 450);
        return;
      }
      const phrase = phrases[phraseIndex];
      characterIndex += deleting ? -1 : 1;
      renderPhrase();
      let delay = deleting ? 20 : 52;
      if (!deleting && characterIndex === phrase.length) {
        deleting = true;
        delay = 3600;
      } else if (deleting && characterIndex === 0) {
        deleting = false;
        phraseIndex = (phraseIndex + 1) % phrases.length;
        delay = 340;
      }
      typingTimer = setTimeout(typeNext, delay);
    };

    const resetTitle = () => {
      clearTimeout(typingTimer);
      target.innerHTML = titleMarkup;
      phraseIndex = 0;
      characterIndex = phrases[0].length;
      deleting = true;
      if (!reducedMotion.matches) typingTimer = setTimeout(typeNext, 3600);
    };

    new IntersectionObserver(entries => {
      titleVisible = entries[0].isIntersecting;
    }).observe(document.getElementById('hero-title'));
    reducedMotion.addEventListener('change', resetTitle);
    resetTitle();
  }

  // 2. Results figure carousel
  const results = document.getElementById('results');
  if (results) {
    const viewport = results.querySelector('.results-viewport');
    const slides = [...results.querySelectorAll('[data-result-slide]')];
    const captions = [...results.querySelectorAll('[data-result-caption]')];
    const selectors = [...results.querySelectorAll('[data-result-index]')];
    const playback = results.querySelector('.results-playback');
    let activeIndex = 0;
    let timer = 0;
    let visible = false;
    let hovered = false;
    let focusPaused = false;
    let rotating = !reducedMotion.matches;

    const showSlide = index => {
      activeIndex = index;
      results.dataset.activeResult = String(index);
      slides.forEach((slide, i) => {
        const active = i === index;
        slide.classList.toggle('is-active', active);
        slide.setAttribute('aria-hidden', String(!active));
        slide.inert = !active;
        captions[i].classList.toggle('is-active', active);
        captions[i].setAttribute('aria-hidden', String(!active));
        selectors[i].setAttribute('aria-pressed', String(active));
      });
      viewport.scrollLeft = 0;
    };

    const schedule = () => {
      clearTimeout(timer);
      playback.classList.toggle('is-paused', !rotating);
      const label = rotating ? 'Pause automatic figure rotation' : 'Start automatic figure rotation';
      playback.setAttribute('aria-label', label);
      playback.title = label;
      if (!rotating || !visible || hovered || focusPaused || document.hidden) return;
      timer = setTimeout(() => {
        const next = (activeIndex + 1) % slides.length;
        const imgs = [...slides[next].querySelectorAll('img')];
        if (imgs.every(img => img.complete && img.naturalWidth)) showSlide(next);
        schedule();
      }, 4800);
    };

    const selectSlide = index => {
      rotating = false;
      showSlide(index);
      schedule();
    };

    selectors.forEach((btn, index) => {
      btn.addEventListener('click', () => selectSlide(index));
      btn.addEventListener('keydown', event => {
        const dir = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
        if (!dir) return;
        event.preventDefault();
        const next = (index + dir + slides.length) % slides.length;
        selectors[next].focus();
        selectSlide(next);
      });
    });

    playback.addEventListener('click', () => {
      rotating = !rotating;
      if (rotating) focusPaused = false;
      schedule();
    });
    results.addEventListener('pointerenter', e => {
      if (e.pointerType === 'touch') return;
      hovered = true;
      schedule();
    });
    results.addEventListener('pointerleave', () => {
      hovered = false;
      schedule();
    });
    viewport.addEventListener('pointerdown', () => {
      rotating = false;
      schedule();
    });
    results.addEventListener('focusin', () => {
      focusPaused = true;
      schedule();
    });
    results.addEventListener('focusout', () =>
      setTimeout(() => {
        if (!results.contains(document.activeElement)) focusPaused = false;
        schedule();
      }, 0)
    );
    document.addEventListener('visibilitychange', schedule);
    reducedMotion.addEventListener('change', () => {
      if (reducedMotion.matches) rotating = false;
      schedule();
    });
    new IntersectionObserver(
      entries => {
        visible = entries[0].isIntersecting && entries[0].intersectionRatio >= 0.25;
        schedule();
      },
      { threshold: [0, 0.25] }
    ).observe(viewport);
    results.querySelector('.results-controls').hidden = false;
    schedule();
  }

  // 3. Endogenous Self-Verification loop animation & 3-mode trace switcher
  const loopNodes = [...document.querySelectorAll('[data-loop-step]')];
  const modeButtons = [...document.querySelectorAll('[data-verify-mode]')];
  const traceBodies = [...document.querySelectorAll('[data-trace-panel]')];
  const traceEnvBadge = document.getElementById('trace-env-label');
  const envLabels = {
    insilico: 'python_execute · R / Bioconductor + Go PCR',
    visual: 'python_execute + Read(dpi=220) · Multimodal',
    multisource: 'web_search + browse_url · NCBI / UniProt / Patents',
  };

  modeButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const mode = btn.dataset.verifyMode;
      modeButtons.forEach(b => b.setAttribute('aria-selected', String(b === btn)));
      traceBodies.forEach(panel => {
        panel.classList.toggle('is-active', panel.dataset.tracePanel === mode);
      });
      if (traceEnvBadge && envLabels[mode]) {
        traceEnvBadge.textContent = envLabels[mode];
      }
    });
  });

  if (loopNodes.length) {
    let stepIndex = 0;
    let loopTimer = 0;
    let loopVisible = false;

    const tickLoop = () => {
      clearTimeout(loopTimer);
      if (reducedMotion.matches || !loopVisible || document.hidden) {
        loopNodes.forEach(n => n.classList.remove('is-active'));
        return;
      }
      loopNodes.forEach((n, i) => n.classList.toggle('is-active', i === stepIndex));
      stepIndex = (stepIndex + 1) % loopNodes.length;
      loopTimer = setTimeout(tickLoop, 1150);
    };

    const loopSvg = document.querySelector('.idea-loop');
    if (loopSvg) {
      new IntersectionObserver(
        entries => {
          loopVisible = entries[0].isIntersecting;
          tickLoop();
        },
        { threshold: 0.25 }
      ).observe(loopSvg);
    }
    document.addEventListener('visibilitychange', tickLoop);
    reducedMotion.addEventListener('change', tickLoop);
  }

  // 4. Interactive Benchmark Comparison Table Tabs
  const tableTabs = [...document.querySelectorAll('[data-table-tab]')];
  const tablePanels = [...document.querySelectorAll('[data-table-panel]')];
  const tableFootnote = document.getElementById('table-footnote');
  const footnotes = {
    science:
      'Scientific research benchmarks. Model size denotes total parameters. BioMysteryBench reports accuracy (%) on Easy (73), Hard (17), and All (90) tasks under single-run evaluation.',
    deep:
      'Deep research benchmarks. DeepSearchQA reports F1; BrowseComp, HLE (text-only with tools unless marked * for full set), and GAIA report accuracy (%).',
    coding:
      'Algorithmic programming and machine learning engineering. Frontier-CS reports mean graded score across 188 tasks; MLE-Lite reports Any Medal rate (%) across 22 competitions.',
  };

  tableTabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const key = tab.dataset.tableTab;
      tableTabs.forEach(t => t.setAttribute('aria-selected', String(t === tab)));
      tablePanels.forEach(p => p.classList.toggle('is-active', p.dataset.tablePanel === key));
      if (tableFootnote && footnotes[key]) tableFootnote.textContent = footnotes[key];
    });
  });

  // 5. AREX Series Evolution Preview Switcher
  const seriesCards = [...document.querySelectorAll('[data-series-fig]')];
  const seriesImg = document.getElementById('series-preview-img');
  const seriesTitle = document.getElementById('series-preview-title');
  const seriesSub = document.getElementById('series-preview-sub');

  seriesCards.forEach(card => {
    const activate = () => {
      seriesCards.forEach(c => c.classList.toggle('is-active', c === card));
      if (seriesImg) {
        seriesImg.src = card.dataset.seriesFig;
        seriesImg.alt = card.dataset.seriesTitle;
      }
      if (seriesTitle) seriesTitle.textContent = card.dataset.seriesTitle;
      if (seriesSub) seriesSub.textContent = card.dataset.seriesSub;
    };
    card.addEventListener('click', event => {
      if (event.target.closest('a')) return;
      activate();
    });
    card.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        if (event.target.closest('a')) return;
        event.preventDefault();
        activate();
      }
    });
  });

  // 6. Scroll-spy navigation highlight
  let scrollFrame = 0;
  const updateActiveSection = () => {
    scrollFrame = 0;
    const threshold = (header ? header.offsetHeight : 64) + 36;
    let current = sections[0];
    for (const sec of sections) {
      if (sec.getBoundingClientRect().top <= threshold) current = sec;
    }
    navLinks.forEach(link => {
      if (current && link.getAttribute('href') === `#${current.id}`) {
        link.setAttribute('aria-current', 'location');
      } else {
        link.removeAttribute('aria-current');
      }
    });
  };

  window.addEventListener(
    'scroll',
    () => {
      if (!scrollFrame) scrollFrame = requestAnimationFrame(updateActiveSection);
    },
    { passive: true }
  );
  window.addEventListener('load', updateActiveSection);
  updateActiveSection();
})();
