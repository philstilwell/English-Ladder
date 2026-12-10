/* Progressive enhancement: every story remains readable without JavaScript. */
(() => {
  "use strict";
  const stages = ["read", "practice", "discuss"];
  const definitionLanguages = { en: "English", ja: "Japanese", ko: "Korean", "zh-Hans": "Chinese", es: "Spanish", "pt-BR": "Portuguese", fr: "French", de: "German" };
  const languageKey = "english-ladder-vocabulary-language-v1";
  const vocabularyViews = [];
  function supportedLanguage(value) {
    return Object.hasOwn(definitionLanguages, value) ? value : "en";
  }
  function savedLanguage() {
    try { return supportedLanguage(localStorage.getItem(languageKey)); } catch { return "en"; }
  }
  let definitionLanguage = savedLanguage();
  document.documentElement.dataset.definitionLanguage = definitionLanguage;
  function changeDefinitionLanguage(language, save = false) {
    definitionLanguage = supportedLanguage(language);
    if (save) {
      try { localStorage.setItem(languageKey, definitionLanguage); } catch { /* The controls still work on this page. */ }
    }
    vocabularyViews.forEach(update => update(definitionLanguage));
    document.documentElement.dataset.definitionLanguage = definitionLanguage;
    window.dispatchEvent(new CustomEvent("vocabulary-language-changed", { detail: { language: definitionLanguage } }));
  }
  window.addEventListener("storage", (event) => {
    if (event.key === languageKey || event.key === null) changeDefinitionLanguage(savedLanguage());
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) changeDefinitionLanguage(savedLanguage());
  });
  const featureStart = document.querySelector("#feature-start");
  document.querySelectorAll('input[name="feature-level"]').forEach((input) => {
    input.addEventListener("change", () => {
      if (featureStart && ["beginner", "intermediate", "advanced"].includes(input.value)) {
        const href = input.dataset.lessonHref;
        if (href && /^(?:stories\/[a-z-]+\/)?(?:beginner|intermediate|advanced)\.html(?:#lesson-\d{4}-\d{2}-\d{2})?$/.test(href)) {
          featureStart.setAttribute("href", href);
        }
      }
    });
  });

  const lessonViews = new Map();
  const headerSections = document.querySelector(".level-toolbar .level-section-controls");
  const headerButtons = [...(headerSections?.querySelectorAll("[data-lesson-stage]") || [])];
  let activeLesson = null;
  let activeSection = null;
  function selectLesson(lesson) {
    const view = lessonViews.get(lesson);
    if (!view) return;
    if (activeLesson === lesson && activeSection === view.stage) return;
    activeLesson = lesson;
    activeSection = view.stage;
    headerButtons.forEach(button => {
      const index = stages.indexOf(button.dataset.lessonStage);
      if (index < 0) return;
      button.setAttribute("aria-controls", view.panels[index].id);
      if (index === view.stage) button.setAttribute("aria-current", "step");
      else button.removeAttribute("aria-current");
    });
    window.dispatchEvent(new CustomEvent("lesson-section-changed", {
      detail: { lesson, stage: stages[view.stage] },
    }));
  }
  function firstAvailableLesson() {
    return [...lessonViews.keys()].find(lesson => lesson.tagName !== "DETAILS" || lesson.open)
      || lessonViews.keys().next().value;
  }

  document.querySelectorAll(".daily-lesson").forEach((lesson, lessonIndex) => {
    const panels = stages.map((stage) => lesson.querySelector(`[data-stage="${stage}"]`));
    if (panels.some((panel) => !panel)) return;
    const content = lesson.querySelector(".lesson-content");
    const nav = content.querySelector(":scope > .learning-flow") || document.createElement("nav");
    nav.className = "learning-flow";
    nav.setAttribute("aria-label", "Lesson steps");
    nav.hidden = false;
    const stepButtons = stages.map((stage, index) => {
      const button = nav.children[index] || document.createElement("button");
      button.type = "button";
      button.disabled = false;
      button.textContent = `${index + 1}. ${stage[0].toUpperCase() + stage.slice(1)}`;
      panels[index].id = `learning-${lessonIndex}-${stage}`;
      button.setAttribute("aria-controls", panels[index].id);
      button.addEventListener("click", () => showStage(index, true));
      if (!button.parentElement) nav.append(button);
      return button;
    });
    if (!nav.parentElement) content.prepend(nav);
    const view = { panels, showStage, stage: 0 };
    lessonViews.set(lesson, view);
    function showStage(index, focus) {
      view.stage = index;
      panels.forEach((panel, panelIndex) => {
        panel.hidden = panelIndex !== index;
        if (panelIndex === index) stepButtons[panelIndex].setAttribute("aria-current", "step");
        else stepButtons[panelIndex].removeAttribute("aria-current");
      });
      if (focus || activeLesson === lesson) selectLesson(lesson);
      if (focus) {
        const heading = panels[index].querySelector("h2, h3");
        if (heading) {
          heading.tabIndex = -1;
          heading.focus({ preventScroll: true });
        }
        const target = nav.getClientRects().length ? nav : panels[index];
        target.scrollIntoView({ block: "start", behavior: "auto" });
      }
    }
    panels.forEach((panel, index) => {
      const actions = panel.querySelector(":scope > .stage-actions") || document.createElement("div");
      actions.className = "stage-actions";
      actions.hidden = false;
      if (index > 0) {
        const back = actions.querySelector(".secondary-button") || document.createElement("button");
        back.type = "button";
        back.disabled = false;
        back.className = "secondary-button";
        back.textContent = "← " + (index === 1 ? "Read again" : "Back to practice");
        back.addEventListener("click", () => showStage(index - 1, true));
        if (!back.parentElement) actions.append(back);
      }
      const next = actions.querySelector(".primary-button") || document.createElement("button");
      next.type = "button";
      next.disabled = false;
      next.className = "primary-button";
      next.textContent = ["Check your understanding in the 'Practice' section.", "Discuss the story →", "Finish lesson ✓"][index];
      if (index === 2) {
        next.dataset.finishLesson = "";
        next.setAttribute("aria-pressed", "false");
      }
      next.addEventListener("click", () => {
        if (index < 2) showStage(index + 1, true);
        else {
          const message = panel.querySelector(".completion-message");
          const completed = next.getAttribute("aria-pressed") !== "true";
          message.hidden = false;
          message.textContent = completed ? "Lesson marked complete." : "Lesson marked unfinished.";
          message.dataset.completionState = completed ? "complete" : "unfinished";
          next.textContent = completed ? "Completed ✓" : "Finish lesson ✓";
          next.setAttribute("aria-pressed", String(completed));
          window.dispatchEvent(new CustomEvent("lesson-practiced", { detail: { lesson, completed } }));
          if (completed && !panel.querySelector(".next-study")) {
            const link = document.createElement("a"); link.className = "next-study text-link";
            const root = new URL(document.querySelector("script[src*=\"site.js\"]")?.src || "site.js", location.href);
            link.href = new URL("archive.html", root).href; link.textContent = "Choose another story →";
            panel.append(link);
          }
          if (!completed) panel.querySelector(".next-study")?.remove();
        }
      });
      if (!next.parentElement) actions.append(next);
      if (index === 2) {
        const help = actions.querySelector(".lesson-completion-help") || document.createElement("p");
        help.className = "lesson-completion-help";
        help.id = `learning-${lessonIndex}-completion-help`;
        help.textContent = "Click to mark complete; click again to undo. Checkmarks across the site track your completed lessons in this browser.";
        next.setAttribute("aria-describedby", help.id);
        if (help.previousElementSibling !== next) next.after(help);
      }
      if (!actions.parentElement) panel.append(actions);
    });

    // Definitions come from this lesson's own vocabulary, never from remote text.
    const vocabulary = new Map();
    lesson.querySelectorAll(".vocab-term").forEach((term) => {
      const label = term.textContent.replace(/^\s*\d+\.\s*/, "").replace(/\s*\(.*\):?\s*$/, "").trim();
      let definition = "";
      let sibling = term.nextSibling;
      while (sibling && sibling.nodeName !== "BR" && !(sibling.nodeType === 1 && sibling.classList.contains("vocab-term"))) {
        definition += sibling.textContent;
        sibling = sibling.nextSibling;
      }
      const span = term.nextElementSibling?.classList.contains("vocab-definition") ? term.nextElementSibling : null;
      const definitions = { en: span ? span.textContent.trim() : definition.trim() };
      if (span) {
        try {
          const translations = JSON.parse(span.dataset.translations || "{}");
          for (const language of Object.keys(definitionLanguages).filter(value => value !== "en")) {
            if (typeof translations?.[language] === "string" && translations[language].trim()) definitions[language] = translations[language];
          }
        } catch { /* Damaged or missing translations leave the English definition readable. */ }
      }
      if (label && definitions.en) vocabulary.set(label.toLowerCase(), { definitions, span, popups: [] });
    });
    const reading = panels[0].querySelector(".section");
    // The live region exists before any definition is revealed, so a reader
    // hears the result without having to move focus away from the word.
    const wordAnnouncement = document.createElement("span");
    wordAnnouncement.className = "word-announcement";
    wordAnnouncement.setAttribute("role", "status");
    wordAnnouncement.setAttribute("aria-live", "polite");
    wordAnnouncement.setAttribute("aria-atomic", "true");
    let wordCount = 0;
    reading?.querySelectorAll("p strong").forEach((word, index) => {
      const entry = vocabulary.get(word.textContent.trim().toLowerCase());
      if (!entry) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "word-button";
      button.textContent = word.textContent;
      button.setAttribute("aria-expanded", "false");
      const explanation = document.createElement("span");
      explanation.className = "word-definition";
      explanation.id = `word-${lessonIndex}-${index}`;
      explanation.textContent = ` (${entry.definitions.en}) `;
      explanation.lang = "en";
      entry.popups.push(explanation);
      explanation.hidden = true;
      button.setAttribute("aria-controls", explanation.id);
      button.addEventListener("click", () => {
        explanation.hidden = !explanation.hidden;
        button.setAttribute("aria-expanded", String(!explanation.hidden));
        if (explanation.hidden) {
          button.removeAttribute("aria-describedby");
          wordAnnouncement.textContent = "";
        } else {
          button.setAttribute("aria-describedby", explanation.id);
          wordAnnouncement.lang = explanation.lang;
          wordAnnouncement.textContent = explanation.textContent.trim();
        }
      });
      button.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
          explanation.hidden = true;
          button.setAttribute("aria-expanded", "false");
          button.removeAttribute("aria-describedby");
          wordAnnouncement.textContent = "";
        }
      });
      word.replaceWith(button, explanation);
      wordCount += 1;
    });
    if (wordCount) panels[0].append(wordAnnouncement);
    const vocabularyBox = lesson.querySelector(".vocab-box");
    if (vocabularyBox && [...vocabulary.values()].some(entry => entry.span)) {
      vocabularyBox.id = `vocabulary-${lessonIndex}`;
      const controls = lesson.querySelector(".vocabulary-languages") || document.createElement("div");
      controls.className = "vocabulary-languages";
      controls.hidden = false;
      controls.setAttribute("role", "group");
      controls.setAttribute("aria-label", "Definition language");
      const languageButtons = Object.entries(definitionLanguages).map(([language, label]) => {
        const button = controls.querySelector(`[data-definition-language="${language}"]`) || document.createElement("button");
        button.type = "button";
        button.disabled = false;
        button.className = "vocabulary-language";
        button.dataset.definitionLanguage = language;
        button.textContent = label;
        button.setAttribute("aria-controls", vocabularyBox.id);
        if (language === "zh-Hans" || language === "pt-BR") {
          button.title = label;
          button.setAttribute("aria-label", button.title);
        }
        button.addEventListener("click", () => changeDefinitionLanguage(language, true));
        if (!button.parentElement) controls.append(button);
        return button;
      });
      const status = lesson.querySelector(".vocabulary-language-status") || document.createElement("p");
      status.className = "vocabulary-language-status";
      status.hidden = false;
      status.setAttribute("role", "status");
      status.setAttribute("aria-live", "polite");
      status.setAttribute("aria-atomic", "true");
      if (!controls.parentElement) vocabularyBox.before(controls);
      if (!status.parentElement) vocabularyBox.before(status);
      function updateVocabulary(language) {
        // The language status announces this change; discard the prior word's
        // announcement so it cannot contradict the newly translated popup.
        wordAnnouncement.textContent = "";
        let missing = 0;
        for (const entry of vocabulary.values()) {
          const actualLanguage = entry.definitions[language] ? language : "en";
          if (actualLanguage !== language) missing += 1;
          if (entry.span) {
            entry.span.textContent = entry.definitions[actualLanguage];
            entry.span.lang = actualLanguage;
          }
          for (const popup of entry.popups) {
            popup.textContent = ` (${entry.definitions[actualLanguage]}) `;
            popup.lang = actualLanguage;
          }
        }
        languageButtons.forEach(button => button.setAttribute("aria-pressed", String(button.dataset.definitionLanguage === language)));
        const label = definitionLanguages[language];
        status.textContent = missing ? `${label}: ${missing} ${missing === 1 ? "definition is" : "definitions are"} unavailable. English is shown instead.` : `Definitions in ${label}.`;
      }
      vocabularyViews.push(updateVocabulary);
      updateVocabulary(definitionLanguage);
    }
    const hint = panels[0].querySelector("[data-word-hint]");
    if (hint && wordCount) {
      hint.hidden = false;
      reading.before(hint);
    }
    lesson.addEventListener("click", (event) => {
      if (!event.target.closest(".quiz-card button")) return;
      const questions = [...panels[1].querySelectorAll(".quiz-question")];
      const answered = questions.filter((q) => q.querySelector('[aria-pressed="true"]'));
      const correct = answered.filter((q) => q.querySelector('[aria-pressed="true"]')?.dataset.bg === "#e6ffe6");
      const progress = panels[1].querySelector(".practice-progress");
      if (progress) progress.textContent = `${answered.length} of ${questions.length} questions answered · ${correct.length} correct. You can try again.`;
    });
    showStage(0, false);
    lesson.dataset.learningReady = "true";
    lesson.addEventListener("click", () => selectLesson(lesson));
    lesson.addEventListener("focusin", () => selectLesson(lesson));
    lesson.addEventListener("toggle", () => {
      if (lesson.open) selectLesson(lesson);
      else if (activeLesson === lesson) selectLesson(firstAvailableLesson());
    });
  });
  function openLinkedLesson(initial = false) {
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
    const lesson = id ? document.getElementById(id) : null;
    if (lesson?.classList.contains("daily-lesson")) {
      const alreadyOpen = lesson.open;
      lesson.open = true;
      // Parser-time opening lets native fragment navigation place the lesson.
      // A late download must not pull someone back after they start reading.
      if (!initial || !alreadyOpen) lesson.scrollIntoView({ block: "start", behavior: "auto" });
      selectLesson(lesson);
    }
  }
  openLinkedLesson(true);
  if (!activeLesson) selectLesson(firstAvailableLesson());
  if (activeLesson && headerSections) {
    headerSections.hidden = false;
    headerButtons.forEach(button => {
      const index = stages.indexOf(button.dataset.lessonStage);
      if (index < 0) return;
      button.disabled = false;
      button.addEventListener("click", () => {
        const view = lessonViews.get(activeLesson);
        if (!view) return;
        if (activeLesson.tagName === "DETAILS") activeLesson.open = true;
        view.showStage(index, true);
      });
    });
  } else {
    // An empty archive has no lesson section to select.
    headerSections?.remove();
  }
  // Several feed lessons can stay open. Follow the one the student scrolls to,
  // without moving the page or resetting any lesson's selected section.
  let scrollPending = false;
  window.addEventListener("scroll", () => {
    if (scrollPending || !headerSections || lessonViews.size < 2) return;
    scrollPending = true;
    window.requestAnimationFrame(() => {
      scrollPending = false;
      const top = (document.querySelector(".site-masthead")?.getBoundingClientRect().bottom || 0) + 12;
      const visible = [...lessonViews.keys()].filter(lesson => lesson.tagName !== "DETAILS" || lesson.open)
        .map(lesson => ({lesson, rect: lesson.getBoundingClientRect()}))
        .filter(({rect}) => rect.height > 0 && rect.bottom > top && rect.top < window.innerHeight);
      const current = visible.filter(({rect}) => rect.top <= top).at(-1) || visible[0];
      if (current) selectLesson(current.lesson);
    });
  }, {passive: true});
  window.addEventListener("hashchange", () => openLinkedLesson());
})();
