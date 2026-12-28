/* Security Inform — front-end */
(function () {
  'use strict';

  var DATA_ROOT = './data/';
  var SEVERITY_LABELS = { urgent: '긴급', high: '높음', medium: '보통' };
  var SOURCE_CLASS = { 'KISA': 'kisa', 'CISA KEV': 'cisa', 'NVD': 'nvd' };
  var WEEKDAYS = ['일요일', '월요일', '화요일', '수요일', '목요일', '금요일', '토요일'];
  var PER_PAGE = 3;                 // date groups per page
  var DESKTOP_MQ = '(min-width: 960px)';

  var TABS = ['briefing', 'types', 'cases'];
  var SOC_CATS = ['FW', 'WEB', 'VPN', 'MALWARE', 'DLP'];
  var PRIO_TONE = {
    '선차단 후분석': 'urgent',
    '신속 분석 후차단': 'high',
    '정상 여부 판단': 'medium',
    '정책 기반 대응': 'cisa',
    '추가 조치 불필요': 'kisa'
  };
  var RESULT_TONE = {
    '차단 완료': 'kisa',
    '기차단': 'nvd',
    '차단 우선 검토': 'high',
    '분석 중': 'cisa',
    '정상 처리': 'plain'
  };
  var VERDICT_TONE = {
    '정탐': 'urgent',
    '오탐': 'kisa',
    '미확정': 'muted'
  };
  var RESULT_ORDER = ['분석 중', '차단 우선 검토', '기차단', '차단 완료', '정상 처리'];
  var TITLES = {
    briefing: 'Security Inform — 신규 보안 취약점 브리핑',
    types: '오펜스 유형 — Security Inform',
    cases: '실무 분석 사례 — Security Inform'
  };

  var state = {
    dates: [],
    items: [],
    byId: {},
    query: '',
    severity: 'all',
    source: 'all',
    selectedDate: null,
    selectedMonth: null,
    expanded: {},                   // month key -> boolean (user toggles)
    page: 1,
    drawerOpen: false,
    activeId: null,
    lastFocused: null,
    /* SOC views */
    tab: 'briefing',
    types: [],
    cases: [],
    typeById: {},
    caseById: {},
    socLoading: true,
    socError: null,
    typeQuery: '',
    typeCategory: 'all',
    caseQuery: '',
    caseCategory: 'all',
    caseResult: 'all',
    modalKind: null               // 'v' | 'type' | 'case'
  };

  var el = {
    html: document.documentElement,
    themeToggle: document.getElementById('theme-toggle'),
    tocTrigger: document.getElementById('toc-trigger'),
    sidebar: document.getElementById('archive-panel'),
    sidebarClose: document.getElementById('sidebar-close'),
    sidebarNav: document.getElementById('archive-nav'),
    sidebarBackdrop: document.getElementById('sidebar-backdrop'),
    search: document.getElementById('search'),
    searchClear: document.getElementById('search-clear'),
    severityChips: document.getElementById('severity-chips'),
    sourceChips: document.getElementById('source-chips'),
    resultCount: document.getElementById('result-count'),
    resetFilters: document.getElementById('reset-filters'),
    toolbar: document.querySelector('.toolbar'),
    contentTop: document.getElementById('content-top'),
    viewBar: document.getElementById('view-bar'),
    viewChipText: document.getElementById('view-chip-text'),
    viewReset: document.getElementById('view-reset'),
    feed: document.getElementById('feed'),
    loading: document.getElementById('loading'),
    empty: document.getElementById('empty'),
    error: document.getElementById('error'),
    errorDetail: document.getElementById('error-detail'),
    emptyReset: document.getElementById('empty-reset'),
    pagination: document.getElementById('pagination'),
    pagePrev: document.getElementById('page-prev'),
    pageNext: document.getElementById('page-next'),
    pageNumbers: document.getElementById('page-numbers'),
    pageSummary: document.getElementById('page-summary'),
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
    modalClose: document.getElementById('modal-close'),
    /* tabs + SOC views */
    tabbar: document.querySelector('.tabbar'),
    tabBriefing: document.getElementById('tab-briefing'),
    tabTypes: document.getElementById('tab-types'),
    tabCases: document.getElementById('tab-cases'),
    tabCountBriefing: document.getElementById('tab-count-briefing'),
    tabCountTypes: document.getElementById('tab-count-types'),
    tabCountCases: document.getElementById('tab-count-cases'),
    viewBriefing: document.getElementById('view-briefing'),
    viewTypes: document.getElementById('view-types'),
    viewCases: document.getElementById('view-cases'),
    typeSearch: document.getElementById('type-search'),
    typeSearchClear: document.getElementById('type-search-clear'),
    typeChips: document.getElementById('type-chips'),
    typeResultCount: document.getElementById('type-result-count'),
    typeReset: document.getElementById('type-reset'),
    typesFeed: document.getElementById('types-feed'),
    caseSearch: document.getElementById('case-search'),
    caseSearchClear: document.getElementById('case-search-clear'),
    caseChips: document.getElementById('case-chips'),
    caseResultChips: document.getElementById('case-result-chips'),
    caseResultCount: document.getElementById('case-result-count'),
    caseReset: document.getElementById('case-reset'),
    casesFeed: document.getElementById('cases-feed'),
    statTypeTotal: document.getElementById('stat-type-total'),
    statTypeCases: document.getElementById('stat-type-cases'),
    statTypeCats: document.getElementById('stat-type-cats'),
    statTypeLatest: document.getElementById('stat-type-latest'),
    statCaseTotal: document.getElementById('stat-case-total'),
    statCaseAnalyzing: document.getElementById('stat-case-analyzing'),
    statCaseReview: document.getElementById('stat-case-review'),
    statCaseBlocked: document.getElementById('stat-case-blocked')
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
    if (!m) return { long: dateStr || '', weekday: '', short: dateStr || '', weekdayShort: '' };
    var d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
    var wd = WEEKDAYS[d.getUTCDay()];
    return {
      long: m[1] + '년 ' + (+m[2]) + '월 ' + (+m[3]) + '일',
      weekday: wd,
      weekdayShort: wd.charAt(0),
      short: m[2] + '.' + m[3]
    };
  }

  function monthKeyOf(dateStr) {
    var m = /^(\d{4}-\d{2})/.exec(dateStr || '');
    return m ? m[1] : '';
  }

  function monthLabelOf(key) {
    var m = /^(\d{4})-(\d{2})$/.exec(key || '');
    if (!m) return key || '';
    return m[1] + '년 ' + (+m[2]) + '월';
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

  function isMobileView() {
    try {
      if (window.matchMedia) return !window.matchMedia(DESKTOP_MQ).matches;
    } catch (e) {}
    return window.innerWidth < 960;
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
      });
  }

  function loadSocData() {
    state.socLoading = true;
    state.socError = null;
    function getJson(file) {
      return fetch(DATA_ROOT + file, { cache: 'no-cache' }).then(function (res) {
        if (!res.ok) throw new Error(file + ' HTTP ' + res.status);
        return res.json();
      });
    }
    return Promise.all([getJson('offense-types.json'), getJson('soc-cases.json')])
      .then(function (res) {
        if (!Array.isArray(res[0])) throw new Error('offense-types.json 형식 오류');
        if (!Array.isArray(res[1])) throw new Error('soc-cases.json 형식 오류');
        state.types = res[0];
        state.cases = res[1];
        state.typeById = {};
        state.caseById = {};
        state.types.forEach(function (t) { if (t && t.id) state.typeById[t.id] = t; });
        state.cases.forEach(function (c) { if (c && c.id) state.caseById[c.id] = c; });
        state.socLoading = false;
        renderSocStats();
        buildCaseResultChips();
        if (state.tab === 'types') renderTypes();
        if (state.tab === 'cases') renderCases();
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

  /* ---------- sidebar archive ---------- */

  function buildArchive() {
    var counts = {};
    var urgent = {};
    state.items.forEach(function (it) {
      var d = it.date || '기타';
      counts[d] = (counts[d] || 0) + 1;
      if (sevKey(it.severity) === 'urgent') urgent[d] = true;
    });
    var months = [];
    var byKey = {};
    state.dates.forEach(function (date) {
      var key = monthKeyOf(date);
      if (!key) return;
      var g = byKey[key];
      if (!g) {
        g = { key: key, label: monthLabelOf(key), dates: [], count: 0 };
        byKey[key] = g;
        months.push(g);
      }
      g.dates.push({ date: date, count: counts[date] || 0, urgent: !!urgent[date] });
      g.count += counts[date] || 0;
    });
    return months;
  }

  function isMonthExpanded(key, index) {
    if (Object.prototype.hasOwnProperty.call(state.expanded, key)) return !!state.expanded[key];
    if (state.selectedDate && monthKeyOf(state.selectedDate) === key) return true;
    if (state.selectedMonth === key) return true;
    return index === 0; // latest month expanded by default
  }

  function renderSidebar() {
    if (!el.sidebarNav) return;
    var total = state.items.length;
    var months = buildArchive();
    var allActive = !state.selectedDate && !state.selectedMonth;
    var html = [];

    html.push(
      '<button type="button" class="archive-all' + (allActive ? ' is-active' : '') + '" data-archive="all"' +
        (allActive ? ' aria-current="true"' : '') + '>' +
        '<span class="archive-all-label">' +
          '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
            '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M3.5 9.5h17M8 4.5v-1.5M16 4.5v-1.5"/>' +
          '</svg>' +
          '<span>전체 보기</span>' +
        '</span>' +
        '<span class="archive-all-count">' + total + '건</span>' +
      '</button>'
    );

    months.forEach(function (g, idx) {
      var expanded = isMonthExpanded(g.key, idx);
      var monthSelected = state.selectedMonth === g.key;
      var listId = 'month-list-' + g.key;
      html.push('<div class="month-group">');
      html.push(
        '<div class="month-head">' +
          '<button type="button" class="month-toggle" data-month-toggle="' + esc(g.key) + '" ' +
            'aria-expanded="' + (expanded ? 'true' : 'false') + '" aria-controls="' + esc(listId) + '">' +
            '<svg class="month-chevron" viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
              '<path d="m6 9 6 6 6-6"/>' +
            '</svg>' +
            '<span class="month-label">' + esc(g.label) + '</span>' +
            '<span class="month-count">' + g.count + '건</span>' +
          '</button>' +
          '<button type="button" class="month-select' + (monthSelected ? ' is-active' : '') + '" ' +
            'data-month-select="' + esc(g.key) + '" aria-pressed="' + (monthSelected ? 'true' : 'false') + '" ' +
            'aria-label="' + esc(g.label) + '만 보기" title="' + esc(g.label) + '만 보기">이 달만</button>' +
        '</div>'
      );
      html.push('<ul class="date-list" id="' + esc(listId) + '"' + (expanded ? '' : ' hidden') + '>');
      g.dates.forEach(function (d) {
        var parts = formatDateParts(d.date);
        var active = state.selectedDate === d.date;
        var aria = parts.long + ' ' + parts.weekday + ', ' + d.count + '건' + (d.urgent ? ', 긴급 항목 포함' : '');
        html.push(
          '<li>' +
            '<button type="button" class="date-item' + (active ? ' is-active' : '') + '" data-date="' + esc(d.date) + '"' +
              (active ? ' aria-current="true"' : '') + ' aria-label="' + esc(aria) + '">' +
              '<span class="date-label" aria-hidden="true">' + esc(parts.short) + ' <span class="date-weekday">(' + esc(parts.weekdayShort) + ')</span></span>' +
              (d.urgent ? '<span class="urgent-dot" aria-hidden="true" title="긴급 항목 포함"></span>' : '') +
              '<span class="date-count" aria-hidden="true">' + d.count + '</span>' +
            '</button>' +
          '</li>'
        );
      });
      html.push('</ul></div>');
    });

    el.sidebarNav.innerHTML = html.join('');
  }

  function focusSidebar(selector) {
    if (!el.sidebarNav) return;
    var node = el.sidebarNav.querySelector(selector);
    if (node && typeof node.focus === 'function') node.focus({ preventScroll: true });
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

  function collectGroups() {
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

    var list = [];
    orderedDates.forEach(function (date) {
      if (groups[date] && groups[date].length) list.push({ date: date, items: groups[date] });
    });
    return list;
  }

  function applyScope(groups) {
    if (state.selectedDate) {
      return groups.filter(function (g) { return g.date === state.selectedDate; });
    }
    if (state.selectedMonth) {
      return groups.filter(function (g) { return monthKeyOf(g.date) === state.selectedMonth; });
    }
    return groups;
  }

  function render() {
    var groups = applyScope(collectGroups());

    var totalGroups = groups.length;
    var matchedTotal = 0;
    groups.forEach(function (g) { matchedTotal += g.items.length; });

    var totalPages = Math.max(1, Math.ceil(totalGroups / PER_PAGE));
    if (state.page > totalPages) state.page = totalPages;
    if (state.page < 1) state.page = 1;

    var start = (state.page - 1) * PER_PAGE;
    var pageGroups = groups.slice(start, start + PER_PAGE);

    var html = [];
    pageGroups.forEach(function (g) {
      var parts = formatDateParts(g.date);
      html.push(
        '<section class="day-group" aria-label="' + esc(parts.long) + '">' +
          '<div class="day-header">' +
            '<h2 class="day-date">' + esc(parts.long) + '</h2>' +
            '<span class="day-weekday">' + esc(parts.weekday) + '</span>' +
            '<span class="day-line" aria-hidden="true"></span>' +
            '<span class="day-count">' + g.items.length + '건</span>' +
          '</div>' +
          '<div class="cards">' + g.items.map(cardHtml).join('') + '</div>' +
        '</section>'
      );
    });

    // remove old groups, keep state boxes
    Array.prototype.slice.call(el.feed.querySelectorAll('.day-group')).forEach(function (n) { n.remove(); });

    el.loading.hidden = true;
    el.error.hidden = true;

    if (!matchedTotal) {
      el.empty.hidden = false;
    } else {
      el.empty.hidden = true;
      el.feed.insertAdjacentHTML('beforeend', html.join(''));
    }

    var total = state.items.length;
    var isDefault = !hasActiveFilter() && !state.selectedDate && !state.selectedMonth;
    el.resultCount.textContent = isDefault
      ? '전체 ' + total + '건'
      : matchedTotal + '건 · 전체 ' + total + '건';

    el.resetFilters.hidden = !hasAnyFilter();
    el.searchClear.hidden = state.query.length === 0;

    renderViewBar(matchedTotal);
    renderPagination(totalGroups, totalPages, matchedTotal);
    renderSidebar();
  }

  function renderViewBar(matchedTotal) {
    if (!state.selectedDate && !state.selectedMonth) {
      el.viewBar.hidden = true;
      el.viewChipText.textContent = '';
      return;
    }
    var label;
    if (state.selectedDate) {
      var parts = formatDateParts(state.selectedDate);
      label = parts.long + ' (' + parts.weekday + ')';
    } else {
      label = monthLabelOf(state.selectedMonth);
    }
    el.viewChipText.textContent = label + ' · ' + matchedTotal + '건';
    el.viewBar.hidden = false;
  }

  function pageWindow(current, total) {
    if (total <= 7) {
      var all = [];
      for (var i = 1; i <= total; i++) all.push(i);
      return all;
    }
    var pages = [1];
    var left = Math.max(2, current - 1);
    var right = Math.min(total - 1, current + 1);
    if (left > 2) pages.push('…');
    for (var p = left; p <= right; p++) pages.push(p);
    if (right < total - 1) pages.push('…');
    pages.push(total);
    return pages;
  }

  function renderPagination(totalGroups, totalPages, matchedTotal) {
    if (totalPages <= 1) {
      el.pagination.hidden = true;
      el.pageNumbers.innerHTML = '';
      return;
    }
    el.pagination.hidden = false;

    var start = (state.page - 1) * PER_PAGE;
    var from = start + 1;
    var to = Math.min(start + PER_PAGE, totalGroups);
    el.pageSummary.textContent = (from === to ? to + '일차' : from + '–' + to + '일차') +
      ' / 전체 ' + totalGroups + '일 · ' + matchedTotal + '건';

    el.pagePrev.disabled = state.page <= 1;
    el.pageNext.disabled = state.page >= totalPages;

    var html = [];
    pageWindow(state.page, totalPages).forEach(function (p) {
      if (p === '…') {
        html.push('<span class="page-ellipsis" aria-hidden="true">…</span>');
        return;
      }
      var current = p === state.page;
      html.push(
        '<button type="button" class="page-num' + (current ? ' is-active' : '') + '" data-page="' + p + '"' +
          (current ? ' aria-current="page"' : '') + ' aria-label="' + p + '페이지' + (current ? ' (현재)' : '') + '">' +
          p + '</button>'
      );
    });
    el.pageNumbers.innerHTML = html.join('');
  }

  function hasActiveFilter() {
    return state.query.trim() !== '' || state.severity !== 'all' || state.source !== 'all';
  }

  function hasAnyFilter() {
    return hasActiveFilter() || !!state.selectedDate || !!state.selectedMonth;
  }

  function scrollToFeedTop() {
    var reduce = false;
    try { reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}
    var header = document.querySelector('.site-header');
    var headerH = header ? header.offsetHeight : 64;
    var toolbarH = el.toolbar ? el.toolbar.offsetHeight : 0;
    var anchor = el.contentTop || el.feed;
    var top = anchor.getBoundingClientRect().top + window.scrollY - headerH - toolbarH - 12;
    if (top < 0) top = 0;
    try {
      window.scrollTo({ top: top, behavior: reduce ? 'auto' : 'smooth' });
    } catch (e) {
      window.scrollTo(0, top);
    }
  }

  /* ---------- mobile drawer ---------- */

  function updateSidebarInert() {
    if (!el.sidebar) return;
    if (isMobileView() && !state.drawerOpen) {
      el.sidebar.setAttribute('inert', '');
    } else {
      el.sidebar.removeAttribute('inert');
    }
  }

  function openDrawer() {
    if (!isMobileView() || state.drawerOpen) return;
    state.drawerOpen = true;
    el.sidebar.classList.add('is-open');
    if (el.sidebarBackdrop) el.sidebarBackdrop.hidden = false;
    if (el.tocTrigger) el.tocTrigger.setAttribute('aria-expanded', 'true');
    document.body.classList.add('drawer-open');
    updateSidebarInert();
    if (el.sidebarClose) el.sidebarClose.focus({ preventScroll: true });
  }

  function closeDrawer(restoreFocus) {
    if (!state.drawerOpen) return;
    state.drawerOpen = false;
    el.sidebar.classList.remove('is-open');
    if (el.sidebarBackdrop) el.sidebarBackdrop.hidden = true;
    if (el.tocTrigger) el.tocTrigger.setAttribute('aria-expanded', 'false');
    document.body.classList.remove('drawer-open');
    updateSidebarInert();
    if (restoreFocus && el.tocTrigger) el.tocTrigger.focus({ preventScroll: true });
  }

  function handleViewportChange(desktop) {
    if (desktop) {
      state.drawerOpen = false;
      el.sidebar.classList.remove('is-open');
      if (el.sidebarBackdrop) el.sidebarBackdrop.hidden = true;
      if (el.tocTrigger) el.tocTrigger.setAttribute('aria-expanded', 'false');
      document.body.classList.remove('drawer-open');
    } else {
      closeDrawer(false);
    }
    updateSidebarInert();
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

  function rememberFocus() {
    if (el.modal.hidden || !state.lastFocused) state.lastFocused = document.activeElement;
  }

  function showModal() {
    el.modal.hidden = false;
    document.body.classList.add('modal-open');
    el.modalPanel.scrollTop = 0;
    var body = el.modalPanel.querySelector('.modal-body');
    if (body) body.scrollTop = 0;
    el.modalClose.focus({ preventScroll: true });
  }

  function openModal(id, opts) {
    var item = state.byId[id];
    if (!item) return;
    setTab('briefing', { keepHash: true, scroll: false });
    state.modalKind = 'v';
    state.activeId = id;
    rememberFocus();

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

    showModal();
    if (!opts || !opts.keepHash) writeHash('#v=' + encodeURIComponent(id));
  }

  function closeModal() {
    if (el.modal.hidden) return;
    el.modal.hidden = true;
    state.activeId = null;
    state.modalKind = null;
    document.body.classList.remove('modal-open');
    if (state.lastFocused && typeof state.lastFocused.focus === 'function') {
      state.lastFocused.focus({ preventScroll: true });
    }
    state.lastFocused = null;
    writeHash(hashForTab(state.tab));
  }

  /* ---------- tabs & deep-link routing ---------- */

  function hashForTab(tab) {
    if (tab === 'briefing') return window.location.pathname + window.location.search;
    return '#tab=' + tab;
  }

  function writeHash(hash) {
    try { history.replaceState(null, '', hash); } catch (e) {}
  }

  function parseHash() {
    var out = {};
    var h = String(window.location.hash || '').replace(/^#/, '');
    if (!h) return out;
    h.split('&').forEach(function (part) {
      var i = part.indexOf('=');
      if (i === -1) return;
      var k = part.slice(0, i);
      var v = part.slice(i + 1);
      try { out[decodeURIComponent(k)] = decodeURIComponent(v); } catch (e) { out[k] = v; }
    });
    return out;
  }

  function tabButtonOf(tab) {
    if (tab === 'briefing') return el.tabBriefing;
    if (tab === 'types') return el.tabTypes;
    if (tab === 'cases') return el.tabCases;
    return null;
  }

  function setTab(tab, opts) {
    opts = opts || {};
    if (TABS.indexOf(tab) === -1) tab = 'briefing';
    var changed = state.tab !== tab;
    state.tab = tab;

    TABS.forEach(function (t) {
      var btn = tabButtonOf(t);
      if (!btn) return;
      var active = t === tab;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
      btn.tabIndex = active ? 0 : -1;
    });

    if (el.viewBriefing) el.viewBriefing.hidden = tab !== 'briefing';
    if (el.viewTypes) el.viewTypes.hidden = tab !== 'types';
    if (el.viewCases) el.viewCases.hidden = tab !== 'cases';
    if (el.tocTrigger) el.tocTrigger.hidden = tab !== 'briefing';
    if (tab !== 'briefing' && state.drawerOpen) closeDrawer(false);

    if (tab === 'types' && changed) renderTypes();
    if (tab === 'cases' && changed) { buildCaseResultChips(); renderCases(); }

    document.title = TITLES[tab] || TITLES.briefing;

    if (!opts.keepHash) writeHash(hashForTab(tab));
    if (changed && opts.scroll !== false) {
      try { window.scrollTo({ top: 0, behavior: 'auto' }); } catch (e) { window.scrollTo(0, 0); }
    }
  }

  function routeFromHash() {
    var p = parseHash();
    var targetTab = TABS.indexOf(p.tab) !== -1 ? p.tab : 'briefing';
    var openKind = null;
    var openId = null;

    if (p.v && state.byId[p.v]) { targetTab = 'briefing'; openKind = 'v'; openId = p.v; }
    else if (p.type && state.typeById[p.type]) { targetTab = 'types'; openKind = 'type'; openId = p.type; }
    else if (p.case && state.caseById[p.case]) { targetTab = 'cases'; openKind = 'case'; openId = p.case; }

    setTab(targetTab, { keepHash: true, scroll: false });

    if (openKind === 'v') openModal(openId, { keepHash: true });
    else if (openKind === 'type') openTypeModal(openId, { keepHash: true });
    else if (openKind === 'case') openCaseModal(openId, { keepHash: true });
    else if (!el.modal.hidden) closeModal();
  }

  /* ---------- markdown renderer (escape-first, no raw HTML) ---------- */

  function renderInlineText(text) {
    var tokens = [];
    var s = String(text == null ? '' : text).replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, function (m, label, url) {
      var safe = safeUrl(url);
      if (!safe) return label;
      var idx = tokens.length;
      tokens.push('<a href="' + esc(safe) + '" target="_blank" rel="noopener noreferrer">' + esc(label) + '</a>');
      return '\u0000' + idx + '\u0000';
    });
    s = esc(s);
    s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/\u0000(\d+)\u0000/g, function (m, i) { return tokens[+i] || ''; });
    return s;
  }

  function renderInline(raw) {
    var parts = String(raw == null ? '' : raw).split(/(`[^`]+`)/);
    var out = '';
    parts.forEach(function (part) {
      if (/^`[^`]+`$/.test(part)) {
        out += '<code>' + esc(part.slice(1, -1)) + '</code>';
      } else if (part) {
        out += renderInlineText(part);
      }
    });
    return out;
  }

  function renderMarkdown(md) {
    var lines = String(md || '').replace(/\r\n/g, '\n').split('\n');
    var n = lines.length;
    var out = [];
    var i = 0;

    function isTableSep(s) {
      return /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(s);
    }
    function isTableRow(s) { return s.indexOf('|') !== -1; }
    function splitRow(s) {
      var t = s.trim();
      if (t.charAt(0) === '|') t = t.slice(1);
      if (t.charAt(t.length - 1) === '|') t = t.slice(0, -1);
      return t.split('|').map(function (c) { return c.trim(); });
    }
    function isBlockStart(idx) {
      var l = lines[idx];
      if (/^\s*$/.test(l)) return true;
      if (/^\s*```/.test(l)) return true;
      if (/^\s*#{1,6}\s+/.test(l)) return true;
      if (/^\s*>/.test(l)) return true;
      if (/^\s*[-*]\s+/.test(l)) return true;
      if (/^\s*\d+\.\s+/.test(l)) return true;
      if (isTableRow(l) && idx + 1 < n && isTableSep(lines[idx + 1])) return true;
      return false;
    }

    while (i < n) {
      var line = lines[i];
      if (/^\s*$/.test(line)) { i++; continue; }

      var fm = /^\s*```(.*)$/.exec(line);
      if (fm) {
        var code = [];
        i++;
        while (i < n && !/^\s*```/.test(lines[i])) { code.push(lines[i]); i++; }
        if (i < n) i++;
        out.push('<pre class="md-pre"><code>' + esc(code.join('\n')) + '</code></pre>');
        continue;
      }

      var hm = /^\s*(#{1,6})\s+(.*)$/.exec(line);
      if (hm) {
        var lvl = Math.min(hm[1].length + 1, 6);
        out.push('<h' + lvl + ' class="md-h">' + renderInline(hm[2].trim()) + '</h' + lvl + '>');
        i++;
        continue;
      }

      if (isTableRow(line) && i + 1 < n && isTableSep(lines[i + 1])) {
        var head = splitRow(line);
        i += 2;
        var rows = [];
        while (i < n && isTableRow(lines[i]) && !/^\s*$/.test(lines[i])) {
          rows.push(splitRow(lines[i]));
          i++;
        }
        var th = head.map(function (c) { return '<th>' + renderInline(c) + '</th>'; }).join('');
        var tb = rows.map(function (r) {
          var cells = [];
          for (var k = 0; k < head.length; k++) cells.push('<td>' + renderInline(r[k] || '') + '</td>');
          return '<tr>' + cells.join('') + '</tr>';
        }).join('');
        out.push('<div class="md-table-wrap"><table class="md-table"><thead><tr>' + th + '</tr></thead><tbody>' + tb + '</tbody></table></div>');
        continue;
      }

      if (/^\s*>/.test(line)) {
        var q = [];
        while (i < n && /^\s*>/.test(lines[i])) {
          q.push(lines[i].replace(/^\s*>\s?/, ''));
          i++;
        }
        var paras = q.join('\n').split(/\n\s*\n/).map(function (p) { return p.trim(); }).filter(Boolean);
        out.push('<blockquote class="md-quote">' + paras.map(function (p) {
          return '<p>' + renderInline(p.replace(/\n/g, ' ')) + '</p>';
        }).join('') + '</blockquote>');
        continue;
      }

      if (/^\s*[-*]\s+/.test(line)) {
        var items = [];
        while (i < n && /^\s*[-*]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*]\s+/, ''));
          i++;
        }
        out.push('<ul class="md-list">' + items.map(function (it) {
          return '<li>' + renderInline(it) + '</li>';
        }).join('') + '</ul>');
        continue;
      }

      if (/^\s*\d+\.\s+/.test(line)) {
        var oitems = [];
        while (i < n && /^\s*\d+\.\s+/.test(lines[i])) {
          oitems.push(lines[i].replace(/^\s*\d+\.\s+/, ''));
          i++;
        }
        out.push('<ol class="md-list">' + oitems.map(function (it) {
          return '<li>' + renderInline(it) + '</li>';
        }).join('') + '</ol>');
        continue;
      }

      var para = [line.trim()];
      i++;
      while (i < n && !isBlockStart(i)) { para.push(lines[i].trim()); i++; }
      out.push('<p class="md-p">' + renderInline(para.join(' ')) + '</p>');
    }

    return out.join('\n');
  }

  /* ---------- SOC views: helpers ---------- */

  var ICON_DOC = '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 4.5h10.5L19 8v11.5H5z"/><path d="M15.5 4.5V8H19M8 12h8M8 15.5h6"/></svg>';
  var ICON_CASE = '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="10.8" cy="10.8" r="6.3"/><path d="m15.6 15.6 4.4 4.4"/></svg>';
  var ICON_ARROW = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';

  function shortDate(dateStr) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr || '');
    if (!m) return dateStr || '';
    return m[1].slice(2) + '.' + m[2] + '.' + m[3];
  }

  function longDate(dateStr) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr || '');
    if (!m) return dateStr || '—';
    return m[1] + '.' + m[2] + '.' + m[3];
  }

  function displayTitle(item) {
    var t = String((item && item.title) || '');
    var m = /^\[[A-Za-z0-9]+\]\s*/.exec(t);
    return m ? t.slice(m[0].length) : t;
  }

  function truncateText(s, max) {
    s = String(s || '').trim();
    if (s.length <= max) return s;
    return s.slice(0, max - 1).replace(/\s+\S*$/, '') + '…';
  }

  function plainInline(s) {
    return String(s || '')
      .replace(/`([^`]+)`/g, '$1')
      .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
      .replace(/\*\*([^*]+)\*\*/g, '$1')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function extractPreview(md) {
    var lines = String(md || '').split('\n');
    var i, l;
    for (i = 0; i < lines.length; i++) {
      l = lines[i].trim();
      if (l.indexOf('|') === -1) continue;
      var cells = l.split('|').slice(1, -1).map(function (c) { return c.trim(); });
      if (cells.length >= 2 && /^공격\s*분류$/.test(cells[0]) && cells[1]) {
        return truncateText(plainInline(cells[1]), 170);
      }
    }
    var out = '';
    var inCode = false;
    for (i = 0; i < lines.length; i++) {
      l = lines[i].trim();
      if (/^```/.test(l)) { inCode = !inCode; continue; }
      if (inCode || !l) continue;
      if (/^#{1,6}\s/.test(l) || l.indexOf('|') !== -1 || /^>/.test(l) || /^---+$/.test(l)) continue;
      var text = l.replace(/^[-*]\s+/, '').replace(/^\d+\.\s+/, '');
      if (!text) continue;
      out += (out ? ' ' : '') + plainInline(text);
      if (out.length >= 90) break;
    }
    return truncateText(out, 170);
  }

  function badgeCat(cat) {
    var key = String(cat || '').toLowerCase();
    if (SOC_CATS.indexOf(String(cat)) === -1 && !key) key = 'unknown';
    return '<span class="badge badge-cat badge-cat-' + esc(key) + '">' + esc(cat || '—') + '</span>';
  }

  function badgeTone(tone, text) {
    return '<span class="badge badge-' + esc(tone || 'muted') + '">' + esc(text || '—') + '</span>';
  }

  function metaItem(label, value, opts) {
    opts = opts || {};
    return '<div class="meta-item' + (opts.wide ? ' meta-wide' : '') + '">' +
      '<dt class="meta-label">' + esc(label) + '</dt>' +
      '<dd class="meta-value' + (opts.mono ? ' mono' : '') + '">' + esc(value == null || value === '' ? '—' : value) + '</dd></div>';
  }

  function stateBoxHtml(kind, title, desc, resetAttr) {
    if (kind === 'loading') {
      return '<div class="state-box"><div class="spinner" aria-hidden="true"></div><p>' + esc(title) + '</p></div>';
    }
    if (kind === 'error') {
      return '<div class="state-box state-error"><p class="state-title">' + esc(title) + '</p><p class="state-desc">' + esc(desc) + '</p></div>';
    }
    return '<div class="state-box"><p class="state-title">' + esc(title) + '</p><p class="state-desc">' + esc(desc) + '</p>' +
      (resetAttr ? '<button class="btn-primary" type="button" ' + resetAttr + '>전체 보기</button>' : '') + '</div>';
  }

  /* ---------- SOC stats & filters ---------- */

  function renderSocStats() {
    var types = state.types;
    var cases = state.cases;
    if (el.statTypeTotal) el.statTypeTotal.textContent = types.length + '건';
    if (el.statTypeCases) {
      var linked = 0;
      types.forEach(function (t) { linked += (t.related_case_ids || []).length; });
      el.statTypeCases.textContent = linked + '건';
    }
    if (el.statTypeCats) {
      var cats = {};
      types.forEach(function (t) { if (t.category) cats[t.category] = true; });
      el.statTypeCats.textContent = Object.keys(cats).length + '개';
    }
    if (el.statTypeLatest) {
      var latest = '';
      types.forEach(function (t) { if (t.last_edited && t.last_edited > latest) latest = t.last_edited; });
      el.statTypeLatest.textContent = latest ? latest.replace(/-/g, '.') : '—';
    }
    if (el.statCaseTotal) el.statCaseTotal.textContent = cases.length + '건';
    if (el.statCaseAnalyzing) el.statCaseAnalyzing.textContent = cases.filter(function (c) { return c.result === '분석 중'; }).length + '건';
    if (el.statCaseReview) el.statCaseReview.textContent = cases.filter(function (c) { return c.result === '차단 우선 검토'; }).length + '건';
    if (el.statCaseBlocked) el.statCaseBlocked.textContent = cases.filter(function (c) { return c.result === '기차단' || c.result === '차단 완료'; }).length + '건';
  }

  function buildCaseResultChips() {
    if (!el.caseResultChips) return;
    var counts = {};
    state.cases.forEach(function (c) { if (c.result) counts[c.result] = (counts[c.result] || 0) + 1; });
    var values = Object.keys(counts);
    values.sort(function (a, b) {
      var ia = RESULT_ORDER.indexOf(a), ib = RESULT_ORDER.indexOf(b);
      if (ia === -1 && ib === -1) return a.localeCompare(b);
      if (ia === -1) return 1;
      if (ib === -1) return -1;
      return ia - ib;
    });
    if (state.caseResult !== 'all' && !counts[state.caseResult]) state.caseResult = 'all';
    var allActive = state.caseResult === 'all';
    var html = ['<button class="chip' + (allActive ? ' is-active' : '') + '" type="button" data-result="all" aria-pressed="' + (allActive ? 'true' : 'false') + '">전체</button>'];
    values.forEach(function (v) {
      var active = state.caseResult === v;
      html.push('<button class="chip' + (active ? ' is-active' : '') + '" type="button" data-result="' + esc(v) + '" aria-pressed="' + (active ? 'true' : 'false') + '">' +
        esc(v) + ' <span class="chip-count">' + counts[v] + '</span></button>');
    });
    el.caseResultChips.innerHTML = html.join('');
  }

  function typeMatches(t) {
    if (state.typeCategory !== 'all' && t.category !== state.typeCategory) return false;
    var q = state.typeQuery.trim().toLowerCase();
    if (!q) return true;
    var tokens = q.split(/\s+/).filter(Boolean);
    var hay = [t.title, t.priority, t.category, t.content_md].map(norm).join('\n');
    return tokens.every(function (tok) { return hay.indexOf(tok) !== -1; });
  }

  function caseMatches(c) {
    if (state.caseCategory !== 'all' && c.category !== state.caseCategory) return false;
    if (state.caseResult !== 'all' && c.result !== state.caseResult) return false;
    var q = state.caseQuery.trim().toLowerCase();
    if (!q) return true;
    var tokens = q.split(/\s+/).filter(Boolean);
    var hay = [c.title, c.verdict, c.result, c.category, c.content_md].map(norm).join('\n');
    return tokens.every(function (tok) { return hay.indexOf(tok) !== -1; });
  }

  /* ---------- SOC views: rendering ---------- */

  function typeCardHtml(t) {
    var n = (t.related_case_ids || []).length;
    return (
      '<article class="card soc-card" role="button" tabindex="0" data-type-id="' + esc(t.id) + '" data-cat="' + esc(t.category) + '" aria-label="' + esc(displayTitle(t)) + ' 자세히 보기">' +
        '<div class="card-top">' +
          badgeCat(t.category) +
          badgeTone(PRIO_TONE[t.priority] || 'muted', t.priority) +
          '<span class="card-date">' + esc(shortDate(t.last_edited)) + '</span>' +
        '</div>' +
        '<h3 class="card-title">' + esc(displayTitle(t)) + '</h3>' +
        '<p class="card-summary">' + esc(extractPreview(t.content_md)) + '</p>' +
        '<div class="card-foot">' + ICON_DOC +
          '<span class="card-foot-text">연결된 실무 사례 ' + n + '건</span>' +
          '<span class="card-more">자세히 →</span>' +
        '</div>' +
      '</article>'
    );
  }

  function caseCardHtml(c) {
    var parents = (c.related_type_ids || []).map(function (id) { return state.typeById[id]; }).filter(Boolean);
    var parentText = parents.map(displayTitle).join(' · ');
    return (
      '<article class="card soc-card" role="button" tabindex="0" data-case-id="' + esc(c.id) + '" data-cat="' + esc(c.category) + '" aria-label="' + esc(displayTitle(c)) + ' 자세히 보기">' +
        '<div class="card-top">' +
          badgeCat(c.category) +
          badgeTone(RESULT_TONE[c.result] || 'plain', c.result) +
          badgeTone(VERDICT_TONE[c.verdict] || 'muted', c.verdict) +
          '<span class="card-date">' + esc(shortDate(c.last_edited)) + '</span>' +
        '</div>' +
        '<h3 class="card-title">' + esc(displayTitle(c)) + '</h3>' +
        '<p class="card-summary">' + esc(extractPreview(c.content_md)) + '</p>' +
        '<div class="card-foot">' + ICON_DOC +
          '<span class="card-foot-text">' + esc(parentText || '연결된 오펜스 유형 없음') + '</span>' +
          '<span class="card-more">자세히 →</span>' +
        '</div>' +
      '</article>'
    );
  }

  function renderTypes() {
    if (!el.typesFeed) return;
    if (state.socLoading) {
      el.typesFeed.innerHTML = stateBoxHtml('loading', '오펜스 유형 데이터를 불러오는 중…');
      return;
    }
    if (state.socError) {
      el.typesFeed.innerHTML = stateBoxHtml('error', '데이터를 불러오지 못했습니다', '잠시 후 페이지를 새로고침해 주세요. (' + (state.socError.message || '알 수 없는 오류') + ')');
      el.typeResultCount.textContent = '불러오기 실패';
      return;
    }
    var matches = state.types.filter(typeMatches);
    var total = state.types.length;
    var hasFilter = state.typeQuery.trim() !== '' || state.typeCategory !== 'all';
    el.typeResultCount.textContent = hasFilter ? matches.length + '건 · 전체 ' + total + '건' : '전체 ' + total + '건';
    el.typeReset.hidden = !hasFilter;
    el.typeSearchClear.hidden = state.typeQuery.length === 0;

    if (!matches.length) {
      el.typesFeed.innerHTML = stateBoxHtml('empty', '조건에 맞는 오펜스 유형이 없습니다', '검색어나 카테고리 필터를 바꿔 다시 확인해 보세요.', 'data-reset="types"');
      return;
    }
    el.typesFeed.innerHTML = '<div class="cards soc-cards">' + matches.map(typeCardHtml).join('') + '</div>';
  }

  function renderCases() {
    if (!el.casesFeed) return;
    if (state.socLoading) {
      el.casesFeed.innerHTML = stateBoxHtml('loading', '실무 분석 사례 데이터를 불러오는 중…');
      return;
    }
    if (state.socError) {
      el.casesFeed.innerHTML = stateBoxHtml('error', '데이터를 불러오지 못했습니다', '잠시 후 페이지를 새로고침해 주세요. (' + (state.socError.message || '알 수 없는 오류') + ')');
      el.caseResultCount.textContent = '불러오기 실패';
      return;
    }
    var matches = state.cases.filter(caseMatches);
    var total = state.cases.length;
    var hasFilter = state.caseQuery.trim() !== '' || state.caseCategory !== 'all' || state.caseResult !== 'all';
    el.caseResultCount.textContent = hasFilter ? matches.length + '건 · 전체 ' + total + '건' : '전체 ' + total + '건';
    el.caseReset.hidden = !hasFilter;
    el.caseSearchClear.hidden = state.caseQuery.length === 0;

    if (!matches.length) {
      el.casesFeed.innerHTML = stateBoxHtml('empty', '조건에 맞는 실무 사례가 없습니다', '검색어나 필터를 바꿔 다시 확인해 보세요.', 'data-reset="cases"');
      return;
    }
    el.casesFeed.innerHTML = '<div class="cards soc-cards">' + matches.map(caseCardHtml).join('') + '</div>';
  }

  /* ---------- SOC detail modals ---------- */

  function relCasePillHtml(c) {
    return '<button type="button" class="rel-pill" data-open-case="' + esc(c.id) + '">' +
      badgeCat(c.category) +
      '<span class="rel-pill-text">' + esc(displayTitle(c)) + '</span>' +
      '<span class="rel-pill-meta">' + esc((c.result || '') + (c.verdict ? ' · ' + c.verdict : '')) + '</span>' +
      ICON_ARROW + '</button>';
  }

  function relTypePillHtml(t) {
    return '<button type="button" class="rel-pill" data-open-type="' + esc(t.id) + '">' +
      badgeCat(t.category) +
      '<span class="rel-pill-text">' + esc(displayTitle(t)) + '</span>' +
      '<span class="rel-pill-meta">' + esc(t.priority || '') + '</span>' +
      ICON_ARROW + '</button>';
  }

  function openTypeModal(id, opts) {
    var t = state.typeById[id];
    if (!t) return;
    setTab('types', { keepHash: true, scroll: false });
    state.modalKind = 'type';
    state.activeId = id;
    rememberFocus();

    el.modalBadges.innerHTML = badgeCat(t.category) + badgeTone(PRIO_TONE[t.priority] || 'muted', t.priority);
    el.modalTitle.textContent = displayTitle(t);

    var linked = (t.related_case_ids || []).map(function (cid) { return state.caseById[cid]; }).filter(Boolean);
    el.modalMeta.innerHTML = [
      metaItem('카테고리', t.category, { mono: true }),
      metaItem('대응 우선순위', t.priority || '—'),
      metaItem('연결된 실무 사례', linked.length + '건'),
      metaItem('최근 수정', longDate(t.last_edited))
    ].join('');

    var sections = [];
    sections.push('<section class="detail-section md-section"><div class="md-body">' + renderMarkdown(t.content_md) + '</div></section>');
    if (linked.length) {
      sections.push(
        '<section class="detail-section rel-section">' +
          '<h3>' + ICON_CASE + '<span>연결된 실무 분석 사례</span></h3>' +
          '<div class="rel-pills">' + linked.map(relCasePillHtml).join('') + '</div>' +
        '</section>'
      );
    }
    el.modalSections.innerHTML = sections.join('');

    showModal();
    if (!opts || !opts.keepHash) writeHash('#tab=types&type=' + encodeURIComponent(id));
  }

  function openCaseModal(id, opts) {
    var c = state.caseById[id];
    if (!c) return;
    setTab('cases', { keepHash: true, scroll: false });
    state.modalKind = 'case';
    state.activeId = id;
    rememberFocus();

    el.modalBadges.innerHTML = badgeCat(c.category) + badgeTone(RESULT_TONE[c.result] || 'plain', c.result) + badgeTone(VERDICT_TONE[c.verdict] || 'muted', c.verdict);
    el.modalTitle.textContent = displayTitle(c);

    var parents = (c.related_type_ids || []).map(function (tid) { return state.typeById[tid]; }).filter(Boolean);
    el.modalMeta.innerHTML = [
      metaItem('판정', c.verdict || '—'),
      metaItem('대응 결과', c.result || '—'),
      metaItem('카테고리', c.category, { mono: true }),
      metaItem('최근 수정', longDate(c.last_edited))
    ].join('');

    var sections = [];
    sections.push('<section class="detail-section md-section"><div class="md-body">' + renderMarkdown(c.content_md) + '</div></section>');
    if (parents.length) {
      sections.push(
        '<section class="detail-section rel-section">' +
          '<h3>' + ICON_DOC + '<span>관련 오펜스 유형</span></h3>' +
          '<div class="rel-pills">' + parents.map(relTypePillHtml).join('') + '</div>' +
        '</section>'
      );
    }
    el.modalSections.innerHTML = sections.join('');

    showModal();
    if (!opts || !opts.keepHash) writeHash('#tab=cases&case=' + encodeURIComponent(id));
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
    state.selectedDate = null;
    state.selectedMonth = null;
    state.page = 1;
    el.search.value = '';
    setChips(el.severityChips, 'data-severity', 'all');
    setChips(el.sourceChips, 'data-source', 'all');
    render();
  }

  function restorePaginationFocus() {
    if (el.pageNumbers.querySelector('[aria-current="page"]')) {
      if (document.activeElement && document.activeElement.classList &&
          document.activeElement.classList.contains('page-num')) {
        var cur = el.pageNumbers.querySelector('[aria-current="page"]');
        if (cur) cur.focus({ preventScroll: true });
      }
    }
  }

  function bindEvents() {
    var searchTimer = null;
    el.search.addEventListener('input', function () {
      clearTimeout(searchTimer);
      var val = el.search.value;
      searchTimer = setTimeout(function () {
        state.query = val;
        state.page = 1;
        render();
      }, 80);
    });

    el.searchClear.addEventListener('click', function () {
      el.search.value = '';
      state.query = '';
      state.page = 1;
      render();
      el.search.focus();
    });

    el.severityChips.addEventListener('click', function (e) {
      var chip = e.target.closest('.chip');
      if (!chip) return;
      state.severity = chip.getAttribute('data-severity');
      state.page = 1;
      setChips(el.severityChips, 'data-severity', state.severity);
      render();
    });

    el.sourceChips.addEventListener('click', function (e) {
      var chip = e.target.closest('.chip');
      if (!chip) return;
      state.source = chip.getAttribute('data-source');
      state.page = 1;
      setChips(el.sourceChips, 'data-source', state.source);
      render();
    });

    el.resetFilters.addEventListener('click', resetAll);
    el.emptyReset.addEventListener('click', resetAll);

    /* sidebar archive */
    el.sidebarNav.addEventListener('click', function (e) {
      var allBtn = e.target.closest('[data-archive="all"]');
      if (allBtn) {
        state.selectedDate = null;
        state.selectedMonth = null;
        state.page = 1;
        render();
        if (state.drawerOpen) closeDrawer(true);
        else focusSidebar('[data-archive="all"]');
        scrollToFeedTop();
        return;
      }

      var toggle = e.target.closest('[data-month-toggle]');
      if (toggle) {
        var key = toggle.getAttribute('data-month-toggle');
        var months = buildArchive();
        var idx = -1;
        months.forEach(function (m, i) { if (m.key === key) idx = i; });
        state.expanded[key] = !isMonthExpanded(key, idx);
        renderSidebar();
        focusSidebar('[data-month-toggle="' + key + '"]');
        return;
      }

      var monthBtn = e.target.closest('[data-month-select]');
      if (monthBtn) {
        var mk = monthBtn.getAttribute('data-month-select');
        if (state.selectedMonth === mk && !state.selectedDate) {
          state.selectedMonth = null;
        } else {
          state.selectedMonth = mk;
          state.selectedDate = null;
        }
        state.page = 1;
        render();
        if (state.drawerOpen) closeDrawer(true);
        else focusSidebar('[data-month-select="' + mk + '"]');
        scrollToFeedTop();
        return;
      }

      var dateBtn = e.target.closest('[data-date]');
      if (dateBtn) {
        var date = dateBtn.getAttribute('data-date');
        if (state.selectedDate !== date) {
          state.selectedDate = date;
          state.selectedMonth = null;
          state.expanded[monthKeyOf(date)] = true;
          state.page = 1;
          render();
        }
        if (state.drawerOpen) closeDrawer(true);
        else focusSidebar('[data-date="' + date + '"]');
        scrollToFeedTop();
        return;
      }
    });

    /* view bar reset */
    el.viewReset.addEventListener('click', function () {
      state.selectedDate = null;
      state.selectedMonth = null;
      state.page = 1;
      render();
      scrollToFeedTop();
    });

    /* pagination */
    el.pagePrev.addEventListener('click', function () {
      if (state.page <= 1) return;
      state.page -= 1;
      render();
      scrollToFeedTop();
      restorePaginationFocus();
    });

    el.pageNext.addEventListener('click', function () {
      var groups = applyScope(collectGroups());
      var totalPages = Math.max(1, Math.ceil(groups.length / PER_PAGE));
      if (state.page >= totalPages) return;
      state.page += 1;
      render();
      scrollToFeedTop();
      restorePaginationFocus();
    });

    el.pageNumbers.addEventListener('click', function (e) {
      var btn = e.target.closest('.page-num');
      if (!btn) return;
      var p = parseInt(btn.getAttribute('data-page'), 10);
      if (!p || p === state.page) return;
      state.page = p;
      render();
      scrollToFeedTop();
      var cur = el.pageNumbers.querySelector('[aria-current="page"]');
      if (cur) cur.focus({ preventScroll: true });
    });

    /* mobile drawer */
    if (el.tocTrigger) {
      el.tocTrigger.addEventListener('click', function () {
        if (state.drawerOpen) closeDrawer(true);
        else openDrawer();
      });
    }
    if (el.sidebarClose) el.sidebarClose.addEventListener('click', function () { closeDrawer(true); });
    if (el.sidebarBackdrop) el.sidebarBackdrop.addEventListener('click', function () { closeDrawer(true); });

    if (window.matchMedia) {
      var mq = window.matchMedia(DESKTOP_MQ);
      var onChange = function (ev) { handleViewportChange(!!ev.matches); };
      if (mq.addEventListener) mq.addEventListener('change', onChange);
      else if (mq.addListener) mq.addListener(onChange);
    }

    /* cards & modal */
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

    /* tabs */
    [el.tabBriefing, el.tabTypes, el.tabCases].forEach(function (btn) {
      if (!btn) return;
      btn.addEventListener('click', function () {
        setTab(btn.getAttribute('data-tab'));
      });
    });
    if (el.tabbar) {
      el.tabbar.addEventListener('keydown', function (e) {
        if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft' && e.key !== 'Home' && e.key !== 'End') return;
        var idx = TABS.indexOf(state.tab);
        if (e.key === 'ArrowRight') idx = (idx + 1) % TABS.length;
        else if (e.key === 'ArrowLeft') idx = (idx - 1 + TABS.length) % TABS.length;
        else if (e.key === 'Home') idx = 0;
        else if (e.key === 'End') idx = TABS.length - 1;
        e.preventDefault();
        var next = TABS[idx];
        setTab(next);
        var nb = tabButtonOf(next);
        if (nb) nb.focus();
      });
    }

    /* SOC: 오펜스 유형 */
    var typeTimer = null;
    el.typeSearch.addEventListener('input', function () {
      clearTimeout(typeTimer);
      var val = el.typeSearch.value;
      typeTimer = setTimeout(function () {
        state.typeQuery = val;
        renderTypes();
      }, 80);
    });
    el.typeSearchClear.addEventListener('click', function () {
      el.typeSearch.value = '';
      state.typeQuery = '';
      renderTypes();
      el.typeSearch.focus();
    });
    el.typeChips.addEventListener('click', function (e) {
      var chip = e.target.closest('.chip');
      if (!chip) return;
      state.typeCategory = chip.getAttribute('data-cat') || 'all';
      setChips(el.typeChips, 'data-cat', state.typeCategory);
      renderTypes();
    });
    el.typeReset.addEventListener('click', resetTypeFilters);
    el.typesFeed.addEventListener('click', function (e) {
      var reset = e.target.closest('[data-reset="types"]');
      if (reset) { resetTypeFilters(); return; }
      var card = e.target.closest('.soc-card[data-type-id]');
      if (card) openTypeModal(card.getAttribute('data-type-id'));
    });
    el.typesFeed.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      var card = e.target.closest('.soc-card[data-type-id]');
      if (!card) return;
      e.preventDefault();
      openTypeModal(card.getAttribute('data-type-id'));
    });

    /* SOC: 실무 분석 사례 */
    var caseTimer = null;
    el.caseSearch.addEventListener('input', function () {
      clearTimeout(caseTimer);
      var val = el.caseSearch.value;
      caseTimer = setTimeout(function () {
        state.caseQuery = val;
        renderCases();
      }, 80);
    });
    el.caseSearchClear.addEventListener('click', function () {
      el.caseSearch.value = '';
      state.caseQuery = '';
      renderCases();
      el.caseSearch.focus();
    });
    el.caseChips.addEventListener('click', function (e) {
      var chip = e.target.closest('.chip');
      if (!chip) return;
      state.caseCategory = chip.getAttribute('data-cat') || 'all';
      setChips(el.caseChips, 'data-cat', state.caseCategory);
      renderCases();
    });
    el.caseResultChips.addEventListener('click', function (e) {
      var chip = e.target.closest('.chip');
      if (!chip) return;
      state.caseResult = chip.getAttribute('data-result') || 'all';
      buildCaseResultChips();
      renderCases();
    });
    el.caseReset.addEventListener('click', resetCaseFilters);
    el.casesFeed.addEventListener('click', function (e) {
      var reset = e.target.closest('[data-reset="cases"]');
      if (reset) { resetCaseFilters(); return; }
      var card = e.target.closest('.soc-card[data-case-id]');
      if (card) openCaseModal(card.getAttribute('data-case-id'));
    });
    el.casesFeed.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      var card = e.target.closest('.soc-card[data-case-id]');
      if (!card) return;
      e.preventDefault();
      openCaseModal(card.getAttribute('data-case-id'));
    });

    el.modalClose.addEventListener('click', closeModal);
    el.modal.addEventListener('click', function (e) {
      if (e.target && e.target.getAttribute && e.target.getAttribute('data-close') === 'true') closeModal();
    });
    el.modalSections.addEventListener('click', function (e) {
      var casePill = e.target.closest('[data-open-case]');
      if (casePill) { openCaseModal(casePill.getAttribute('data-open-case')); return; }
      var typePill = e.target.closest('[data-open-type]');
      if (typePill) openTypeModal(typePill.getAttribute('data-open-type'));
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        if (!el.modal.hidden) {
          closeModal();
          return;
        }
        if (state.drawerOpen) {
          closeDrawer(true);
          return;
        }
      }
      if (e.key === 'Tab' && state.drawerOpen && el.modal.hidden) {
        var focusables = Array.prototype.slice.call(el.sidebar.querySelectorAll('button:not([disabled])'))
          .filter(function (n) { return n.offsetParent !== null; });
        if (!focusables.length) return;
        var first = focusables[0];
        var last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
        return;
      }
      if (e.key === '/' && el.modal.hidden && !state.drawerOpen) {
        var tag = (document.activeElement && document.activeElement.tagName) || '';
        if (tag !== 'INPUT' && tag !== 'TEXTAREA') {
          e.preventDefault();
          var input = state.tab === 'types' ? el.typeSearch : state.tab === 'cases' ? el.caseSearch : el.search;
          input.focus();
          input.select();
        }
      }
    });

    window.addEventListener('hashchange', function () {
      routeFromHash();
    });
  }

  function resetTypeFilters() {
    state.typeQuery = '';
    state.typeCategory = 'all';
    el.typeSearch.value = '';
    setChips(el.typeChips, 'data-cat', 'all');
    renderTypes();
  }

  function resetCaseFilters() {
    state.caseQuery = '';
    state.caseCategory = 'all';
    state.caseResult = 'all';
    el.caseSearch.value = '';
    setChips(el.caseChips, 'data-cat', 'all');
    buildCaseResultChips();
    renderCases();
  }

  /* ---------- boot ---------- */

  function showError(err) {
    el.loading.hidden = true;
    el.error.hidden = false;
    el.empty.hidden = true;
    el.resultCount.textContent = '불러오기 실패';
    el.errorDetail.textContent = (err && err.message ? err.message : '알 수 없는 오류') + ' — 잠시 후 페이지를 새로고침해 주세요.';
  }

  function boot() {
    loadData()
      .then(function () {
        if (el.tabCountBriefing) el.tabCountBriefing.textContent = state.items.length + '건';
        return loadSocData().then(function () {
          if (el.tabCountTypes) el.tabCountTypes.textContent = state.types.length + '건';
          if (el.tabCountCases) el.tabCountCases.textContent = state.cases.length + '건';
        }, function (err) {
          state.socLoading = false;
          state.socError = err;
          if (el.tabCountTypes) el.tabCountTypes.textContent = '—';
          if (el.tabCountCases) el.tabCountCases.textContent = '—';
        });
      })
      .then(function () {
        routeFromHash();
      })
      .catch(showError);
  }

  initTheme();
  bindEvents();
  updateSidebarInert();
  boot();
})();
