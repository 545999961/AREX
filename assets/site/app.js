/* AREX-3 interactive behaviors: hero typing headline, accessible figure tabs,
   verification loop & worked-case notebook tabs, benchmark table tabs, and scroll-spy. */
(() => {
  'use strict';

  const header = document.querySelector('.site-header');
  const navLinks = [...document.querySelectorAll('.site-nav a')];
  const sections = navLinks
    .map(link => document.querySelector(link.getAttribute('href')))
    .filter(Boolean);
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

  // Reusable WAI-ARIA tablist controller with Left/Right/Home/End keyboard navigation
  const bindTablist = (tabs, onActivate) => {
    const select = (nextTab, moveFocus = false) => {
      tabs.forEach(tab => {
        const active = tab === nextTab;
        tab.setAttribute('aria-selected', String(active));
        tab.tabIndex = active ? 0 : -1;
      });
      if (moveFocus) nextTab.focus();
      onActivate(nextTab);
    };

    tabs.forEach((tab, index) => {
      tab.addEventListener('click', () => select(tab, false));
      tab.addEventListener('keydown', event => {
        let nextIndex = null;
        if (event.key === 'ArrowRight') nextIndex = (index + 1) % tabs.length;
        else if (event.key === 'ArrowLeft') nextIndex = (index - 1 + tabs.length) % tabs.length;
        else if (event.key === 'Home') nextIndex = 0;
        else if (event.key === 'End') nextIndex = tabs.length - 1;
        if (nextIndex === null) return;
        event.preventDefault();
        select(tabs[nextIndex], true);
      });
    });
  };

  // 1. Hero typing headline
  const target = document.getElementById('typed-phrase');
  if (target) {
    const titleMarkup = target.innerHTML;
    const phrases = [
      'Advancing Long-Horizon Agents\nfor Scientific Research.',
      'Endogenous self-verification\nwithout test-time feedback.',
      'Frontier scientific investigation\nwith 27B parameters.',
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
        delay = 3800;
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
      if (!reducedMotion.matches) typingTimer = setTimeout(typeNext, 3800);
    };

    new IntersectionObserver(entries => {
      titleVisible = entries[0].isIntersecting;
    }).observe(document.getElementById('hero-title'));
    reducedMotion.addEventListener('change', resetTitle);
    resetTitle();
  }

  // 2. Experimental figures tab switcher (reader-controlled, natural figure aspect ratios)
  const results = document.getElementById('results');
  if (results) {
    const viewport = results.querySelector('.results-viewport');
    const slides = [...results.querySelectorAll('[data-result-slide]')];
    const captions = [...results.querySelectorAll('[data-result-caption]')];
    const selectors = [...results.querySelectorAll('[data-result-index]')];

    results.dataset.activeResult = '0';
    bindTablist(selectors, activeTab => {
      const index = Number(activeTab.dataset.resultIndex || 0);
      results.dataset.activeResult = String(index);
      slides.forEach((slide, i) => {
        const active = i === index;
        slide.classList.toggle('is-active', active);
        slide.hidden = !active;
      });
      captions.forEach((caption, i) => {
        const active = i === index;
        caption.classList.toggle('is-active', active);
        caption.hidden = !active;
      });
      if (viewport) viewport.scrollLeft = 0;
    });
  }

  // 3. Endogenous Self-Verification loop animation & worked-case notebook tabs
  const modeTabs = [...document.querySelectorAll('[data-verify-mode]')];
  const tracePanels = [...document.querySelectorAll('[data-trace-panel]')];
  if (modeTabs.length) {
    bindTablist(modeTabs, activeTab => {
      const mode = activeTab.dataset.verifyMode;
      tracePanels.forEach(panel => {
        const active = panel.dataset.tracePanel === mode;
        panel.classList.toggle('is-active', active);
        panel.hidden = !active;
      });
    });
  }

  const loopNodes = [...document.querySelectorAll('[data-loop-step]')];
  if (loopNodes.length) {
    let stepIndex = 0;
    let loopTimer = 0;
    let loopVisible = false;

    const tickLoop = () => {
      clearTimeout(loopTimer);
      if (reducedMotion.matches || !loopVisible || document.hidden) {
        loopNodes.forEach(node => node.classList.remove('is-active'));
        return;
      }
      loopNodes.forEach((node, i) => node.classList.toggle('is-active', i === stepIndex));
      stepIndex = (stepIndex + 1) % loopNodes.length;
      loopTimer = setTimeout(tickLoop, 1250);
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

  // 4. Detailed Benchmark Comparison Table Tabs
  const tableTabs = [...document.querySelectorAll('[data-table-tab]')];
  const tablePanels = [...document.querySelectorAll('[data-table-panel]')];
  const tableFootnote = document.getElementById('table-footnote');
  const footnotes = {
    science:
      'Scientific research accuracy (%). LABBench2 covers 2,540 instances across 19 splits (1,912 unique question IDs; up to 60 turns). BioMysteryBench covers 90 tasks (73 human-solvable Easy, 17 human-hard Hard; up to 120 steps). † Vals.ai BioMysteryBench leaderboard; ‡ BigBang report; unmarked rows are evaluated in our matched environments.',
    deep:
      'Deep research results. DeepSearchQA reports F1 (%); BrowseComp, HLE, and GAIA report accuracy (%). On HLE, * marks the full multimodal set and unmarked scores use the text-only subset with tools. † marks third-party sources documented in the paper appendix.',
    coding:
      'Engineering results. Frontier-CS reports mean graded score across the 188-task Agent Track; MLE-Lite reports Any Medal rate (%) across 22 competitions (mean over 3 seeds for AREX-3 and AREX-2). ⋄ marks our baseline runs; † marks third-party MLE-Lite results evaluated under different agent frameworks or iteration budgets.',
  };

  if (tableTabs.length) {
    bindTablist(tableTabs, activeTab => {
      const key = activeTab.dataset.tableTab;
      tablePanels.forEach(panel => {
        const active = panel.dataset.tablePanel === key;
        panel.classList.toggle('is-active', active);
        panel.hidden = !active;
      });
      if (tableFootnote && footnotes[key]) tableFootnote.textContent = footnotes[key];
    });
  }

  // 5. Scroll-spy navigation highlight (including near-bottom detection)
  let scrollFrame = 0;
  const updateActiveSection = () => {
    scrollFrame = 0;
    const threshold = (header ? header.offsetHeight : 62) + 40;
    let current = sections[0];
    for (const sec of sections) {
      if (sec.getBoundingClientRect().top <= threshold) current = sec;
    }
    if (
      sections.length &&
      window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 24
    ) {
      current = sections[sections.length - 1];
    }
    navLinks.forEach(link => {
      if (current && link.getAttribute('href') === `#${current.id}`) {
        link.setAttribute('aria-current', 'location');
      } else {
        link.removeAttribute('aria-current');
      }
    });
  };

  const requestSectionUpdate = () => {
    if (!scrollFrame) scrollFrame = requestAnimationFrame(updateActiveSection);
  };
  addEventListener('scroll', requestSectionUpdate, { passive: true });
  addEventListener('resize', requestSectionUpdate);
  updateActiveSection();
})();
