/* Security Inform — front-end */
(function () {
  'use strict';

  var DATA_ROOT = './data/';
  var SEVERITY_LABELS = { urgent: '긴급', high: '높음', medium: '보통' };
  var SEVERITY_ORDER = { urgent: 0, high: 1, medium: 2 };
  var SOURCE_CLASS = { 'KISA': 'kisa', 'CISA KEV': 'cisa', 'NVD': 'nvd' };
  var WEEKDAYS = ['일요일', '월요일', '화요일', '수요일', '목요일', '금요일', '토요일'];

  var state = {
    dates: [],
    items: [],
    byId: {},
    query: '',
    severity: 'all',
    source: 'all',
    activeId: null,
    lastFocused: null
  };

  var el = {
    html: document.documentElement,
    themeToggle: document.getElementById('theme-toggle'),
    search: document.getElementById('search'),
    searchClear: document.getElementById('search-clear'),
    severityChips: document.getElementById('severity-chips'),
    sourceChips: document.getElementById('source-chips'),
    resultCount: document.getElementById('result-count'),
    resetFilters: document.getElementById('reset-filters'),
    feed: document.getElementById('feed'),
    loading: document.getElementById('loading'),
    empty: document.getElementById('empty'),
    error: document.getElementById('error'),
    errorDetail: document.getElementById('error-detail'),
    emptyReset: document.getElementById('empty-reset'),
    statTotal: document.getElementById('stat-total'),
    statUrgent: document.getElementById('stat-urgent'),
    statHigh: document.getElementById('stat-high'),
    statDays: document.getElementById('stat-days'),
    statLatest: document.getElementById('stat-latest'),
    modal: document.getElementById('modal'),
    modalPanel: document.querySelector('.modal-panel'),
    modalBadges: document.getElementById('modal-badges'),
    modalTitle: document.getElementById('modal-title'),
    modalMeta: document.getElementById('modal-meta'),
    modalSections: document.getElementById('modal-sections'),
    modalClose: document.getElementById('modal-close')
  };

  /* ---------- helpers ---------- */

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function safeUrl(url) {
    try {
      var u = new URL(String(url), window.location.href);
      if (u.protocol === 'http:' || u.protocol === 'https:') return u.href;
    } catch (e) {}
    return '';
  }

  function sevKey(sev) {
    var s = String(sev || '').toLowerCase();
    return SEVERITY_LABELS[s] ? s : 'medium';
  }

  function sourceClass(src) {
    return SOURCE_CLASS[src] || 'nvd';
  }

  function formatDateParts(dateStr) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr || '');
    if (!m) return { long: dateStr || '', weekday: '', short: dateStr || '' };
    var d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
    return {
      long: m[1] + '년 ' + (+m[2]) + '월 ' + (+m[3]) + '일',
      weekday: WEEKDAYS[d.getUTCDay()],
      short: m[2] + '.' + m[3]
    };
  }

  function badgeSeverity(sev) {
    var key = sevKey(sev);
    return '<span class="badge badge-' + key + '"><span class="badge-dot" aria-hidden="true"></span>' +
      esc(SEVERITY_LABELS[key]) + '</span>';
  }

  function badgeSource(src) {
    var cls = sourceClass(src);
    return '<span class="badge badge-' + cls + '">' + esc(src || '출처 미상') + '</span>';
  }

  function norm(val) {
    return String(val == null ? '' : val).toLowerCase();
  }

  function itemMatches(item) {
    if (state.severity !== 'all' && sevKey(item.severity) !== state.severity) return false;
    if (state.source !== 'all' && item.source !== state.source) return false;
    var q = state.query.trim().toLowerCase();
    if (!q) return true;
    var tokens = q.split(/\s+/).filter(Boolean);
    var hay = [item.title, item.cve, item.product, item.summary].map(norm).join(' \n ');
    return tokens.every(function (t) { return hay.indexOf(t) !== -1; });
  }

  /* ---------- data loading ---------- */

  function loadData() {
    return fetch(DATA_ROOT + 'index.json', { cache: 'no-cache' })
      .then(function (res) {
        if (!res.ok) throw new Error('index.json HTTP ' + res.status);
        return res.json();
      })
      .then(function (dates) {
        if (!Array.isArray(dates)) throw new Error('index.json 형식 오류');
        state.dates = dates.filter(function (d) { return typeof d === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d); });
        return Promise.all(state.dates.map(function (date) {
          return fetch(DATA_ROOT + encodeURIComponent(date) + '.json', { cache: 'no-cache' })
            .then(function (res) {
              if (!res.ok) throw new Error(date + '.json HTTP ' + res.status);
              return res.json();
            })
            .then(function (items) {
              if (!Array.isArray(items)) throw new Error(date + '.json 형식 오류');
              return items.map(function (it) {
                return Object.assign({}, it, { date: it.date || date });
              });
            });
        }));
      })
      .then(function (groups) {
        var all = [];
        groups.forEach(function (g) { all = all.concat(g); });
        state.items = all;
        state.byId = {};
        all.forEach(function (it) { if (it && it.id) state.byId[it.id] = it; });
        renderStats();
        render();
        openFromHash();
      });
  }

  /* ---------- stats ---------- */

  function renderStats() {
    var total = state.items.length;
    var urgent = 0;
    var high = 0;
    state.items.forEach(function (it) {
      var s = sevKey(it.severity);
      if (s === 'urgent') urgent++;
      else if (s === 'high') high++;
    });
    el.statTotal.textContent = total + '건';
    el.statUrgent.textContent = urgent + '건';
    el.statHigh.textContent = high + '건';
    el.statDays.textContent = state.dates.length + '일';
    var latest = state.dates[0] || '';
    el.statLatest.textContent = latest ? latest.replace(/-/g, '.') : '—';
  }

  /* ---------- rendering ---------- */

  function cardHtml(item) {
    var sev = sevKey(item.severity);
    var parts = formatDateParts(item.date);
    var cve = item.cve ? '<div><span class="cve-chip" title="' + esc(item.cve) + '">' + esc(item.cve) + '</span></div>' : '';
    var action = item.action ? (
      '<div class="card-foot">' +
        '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
          '<path d="M12 3 5 6v5.2c0 4.3 3 7.5 7 8.8 4-1.3 7-4.5 7-8.8V6l-7-3Z"/>' +
          '<path d="m9.2 12.1 2 2 3.8-4"/>' +
        '</svg>' +
        '<span class="card-foot-text">' + esc(item.action) + '</span>' +
        '<span class="card-more">자세히 →</span>' +
      '</div>'
    ) : '<div class="card-foot"><span class="card-more" style="margin-left:auto">자세히 →</span></div>';

    return (
      '<article class="card" role="button" tabindex="0" data-id="' + esc(item.id) + '" data-severity="' + sev + '" aria-label="' + esc(item.title) + ' 자세히 보기">' +
        '<div class="card-top">' +
          badgeSeverity(item.severity) +
          badgeSource(item.source) +
          '<span class="card-date">' + esc(parts.short) + '</span>' +
        '</div>' +
        '<h3 class="card-title">' + esc(item.title) + '</h3>' +
        (item.product ? '<p class="card-product">' + esc(item.product) + '</p>' : '') +
        cve +
        '<p class="card-summary">' + esc(item.summary) + '</p>' +
        action +
      '</article>'
    );
  }

  function render() {
    var groups = {};
    state.items.forEach(function (it) {
      if (!itemMatches(it)) return;
      var key = it.date || '기타';
      if (!groups[key]) groups[key] = [];
      groups[key].push(it);
    });

    // keep reverse-chronological date order from index.json, plus any stray dates
    var orderedDates = state.dates.slice();
    Object.keys(groups).forEach(function (d) {
      if (orderedDates.indexOf(d) === -1) orderedDates.push(d);
    });

    var html = [];
    var shown = 0;
    orderedDates.forEach(function (date) {
      var list = groups[date];
      if (!list || !list.length) return;
      shown += list.length;
      var parts = formatDateParts(date);
      html.push(
        '<section class="day-group" aria-label="' + esc(parts.long) + '">' +
          '<div class="day-header">' +
            '<h2 class="day-date">' + esc(parts.long) + '</h2>' +
            '<span class="day-weekday">' + esc(parts.weekday) + '</span>' +
            '<span class="day-line" aria-hidden="true"></span>' +
            '<span class="day-count">' + list.length + '건</span>' +
          '</div>' +
          '<div class="cards">' + list.map(cardHtml).join('') + '</div>' +
        '</section>'
      );
    });

    // remove old groups, keep state boxes
    Array.prototype.slice.call(el.feed.querySelectorAll('.day-group')).forEach(function (n) { n.remove(); });

    el.loading.hidden = true;
    el.error.hidden = true;

    if (!shown) {
      el.empty.hidden = false;
    } else {
      el.empty.hidden = true;
      el.feed.insertAdjacentHTML('beforeend', html.join(''));
    }

    var total = state.items.length;
    el.resultCount.textContent = shown === total && !hasActiveFilter()
      ? '전체 ' + total + '건'
      : shown + '건 표시 · 전체 ' + total + '건';

    el.resetFilters.hidden = !hasActiveFilter();
    el.searchClear.hidden = state.query.length === 0;
  }

  function hasActiveFilter() {
    return state.query.trim() !== '' || state.severity !== 'all' || state.source !== 'all';
  }

  /* ---------- modal ---------- */

  var ICONS = {
    summary: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 4.5h14v15H5z"/><path d="M8.5 9h7M8.5 12.5h7M8.5 16h4"/></svg>',
    cause: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 2.8v2.6M12 18.6v2.6M2.8 12h2.6M18.6 12h2.6M5.5 5.5l1.8 1.8M16.7 16.7l1.8 1.8M5.5 18.5l1.8-1.8M16.7 7.3l1.8-1.8"/></svg>',
    example: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 7.5 4.5 4.5L5 16.5M12 16.5h7"/></svg>',
    fix: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.5 6.2a4.2 4.2 0 0 0-5.6 5.1L4 16.2V20h3.8l4.9-4.9a4.2 4.2 0 0 0 5.1-5.6l-2.6 2.6-2.4-.5-.5-2.4 2.2-3Z"/></svg>',
    action: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3 5 6v5.2c0 4.3 3 7.5 7 8.8 4-1.3 7-4.5 7-8.8V6l-7-3Z"/><path d="m9.2 12.1 2 2 3.8-4"/></svg>',
    link: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10"/></svg>'
  };

  function sectionHtml(icon, title, text, extraClass) {
    if (!text) return '';
    return (
      '<section class="detail-section' + (extraClass ? ' ' + extraClass : '') + '">' +
        '<h3>' + icon + '<span>' + esc(title) + '</span></h3>' +
        '<p>' + esc(text) + '</p>' +
      '</section>'
    );
  }

  function openModal(id) {
    var item = state.byId[id];
    if (!item) return;
    state.activeId = id;
    if (!el.modal.hidden && state.lastFocused) {
      // already open; keep original focus target
    } else {
      state.lastFocused = document.activeElement;
    }

    var parts = formatDateParts(item.date);
    el.modalBadges.innerHTML = badgeSeverity(item.severity) + badgeSource(item.source);
    el.modalTitle.textContent = item.title || '(제목 없음)';

    var meta = [];
    if (item.product) {
      meta.push('<div class="meta-item meta-wide"><dt class="meta-label">영향 제품</dt><dd class="meta-value">' + esc(item.product) + '</dd></div>');
    }
    if (item.cve) {
      meta.push('<div class="meta-item meta-wide"><dt class="meta-label">CVE · 공지 번호</dt><dd class="meta-value mono">' + esc(item.cve) + '</dd></div>');
    }
    meta.push('<div class="meta-item"><dt class="meta-label">출처</dt><dd class="meta-value">' + esc(item.source || '—') + '</dd></div>');
    meta.push('<div class="meta-item"><dt class="meta-label">브리핑 날짜</dt><dd class="meta-value">' + esc(parts.long + (parts.weekday ? ' (' + parts.weekday + ')' : '')) + '</dd></div>');
    el.modalMeta.innerHTML = meta.join('');

    var sections = [];
    sections.push(sectionHtml(ICONS.summary, '요약', item.summary));
    sections.push(sectionHtml(ICONS.cause, '발생 원리 · 이유', item.cause));
    sections.push(sectionHtml(ICONS.example, '악용 예시', item.example));
    sections.push(sectionHtml(ICONS.fix, '해결 방법', item.fix));
    sections.push(sectionHtml(ICONS.action, '권고 조치', item.action, 'section-action'));

    var url = safeUrl(item.url);
    if (url) {
      sections.push(
        '<section class="detail-section">' +
          '<h3>' + ICONS.link + '<span>원문 출처</span></h3>' +
          '<div class="section-source">' +
            '<p>' + esc(url) + '</p>' +
            '<a class="source-link" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">원문 보기 ' +
              '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17 17 7M9 7h8v8"/></svg>' +
            '</a>' +
          '</div>' +
        '</section>'
      );
    }
    el.modalSections.innerHTML = sections.join('');

    el.modal.hidden = false;
    document.body.classList.add('modal-open');
    el.modalPanel.scrollTop = 0;
    var body = el.modalPanel.querySelector('.modal-body');
    if (body) body.scrollTop = 0;
    el.modalClose.focus({ preventScroll: true });

    try {
      history.replaceState(null, '', '#v=' + encodeURIComponent(id));
    } catch (e) {}
  }

  function closeModal() {
    if (el.modal.hidden) return;
    el.modal.hidden = true;
    state.activeId = null;
    document.body.classList.remove('modal-open');
    if (state.lastFocused && typeof state.lastFocused.focus === 'function') {
      state.lastFocused.focus({ preventScroll: true });
    }
    state.lastFocused = null;
    try {
      history.replaceState(null, '', window.location.pathname + window.location.search);
    } catch (e) {}
  }

  function openFromHash() {
    var m = /[#&]v=([^&]+)/.exec(window.location.hash || '');
    if (!m) return;
    var id;
    try { id = decodeURIComponent(m[1]); } catch (e) { return; }
    if (id && state.byId[id]) openModal(id);
  }

  /* ---------- theme ---------- */

  function initTheme() {
    var current = el.html.getAttribute('data-theme') || 'dark';
    updateThemeColor(current);
    el.themeToggle.addEventListener('click', function () {
      var next = el.html.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      el.html.setAttribute('data-theme', next);
      updateThemeColor(next);
      try { localStorage.setItem('si-theme', next); } catch (e) {}
    });
  }

  function updateThemeColor(theme) {
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', theme === 'light' ? '#f4f7fb' : '#070b12');
  }

  /* ---------- events ---------- */

  function setChips(container, attr, value) {
    Array.prototype.slice.call(container.querySelectorAll('.chip')).forEach(function (c) {
      var active = c.getAttribute(attr) === value;
      c.classList.toggle('is-active', active);
      c.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }

  function resetAll() {
    state.query = '';
    state.severity = 'all';
    state.source = 'all';
    el.search.value = '';
    setChips(el.severityChips, 'data-severity', 'all');
    setChips(el.sourceChips, 'data-source', 'all');
    render();
  }

  function bindEvents() {
    var searchTimer = null;
    el.search.addEventListener('input', function () {
      clearTimeout(searchTimer);
      var val = el.search.value;
      searchTimer = setTimeout(function () {
        state.query = val;
        render();
      }, 80);
    });

    el.searchClear.addEventListener('click', function () {
      el.search.value = '';
      state.query = '';
      render();
      el.search.focus();
    });

    el.severityChips.addEventListener('click', function (e) {
      var chip = e.target.closest('.chip');
      if (!chip) return;
      state.severity = chip.getAttribute('data-severity');
      setChips(el.severityChips, 'data-severity', state.severity);
      render();
    });

    el.sourceChips.addEventListener('click', function (e) {
      var chip = e.target.closest('.chip');
      if (!chip) return;
      state.source = chip.getAttribute('data-source');
      setChips(el.sourceChips, 'data-source', state.source);
      render();
    });

    el.resetFilters.addEventListener('click', resetAll);
    el.emptyReset.addEventListener('click', resetAll);

    el.feed.addEventListener('click', function (e) {
      var card = e.target.closest('.card');
      if (card && card.dataset.id) openModal(card.dataset.id);
    });

    el.feed.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      var card = e.target.closest('.card');
      if (!card || !card.dataset.id) return;
      e.preventDefault();
      openModal(card.dataset.id);
    });

    el.modalClose.addEventListener('click', closeModal);
    el.modal.addEventListener('click', function (e) {
      if (e.target && e.target.getAttribute && e.target.getAttribute('data-close') === 'true') closeModal();
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !el.modal.hidden) {
        closeModal();
        return;
      }
      if (e.key === '/' && el.modal.hidden) {
        var tag = (document.activeElement && document.activeElement.tagName) || '';
        if (tag !== 'INPUT' && tag !== 'TEXTAREA') {
          e.preventDefault();
          el.search.focus();
          el.search.select();
        }
      }
    });

    window.addEventListener('hashchange', function () {
      if (el.modal.hidden) openFromHash();
    });
  }

  /* ---------- boot ---------- */

  function showError(err) {
    el.loading.hidden = true;
    el.error.hidden = false;
    el.empty.hidden = true;
    el.resultCount.textContent = '불러오기 실패';
    el.errorDetail.textContent = (err && err.message ? err.message : '알 수 없는 오류') + ' — 잠시 후 페이지를 새로고침해 주세요.';
  }

  initTheme();
  bindEvents();
  loadData().catch(showError);
})();
