(() => {
  'use strict';
  const blanks = /⎛#([1-6])⎞/g;
  const node = (tag, text, className) => {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    if (className) el.className = className;
    return el;
  };
  function validItems(items) {
    if (!Array.isArray(items) || !items.length || items.length > 5000) return false;
    return items.every((item, index) => {
      if (!Number.isInteger(item?.number) || item.number < 1 || index && item.number <= items[index - 1].number ||
          typeof item.term !== 'string' || !item.term.trim() ||
          !Array.isArray(item.sentences) || item.sentences.length !== 3 || item.sentences.some(s => typeof s !== 'string' || !s.trim()) ||
          !Array.isArray(item.answers) || item.answers.length !== 6 || item.answers.some(s => typeof s !== 'string' || !s.trim()) ||
          !Array.isArray(item.options) || item.options.length !== 6 || item.options.some(s => typeof s !== 'string' || !s.trim())) return false;
      const ids = item.sentences.flatMap(s => [...s.matchAll(blanks)].map(match => match[1])).sort();
      const compare = values => values.map(s => s.toLowerCase()).sort().join('|');
      return ids.join() === '1,2,3,4,5,6' && compare(item.answers) === compare(item.options);
    });
  }
  function exercise(item) {
    const title = node('h4', `Item ${item.number} · “${item.term}”`, 'terms-heading'); title.tabIndex = -1;
    const wordHeading = node('p', 'Words to use', 'terms-label');
    const words = node('ul', '', 'terms-words'); words.setAttribute('aria-label', 'Six words in alphabetical order');
    for (const word of item.options) words.append(node('li', word));
    const hint = node('p', 'Use each word once. If a word is shown twice, use it twice.', 'field-hint');
    const sentences = node('ol', '', 'terms-sentences'); sentences.id = 'terms-sentences-' + item.number; sentences.setAttribute('aria-live', 'polite');
    function showAnswers(revealed) {
      sentences.replaceChildren(); sentences.classList.toggle('is-revealed', revealed);
      for (const sentence of item.sentences) {
        const quote = node('q');
        if (revealed) {
          let offset = 0;
          for (const match of sentence.matchAll(blanks)) {
            quote.append(sentence.slice(offset, match.index), node('span', item.answers[Number(match[1]) - 1], 'terms-answer'));
            offset = match.index + match[0].length;
          }
          quote.append(sentence.slice(offset));
        } else {
          quote.textContent = sentence.replace(blanks, (_, id) => `____ (${id})`);
        }
        const line = node('li'); line.append(quote); sentences.append(line);
      }
    }
    showAnswers(false);
    const reveal = node('label', '', 'terms-reveal');
    const checkbox = node('input'); checkbox.type = 'checkbox'; checkbox.autocomplete = 'off'; checkbox.setAttribute('aria-controls', sentences.id);
    checkbox.addEventListener('change', () => showAnswers(checkbox.checked));
    reveal.append(checkbox, node('span', 'Show answers'));
    const card = node('article', '', 'terms-item');
    card.append(title, wordHeading, words, hint, sentences, reveal);
    return { card, title };
  }
  window.BusinessTerms = {
    exercise, validItems,
    create({ root, api, expired }) {
      const bookmark = window.PracticePosition.create({ api, expired, path: '/api/business-terms/state' });
      let revision = 0, active = false, items = [], position = 0, progress = new Map(), teacher = false, saving = false;
      let listOpen = false, listPage = 0, hideFinished = false, preferenceRevision = 0;
      let questionView = false, questionsPending = false;
      function clear() {
        bookmark.clear();
        revision++; active = false; items = []; position = 0; progress.clear(); saving = false; listOpen = false; listPage = 0; hideFinished = false; preferenceRevision = 0;
        root.replaceChildren(); root.hidden = true; root.removeAttribute('aria-busy');
        questionView = false; questionsPending = false;
      }
      function render(focus = false, message = '', remember = true) {
        const visible = items.map((item, index) => !hideFinished || !progress.get(item.number)?.finished ? index : -1).filter(index => index !== -1);
        if (!visible.includes(position)) position = visible.find(index => index > position) ?? visible.at(-1) ?? 0;
        const visiblePosition = visible.indexOf(position);
        const filter = node('label', '', 'practice-filter');
        const checkbox = node('input'); checkbox.type = 'checkbox'; checkbox.id = 'terms-hide-finished'; checkbox.checked = hideFinished; checkbox.autocomplete = 'off';
        checkbox.addEventListener('change', () => saveFilter(checkbox.checked));
        filter.append(checkbox, node('span', 'Hide finished items'));
        const filterStatus = node('p', message, 'field-hint'); filterStatus.setAttribute('role', 'status');
        async function saveFilter(value) {
          checkbox.checked = hideFinished;
          if (saving) return;
          if (teacher) {
            hideFinished = value;
            render();
            root.querySelector('#terms-hide-finished').focus();
            return;
          }
          const current = revision;
          const controls = [...root.querySelectorAll('button, input, select')].map(el => [el, el.disabled]);
          let refresh = false, feedback = '';
          saving = true;
          for (const [el] of controls) el.disabled = true;
          filterStatus.textContent = 'Saving your choice…';
          try {
            const data = await api('/api/business-terms/state', { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ field: 'hideFinished', value, revision: preferenceRevision }) });
            if (current !== revision) return;
            if (!data.preferences) throw new Error('Missing saved preference');
            readPreferences(data.preferences); refresh = true; feedback = 'Your choice is saved.';
          } catch (error) {
            if (current !== revision || expired(error)) return;
            if (error.status === 409) {
              try {
                const data = await api('/api/business-terms/state');
                if (current !== revision) return;
                readProgress(data); refresh = true; feedback = 'Your choice changed on another page. Your saved choice is shown.';
              } catch (reloadError) {
                if (current !== revision || expired(reloadError)) return;
                filterStatus.textContent = 'Your choice could not reload. Leave this activity and open it again.';
                return;
              }
            } else filterStatus.textContent = 'Your choice could not be saved. Please try again.';
          } finally {
            if (current === revision) {
              saving = false;
              for (const [el, disabled] of controls) el.disabled = disabled;
              if (refresh) { render(false, feedback); root.querySelector('#terms-hide-finished').focus(); }
            }
          }
        }

        const item = items[position];
        const intro = node('p', `${items.length.toLocaleString('en')} exercises. Later questions are harder. Start with an easy item and move on when you are ready.`, 'field-hint');
        const questions = node('details', '', 'terms-questions'); questions.open = listOpen;
        questions.addEventListener('toggle', () => { listOpen = questions.open; });
        const summary = node('summary'), list = node('div'); questions.append(summary, list);
        function updateList() {
          const selected = items.filter(entry => progress.get(entry.number)?.question);
          summary.textContent = 'Questions list (' + selected.length + ')'; list.replaceChildren();
          if (!selected.length) { list.append(node('p', 'No questions yet. Use “Questions” on an item to add it here.', 'field-hint')); return; }
          listPage = Math.min(listPage, Math.floor((selected.length - 1) / 20));
          list.append(node('p', 'Open an item to talk about it with your teacher. After you talk, click “Saved to Questions” to remove it.', 'field-hint'));
          const entries = node('ul', '', 'terms-question-links');
          for (const entry of selected.slice(listPage * 20, (listPage + 1) * 20)) {
            const row = node('li'), link = node('button', `Item ${entry.number} · “${entry.term}”` + (progress.get(entry.number)?.finished ? ' · Finished' : ''), 'secondary-button');
            link.type = 'button'; link.disabled = saving;
            link.addEventListener('click', () => {
              const showAll = hideFinished && progress.get(entry.number)?.finished;
              if (showAll) hideFinished = false;
              position = items.findIndex(i => i.number === entry.number); listOpen = false;
              render(true, showAll ? 'Showing all items so you can view this question.' : '');
            });
            row.append(link); entries.append(row);
          }
          list.append(entries);
          if (selected.length > 20) {
            const paging = node('div', '', 'terms-controls');
            const back = node('button', 'Previous questions', 'secondary-button'), forward = node('button', 'More questions', 'secondary-button');
            back.type = forward.type = 'button'; back.disabled = saving || listPage === 0; forward.disabled = saving || (listPage + 1) * 20 >= selected.length;
            back.addEventListener('click', () => { listPage--; updateList(); }); forward.addEventListener('click', () => { listPage++; updateList(); });
            paging.append(back, node('span', `Page ${listPage + 1} of ${Math.ceil(selected.length / 20)}`), forward); list.append(paging);
          }
        }
        updateList();
        if (!visible.length) {
          const empty = node('p', 'All items are finished. Uncheck “Hide finished items” to see them again.', 'practice-empty'); empty.tabIndex = -1;
          root.replaceChildren(bookmark.summary, intro, filter, filterStatus, bookmark.notice, questions, empty);
          if (focus) empty.focus();
          return;
        }
        const jump = node('form', '', 'terms-jump');
        const label = node('label', 'Go to item'); label.htmlFor = 'terms-number';
        const number = node('input'); number.id = 'terms-number'; number.type = 'number'; number.inputMode = 'numeric';
        number.min = '1'; number.max = String(items.at(-1).number); number.step = '1'; number.required = true;
        number.value = String(item.number); number.autocomplete = 'off'; number.setAttribute('aria-describedby', 'terms-jump-status');
        const go = node('button', 'Go', 'secondary-button'); go.type = 'submit';
        const status = node('p', '', 'field-hint'); status.id = 'terms-jump-status'; status.setAttribute('role', 'status');
        jump.append(label, number, go);
        jump.addEventListener('submit', event => {
          event.preventDefault();
          const next = items.findIndex(entry => entry.number === Number(number.value));
          if (next === -1) { status.textContent = 'This item is not available. Try another number.'; return; }
          const showAll = hideFinished && progress.get(items[next].number)?.finished;
          if (showAll) hideFinished = false;
          position = next; render(true, showAll ? 'Showing all items so you can view this item.' : '');
        });
        const { card, title } = exercise(item);
        const actions = node('div', '', 'terms-actions');
        const finished = node('button', 'Finish', 'secondary-button'); finished.type = 'button';
        const question = node('button', 'Questions', 'secondary-button question-button'); question.type = 'button';
        const saved = node('p', '', 'field-hint'); saved.setAttribute('role', 'status'); saved.id = 'terms-save-status';
        const help = node('p', teacher ? 'Teacher practice: try Finish and Questions here. Your test choices reset when you leave this activity. The student’s saved work stays unchanged.' : 'Choose “Finish” when you are done. Choose “Questions” to ask your teacher about this item. Click a button again to undo it. These choices are saved.', 'field-hint');
        function updateStatus() {
          const entry = progress.get(item.number);
          card.classList.toggle('is-finished', Boolean(entry?.finished));
          finished.textContent = entry?.finished ? 'Finished' : 'Finish';
          question.textContent = entry?.question ? 'Saved to Questions' : 'Questions';
          finished.setAttribute('aria-pressed', String(Boolean(entry?.finished)));
          question.setAttribute('aria-pressed', String(Boolean(entry?.question)));
          finished.disabled = question.disabled = saving;
          saved.textContent = [entry?.finished ? 'Marked as finished.' : '', entry?.question ? 'In your Questions list.' : ''].filter(Boolean).join(' ');
          updateList();
        }
        async function save(field) {
          if (saving || !active) return;
          const current = revision, entry = progress.get(item.number);
          if (teacher) {
            progress.set(item.number, { ...entry, [field]: !entry?.[field] });
            updateStatus();
            saved.textContent = 'Teacher practice only. This change is not saved.';
            if (hideFinished && field === 'finished') render(true, saved.textContent, false);
            return;
          }
          const body = { number: item.number, field, value: !entry?.[field], revision: entry?.revision || 0 };
          let refreshFiltered = false, filterMessage = '';
          saving = true;
          const controls = [...root.querySelectorAll('button, input[type=number], #terms-hide-finished')].map(el => [el, el.disabled]);
          for (const [el] of controls) el.disabled = true;
          saved.textContent = 'Saving…';
          try {
            const data = await api('/api/business-terms/state', { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
            if (current !== revision) return;
            progress.set(item.number, data.entry); updateStatus();
            refreshFiltered = field === 'finished'; filterMessage = 'Item ' + item.number + ' is finished.';
          } catch (error) {
            if (current !== revision || expired(error)) return;
            if (error.status === 409) {
              try {
                const data = await api('/api/business-terms/state');
                if (current !== revision) return;
                readProgress(data); updateStatus(); refreshFiltered = true; filterMessage = 'Your saved choices have changed. The list is now up to date.';
              } catch (reloadError) {
                if (current !== revision || expired(reloadError)) return;
                saved.textContent = 'Your choices could not reload. Leave this activity and open it again.';
                return;
              }
            }
            saved.textContent = error.status === 409 ? error.message : 'Your change could not be saved. Please try again.';
          } finally {
            if (current === revision) {
              saving = false;
              for (const [el, disabled] of controls) el.disabled = disabled;
              finished.disabled = question.disabled = false;
              updateList();
              if (hideFinished && refreshFiltered) render(true, filterMessage);
            }
          }
        }
        finished.addEventListener('click', () => save('finished')); question.addEventListener('click', () => save('question'));
        const ai = window.PracticePrompt.create({
          label: ' for item ' + item.number,
          prompt: window.PracticePrompt.text('Business terms exercise: “' + item.term + '”\nSentences:\n' +
            item.sentences.map((sentence, index) => (index + 1) + '. “' + sentence.replace(blanks, (_, id) => `____ (${id})`) + '”').join('\n') +
            '\nChoices (use each once, including repeated choices):\n' + item.options.map(option => '• “' + option + '”').join('\n') +
            '\nAnswer key by blank number:\n' + item.answers.map((answer, index) => (index + 1) + ': “' + answer + '”').join('\n'),
            'Show the three completed sentences. Explain why each term fits its numbered blank. Explain the meaning of useful words and phrases in these sentences.'),
        });
        actions.append(finished, question, ai.controls); card.append(actions, ai.status, help, saved); updateStatus();
        const controls = node('div', '', 'terms-controls');
        const previous = node('button', 'Previous', 'secondary-button'); previous.type = 'button'; previous.disabled = visiblePosition === 0;
        const next = node('button', 'Next', 'secondary-button'); next.type = 'button'; next.disabled = visiblePosition === visible.length - 1;
        previous.addEventListener('click', () => { if (visiblePosition > 0) { position = visible[visiblePosition - 1]; render(true); } });
        next.addEventListener('click', () => { if (visiblePosition < visible.length - 1) { position = visible[visiblePosition + 1]; render(true); } });
        controls.append(previous, next);
        root.replaceChildren(bookmark.summary, intro, filter, filterStatus, bookmark.notice, questions, jump, status, card, controls);
        if (remember) bookmark.remember(item.number);
        if (focus) { title.focus(); title.scrollIntoView?.({ block: 'start' }); }
      }
      function readPreferences(preferences = { hideFinished: false, revision: 0 }) {
        if (typeof preferences?.hideFinished !== 'boolean' || !Number.isSafeInteger(preferences.revision) || preferences.revision < 0) throw new Error('Invalid saved preference');
        hideFinished = preferences.hideFinished; preferenceRevision = preferences.revision;
      }
      function readProgress(data) {
        if (!Array.isArray(data.entries) || data.entries.some(entry => !Number.isInteger(entry.number) || typeof entry.finished !== 'boolean' || typeof entry.question !== 'boolean' || !Number.isSafeInteger(entry.revision) || entry.revision < 0)) throw new Error('Invalid saved choices');
        progress = new Map(data.entries.map(entry => [entry.number, entry]));
        readPreferences(data.preferences);
      }
      function focusQuestions() {
        const list = root.querySelector('.terms-questions');
        if (!questionsPending || !list) return;
        questionsPending = false; listOpen = true; list.open = true;
        const heading = list.querySelector('summary'); heading.focus(); heading.scrollIntoView?.({ block: 'start' });
      }
      async function open(teacherView = false, showQuestions = false) {
        if (showQuestions && !questionView) { questionsPending = true; listOpen = true; }
        questionView = showQuestions;
        if (active) { focusQuestions(); return; }
        active = true; teacher = teacherView; const current = ++revision;
        root.hidden = false; root.setAttribute('aria-busy', 'true');
        const loading = node('p', 'Loading business terms…'); loading.setAttribute('role', 'status'); root.replaceChildren(loading);
        try {
          await bookmark.settled();
          if (current !== revision) return;
          const [data, state] = await Promise.all([api('/api/business-terms'), api('/api/business-terms/state')]);
          if (current !== revision) return;
          if (!validItems(data.items)) throw new Error('Incomplete practice content');
          readProgress(state); items = data.items;
          const number = bookmark.read(state.position, !teacher);
          position = number === null ? 0 : items.findIndex(item => item.number >= number);
          if (position === -1) position = items.length - 1;
          root.removeAttribute('aria-busy'); render(false, '', false);
          focusQuestions();
        } catch (error) {
          if (current !== revision || expired(error)) return;
          root.removeAttribute('aria-busy');
          const message = node('p', 'Business terms could not load. Please try again.'); message.setAttribute('role', 'alert');
          const retry = node('button', 'Try again', 'secondary-button'); retry.type = 'button';
          retry.addEventListener('click', () => { active = false; open(teacher, questionView); }); root.replaceChildren(message, retry);
        }
      }
      return { open, clear };
    },
  };
})();
