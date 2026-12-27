(function () {
  //위치 관련
  var root = /\/(cert|age|who)\//.test(location.pathname) ? '../' : '';
  var KEY = 'cert-radar-saved', AGEKEY = 'cert-radar-age', VIEWKEY = 'cert-radar-view', THEMEKEY = 'cert-radar-theme';

  //저장 관련 (브라우저 저장소가 막혀 있어도 화면은 동작)
  function get(k, d) { try { var v = localStorage.getItem(k); return v === null ? d : v; } catch (e) { return d; } }
  function put(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } }
  function getSaved() { try { return JSON.parse(get(KEY, '[]')); } catch (e) { return []; } }

  function iga(w, bare) {  //받침에 맞는 이/가 (괄호는 빼고 판단)
    if (bare) return w;
    var k = w.replace(/\(.*\)$/, '').slice(-1).charCodeAt(0);
    return w + (k >= 0xAC00 && k <= 0xD7A3 && (k - 0xAC00) % 28 ? '이' : '가');
  }
  function toast(text) {
    var t = document.createElement('div');
    t.className = 'toast'; t.textContent = text;
    document.body.appendChild(t);
    setTimeout(function () { t.remove(); }, 2200);
  }
  function daysUntil(day) {
    var now = new Date(); now.setHours(0, 0, 0, 0);
    return Math.round((new Date(day + 'T00:00:00') - now) / 86400000);
  }
  function nextRound(c) {
    var list = (c.schedule || []).filter(function (s) {
      return s.recv_end ? daysUntil(s.recv_end) >= 0 : s.recv_start && daysUntil(s.recv_start) >= 0;
    });
    return list.sort(function (a, b) { return (a.recv_start || '').localeCompare(b.recv_start || ''); })[0];
  }
  function label(s) { var d = daysUntil(s.recv_start); return d > 0 ? 'D-' + d : '접수 중'; }

  //어두운 화면
  document.querySelectorAll('.theme').forEach(function (b) {
    b.addEventListener('click', function () {
      var dark = document.documentElement.dataset.theme !== 'dark';
      if (dark) document.documentElement.dataset.theme = 'dark'; else delete document.documentElement.dataset.theme;
      put(THEMEKEY, dark ? 'dark' : 'light');
    });
  });

  //보관 버튼
  function paint() {
    var saved = getSaved();
    document.querySelectorAll('.save').forEach(function (b) {
      var on = saved.indexOf(b.dataset.code) >= 0;
      b.setAttribute('aria-pressed', on);
      if (b.classList.contains('btn')) b.textContent = on ? '보관함에 있음' : '보관함에 넣기';
    });
    var n = document.getElementById('savedCount'); if (n) n.textContent = saved.length || '';
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest('.save');
    if (!b) return;
    e.preventDefault();
    var saved = getSaved(), i = saved.indexOf(b.dataset.code);
    if (i >= 0) saved.splice(i, 1); else saved.push(b.dataset.code);
    if (!put(KEY, JSON.stringify(saved))) { toast('이 브라우저에서는 보관할 수 없습니다.'); return; }
    paint(); showDday();
    if (!document.getElementById('savedList')) toast(i >= 0 ? '보관함에서 뺐습니다.' : '보관함에 담았습니다.');
    if (document.getElementById('savedList')) showSaved();
  });

  //AI와 질문 고르기 (첫 화면과 바로 아래 두 칸만 바뀜. 기본값이면 미리 만든 화면을 그대로 씀)
  var aiSel = document.getElementById('ai'), askSel = document.getElementById('ask'), base = {}, answers = null, turn = 0;
  function askOf(age) { return age === '전체' ? 'both' : parseInt(age, 10) >= 40 ? 'learning-best-general-2' : 'learning-best-general'; }
  function askName(q) { return q === 'both' ? '두 질문' : q === 'learning-best-general' ? '직장인 질문' : '중장년 질문'; }
  function safe(t) { return String(t).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); }
  function link(c) { return "<a href='" + root + "cert/" + safe(c.code) + ".html'>"; }
  function recast() {
    if (!aiSel) return;
    var age = curAge(), q = askSel.value, ai = aiSel.value, mine = ++turn;
    document.querySelectorAll('.ais a').forEach(function (a) { a.classList.toggle('cur', a.dataset.ai === ai && q === askOf(age)); });
    var spots = ['psay', 'pslope', 'pduo'].map(function (k) {
      var p = document.querySelector('.' + k + '[data-age="' + age + '"]');
      if (!((k + age) in base)) base[k + age] = p.innerHTML;
      return p;
    });
    function reset() { spots.forEach(function (p, i) { p.innerHTML = base[['psay', 'pslope', 'pduo'][i] + age]; }); }
    if (ai === 'all' && q === askOf(age)) { reset(); return; }
    var slow = setTimeout(function () { toast('답변을 불러오는 중입니다.'); }, 400);
    loadCerts(function (all) {
      loadAnswers(function (got) {
        clearTimeout(slow);
        if (mine !== turn) return;
        if (!all || !got) {
          aiSel.value = 'all'; askSel.value = askOf(age); reset();
          toast('AI별 답변을 불러오지 못했습니다. 잠시 뒤 다시 골라 주세요.'); return;
        }
        draw(spots, age, q, ai, all, got[q + '|' + ai] || []); paint();
      });
    });
  }
  function draw(spots, age, q, ai, all, list) {
    var rank = {}; list.forEach(function (x) { rank[x[0]] = x[2]; });
    var rows = Object.keys(all).map(function (code) {
      var a = (all[code].ages || {})[age] || {};
      return { code: code, src: all[code].src, name: all[code].name, n: a.n || 0, real: a.rank, ai: rank[code] || null };
    }).filter(function (c) { return c.real; }).sort(function (a, b) { return a.real - b.real; });
    var top = rows.slice(0, 10), hit = top.filter(function (c) { return c.ai; }), miss = top.filter(function (c) { return !c.ai; });
    var only = rows.slice(10).filter(function (c) { return c.ai; }).sort(function (a, b) { return a.ai - b.ai; });
    var by = ai === 'all' ? 'AI' : aiSel.options[aiSel.selectedIndex].text, we = age === '전체' ? '사람들이' : age + '가', peer = age === '전체' ? '사람들은' : '또래는';
    var says = "<div class='score'><p class='big num'>" + hit.length + '<small>/' + top.length + "</small></p><p class='say'>" +
      we + ' 가장 많이 딴 자격증 ' + top.length + '개 중 ' + hit.length + '개가 ' + by + ' 답변에 나왔습니다.</p></div>';
    if (miss[0]) says += "<p class='missed'>" + link(miss[0]) + safe(miss[0].name) + '</a>' + (iga(miss[0].name).slice(-1) === '이' ? '은 ' : '는 ') + age + ' 취득 ' + miss[0].real +
      "위(<span class='num'>" + miss[0].n.toLocaleString() + '</span>명)이지만 ' + askName(q) + '의 ' + by + ' 답변에는 없습니다.</p>' +
      "<div class='next'><button class='btn save' data-code='" + safe(miss[0].code) + "'>보관함에 넣기</button><a class='btn ghost' href='" + root + 'cert/' + safe(miss[0].code) + ".html'>취득자·시험 일정 보기</a></div>";
    var from = "<a class='srcq' href='https://www.genrank.com/ko-kr/" + (q === 'both' ? 'c/activities-learning' : 'q/' + q) + "'>출처: GenRank.com " + askName(q) + '</a>, ' + safe(document.body.dataset.week);
    spots[0].innerHTML = says;
    var right = top.slice().sort(function (a, b) { return (a.ai || 999) - (b.ai || 999) || a.real - b.real; });
    var cls = function (c) { return c.ai ? 'on' : 'off'; };
    var lines = miss.concat(hit).map(function (c) {
      return "<line x1='0' y1='" + (top.indexOf(c) * 2 + 1) + "' x2='100' y2='" + (right.indexOf(c) * 2 + 1) + "' class='" + cls(c) + "'/>";
    }).join('');
    spots[1].innerHTML = "<div class='slope'><div class='sb'><div><p class='sh'>실제로 많이 딴 순위</p><ol>" + top.map(function (c, i) {
      return "<li class='" + cls(c) + "'>" + link(c) + "<b class='num'>" + (i + 1) + '</b><span>' + safe(c.name) + "</span></a><span class='sr'>" + by + ' 언급 ' + (c.ai ? c.ai + '위' : '없음') + '</span></li>';
    }).join('') + "</ol></div><svg viewBox='0 0 100 " + top.length * 2 + "' preserveAspectRatio='none' style='--n:" + top.length + "' aria-hidden='true'>" + lines +
      "</svg><div><p class='sh'>" + by + " 답변 속 순위</p><ul>" + right.map(function (c) {
        return "<li class='" + cls(c) + "'>" + (c.ai ? "<a href='" + safe(c.src) + "'>" : '') + "<b class='num'>" + (c.ai || '없음') + '</b><span>' + safe(c.name) + '</span>' + (c.ai ? '</a>' : '') + '</li>';
      }).join('') + "</ul></div></div><p class='sl'><i class='on'></i>" + by + " 답변에 나옴<i class='off'></i>나오지 않음</p><p class='srcl'>" + from + '</p></div>';
    function picks(xs, main) {
      return "<ul class='picks'>" + xs.slice(0, 3).map(function (c) {
        var real = "<span class='pr" + (main === 'real' ? ' main' : '') + "'><small>실제 취득</small><b class='num'>" + c.real + '위</b></span>';
        var say = "<span class='pr" + (main === 'ai' ? ' main' : '') + "'><small>" + by + " 언급</small><b class='num'>" + (c.ai ? c.ai + '위' : '없음') + '</b></span>';
        return '<li>' + link(c) + "<span class='pn'><b>" + safe(c.name) + "</b><small class='num'>" + c.n.toLocaleString() + '명 취득</small></span>' + (main === 'real' ? real + say : say + real) + '</a></li>';
      }).join('') + '</ul></section>';
    }
    var out = '', neun = by === 'AI' || by === 'ChatGPT' || by === 'Claude' || by === 'Gemini' || /개요$/.test(by) ? '는' : '은';
    if (miss.length) out += "<section class='box'><h2>" + peer + ' 많이 땄는데 ' + by + neun + " 말하지 않은 자격증</h2><p class='rule'>" + age + ' 취득 10위 안, ' + askName(q) + '의 최근 4주 답변에 없음<br>' + from + '</p>' + picks(miss, 'real');
    if (only.length) out += "<section class='box'><h2>" + by + neun + ' 말했는데 ' + peer + " 덜 딴 자격증</h2><p class='rule'>" + askName(q) + '의 답변에 나왔지만 ' + age + ' 취득은 10위 밖<br>' + from + '</p>' + picks(only, 'ai');
    spots[2].innerHTML = out ? "<div class='duo'>" + out + '</div>' : '';
  }
  function loadAnswers(done) {
    if (answers) return done(answers);
    fetch(root + 'answers.json?v=' + (document.body.dataset.ver || '')).then(function (r) { if (!r.ok) throw r; return r.json(); })
      .then(function (j) { answers = j; }).catch(function () {}).then(function () { done(answers); });
  }
  if (aiSel) {
    var wantAi = new URLSearchParams(location.search).get('ai');
    if (wantAi && document.querySelector('#ai option[value="' + CSS.escape(wantAi) + '"]')) aiSel.value = wantAi;
    aiSel.addEventListener('change', function () { keepAi(); recast(); });
    askSel.addEventListener('change', recast);
    document.addEventListener('click', function (e) {
      var a = e.target.closest('.ais a');
      if (a) {
        e.preventDefault(); aiSel.value = a.dataset.ai; askSel.value = askOf(curAge()); keepAi(); recast();
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
    });
  }
  function keepAi() {  //고른 AI를 주소에 남겨 그대로 공유할 수 있게
    var u = new URL(location.href);
    if (aiSel.value === 'all') u.searchParams.delete('ai'); else u.searchParams.set('ai', aiSel.value);
    history.replaceState(null, '', u);
  }

  if (document.getElementById('me') && new URLSearchParams(location.search).get('age')) {
    var old = new URLSearchParams(location.search), oldAge = old.get('age');
    if (/^\d0대$|^전체$/.test(oldAge)) location.replace('age/' + (oldAge === '전체' ? 'all' : parseInt(oldAge, 10)) + '.html' + (old.get('ai') ? '?ai=' + encodeURIComponent(old.get('ai')) : ''));
  }

  //나이대 탭 (주소 ?age= → 지난 선택 → 기본값 순)
  var radios = document.querySelectorAll('.tabs input[name=age]');
  //다른 나이대는 고를 때 그 나이대 쪽에서 가져옴 (첫 화면을 가볍게)
  var onAge = /\/age\//.test(location.pathname), asking = null;
  function ageFile(age) { return root + 'age/' + (age === '전체' ? 'all' : parseInt(age, 10)) + '.html'; }
  function bring(age, done) {
    if (document.querySelector('.psay[data-age="' + age + '"]')) return done(true);
    var slow = setTimeout(function () { toast(age + ' 자료를 불러오는 중입니다.'); }, 400);
    fetch(ageFile(age) + '?v=' + (document.body.dataset.ver || '')).then(function (x) { if (!x.ok) throw x; return x.text(); }).then(function (t) {
      new DOMParser().parseFromString(t, 'text/html').querySelectorAll('.panel').forEach(function (p) {
        p.hidden = true;
        p.querySelectorAll('a[href^="../"]').forEach(function (a) { a.setAttribute('href', root + a.getAttribute('href').slice(3)); });
        var kind = p.classList[1], same = document.querySelectorAll('.' + kind);
        same[same.length - 1].after(document.importNode(p, true));
      });
      return true;
    }).catch(function () { return false; }).then(function (ok) { clearTimeout(slow); done(ok); });
  }
  function choose(age, push) {
    var r = document.querySelector('.tabs input[value="' + age + '"]');
    if (!r || r.disabled) return false;
    r.checked = true; asking = age;
    bring(age, function (ok) {
      if (asking !== age) return;
      if (ok) { show(age, push); return; }
      toast('이 나이대 자료를 불러오지 못했습니다. 잠시 뒤 다시 골라 주세요.');
      var now = document.querySelector('.psay:not([hidden])').dataset.age;
      document.querySelector('.tabs input[value="' + now + '"]').checked = true;
    });
    return true;
  }
  function show(age, push) {
    document.querySelectorAll('.panel').forEach(function (p) { p.hidden = p.dataset.age !== age; });
    document.querySelectorAll('.omr a[data-age]').forEach(function (a) { a.classList.toggle('cur', a.dataset.age === age); });
    if (askSel) askSel.value = askOf(age);
    recast();
    put(AGEKEY, age);
    if (push !== false && history.replaceState) {
      var u = new URL(onAge ? ageFile(age) : location.href, location.href); if (!onAge) u.searchParams.set('age', age); history.replaceState(null, '', u);
    }
    view(get(VIEWKEY, 'cards')); paint();
    apply(); if (ready) situ();
  }

  //검색·정렬·더 보기 (보이는 나이대 칸에만 적용)
  var open = false, ready = false;
  function apply() {
    var list = document.querySelector('.panel:not([hidden]) .grid'); if (!list) return;
    var p = list.closest('.panel');
    var q = p.querySelector('.q'), sortSel = p.querySelector('.sort');
    var key = sortSel ? sortSel.value : 'peer', words = q ? q.value.trim().toLowerCase() : '';
    var items = Array.prototype.slice.call(list.querySelectorAll('.card'));
    items.sort(function (a, b) {
      if (key === 'gap') return (+b.dataset.gap - +a.dataset.gap) || (+a.dataset.peer - +b.dataset.peer);
      if (key === 'ai') return (+a.dataset.ai - +b.dataset.ai) || (+a.dataset.peer - +b.dataset.peer);
      if (key === 'name') return a.dataset.name.localeCompare(b.dataset.name, 'ko');
      return +a.dataset.peer - +b.dataset.peer;
    });
    var n = +list.dataset.show, shown = 0, hit = 0;
    items.forEach(function (li) {
      list.appendChild(li);
      var match = !words || li.dataset.name.toLowerCase().indexOf(words) >= 0;
      if (match) hit++;
      var show = match && (open || words || shown < n);
      if (show) shown++;
      li.classList.toggle('hide', !show);
    });
    var none = p.querySelector('.nohit'); if (none) none.hidden = hit > 0 || !items.length;
    var more = p.querySelector('.more');
    if (more) {
      more.hidden = !!words;
      more.textContent = open ? '접기' : '나머지 ' + more.dataset.n + '개 더 보기';
    }
  }
  document.addEventListener('input', function (e) { if (e.target.matches('.q')) apply(); });
  document.addEventListener('change', function (e) { if (e.target.matches('.sort')) apply(); });
  document.addEventListener('click', function (e) {
    var v = e.target.closest('.views button');
    if (v) view(v.dataset.view);
    if (e.target.closest('.more')) { open = !open; apply(); }
  });

  //카드·목록 보기
  function view(v) {
    document.querySelectorAll('.grid').forEach(function (g) { g.classList.toggle('list', v === 'list'); });
    document.querySelectorAll('.views button').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.view === v); });
    put(VIEWKEY, v);
  }
  view(get(VIEWKEY, 'cards'));

  if (radios.length) {
    radios.forEach(function (r) { r.addEventListener('change', function () { choose(r.value); }); });
    var want = onAge ? document.querySelector('.tabs input:checked').value : new URLSearchParams(location.search).get('age'), last = get(AGEKEY, null);
    if (!(want && choose(want, false)) && !(last && choose(last, false))) {
      var on = document.querySelector('.tabs input:checked'); if (on) choose(on.value, false);
    }
    document.querySelectorAll('.omr a[data-age]').forEach(function (a) {
      a.addEventListener('click', function (e) {
        e.preventDefault();
        if (choose(a.dataset.age)) window.scrollTo({ top: 0, behavior: 'smooth' });
      });
    });
  }

  //수험표 D-day
  document.querySelectorAll('.ticket .dd').forEach(function (b) {
    //빌드한 날이 아니라 보는 날 기준으로 상태를 다시 계산
    var s = b.dataset.start, e = b.dataset.end || s, x = b.dataset.exam, xe = b.dataset.examend || x;
    if (s && daysUntil(s) > 0) b.textContent = '접수 D-' + daysUntil(s);
    else if (s && daysUntil(e) >= 0) b.textContent = '접수 중 · 마감 D-' + daysUntil(e);
    else if (x && daysUntil(x) > 0) b.textContent = '접수 종료 · 시험 D-' + daysUntil(x);
    else if (x && daysUntil(xe) >= 0) b.textContent = '시험 기간';
    else b.textContent = '종료';
  });

  //캘린더 파일
  function ics(s) {
    function d(v) { return v.replace(/-/g, ''); }
    function next(v) {  //한국 시간 기준 다음 날 (toISOString은 UTC라 하루 밀림)
      var x = new Date(v + 'T00:00:00'); x.setDate(x.getDate() + 1);
      return x.getFullYear() + ('0' + (x.getMonth() + 1)).slice(-2) + ('0' + x.getDate()).slice(-2);
    }
    var ev = [];
    if (s.recv_start) ev.push([s.name + ' 원서접수', s.recv_start, s.recv_end || s.recv_start]);
    if (s.exam_start) ev.push([s.name + ' 시험', s.exam_start, s.exam_end || s.exam_start]);
    var body = ev.map(function (x, i) {
      return ['BEGIN:VEVENT', 'UID:' + d(x[1]) + i + '-' + encodeURIComponent(s.name) + '@cert-radar',
        'DTSTAMP:' + new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z',
        'DTSTART;VALUE=DATE:' + d(x[1]), 'DTEND;VALUE=DATE:' + next(x[2]),
        'SUMMARY:' + x[0], 'DESCRIPTION:' + s.round + ' (큐넷 www.q-net.or.kr)',
        'BEGIN:VALARM', 'ACTION:DISPLAY', 'DESCRIPTION:' + x[0] + ' 3일 전', 'TRIGGER:-P3D', 'END:VALARM',
        'BEGIN:VALARM', 'ACTION:DISPLAY', 'DESCRIPTION:' + x[0] + ' 당일', 'TRIGGER:PT9H', 'END:VALARM',
        'END:VEVENT'].join('\r\n');
    }).join('\r\n');
    return 'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//cert-radar//KO\r\n' + body + '\r\nEND:VCALENDAR\r\n';
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest('.ics'); if (!b) return;
    var s = JSON.parse(b.dataset.s), a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([ics(s)], { type: 'text/calendar' }));
    a.download = s.name + '.ics';
    a.click();
    toast('캘린더 파일을 받았습니다. 파일을 열면 일정에 추가됩니다.');
  });

  //링크 공유
  document.querySelectorAll('.share').forEach(function (b) {
    b.addEventListener('click', function () {
      if (navigator.share) { navigator.share({ title: document.title, url: location.href }).catch(function () {}); return; }
      (navigator.clipboard ? navigator.clipboard.writeText(location.href) : Promise.reject())
        .then(function () { toast('링크를 복사했습니다.'); }, function () { toast('주소창의 링크를 복사해 주세요.'); });
    });
  });


  //오래된 데이터 알림
  var built = document.body.dataset.built;


  //보관 목록과 D-day (자격증 정보는 certs.json에서 읽음)
  var certs = null;
  function loadCerts(done) {
    if (certs) return done(certs);
    fetch(root + 'certs.json?v=' + (document.body.dataset.ver || '')).then(function (r) { if (!r.ok) throw r; return r.json(); })
      .then(function (j) { certs = j; done(j); })
      .catch(function () { done(null); });
  }

  function showDday() {
    var box = document.getElementById('dday'), saved = getSaved();
    if (!box) return;
    if (!saved.length) { box.hidden = true; return; }
    loadCerts(function (all) {
      if (!all) return;
      var mine = saved.map(function (code) { return all[code] && { code: code, c: all[code], s: nextRound(all[code]) }; }).filter(Boolean);
      if (!mine.length) return;
      var soon = mine.filter(function (x) { return x.s; }).sort(function (a, b) { return a.s.recv_start.localeCompare(b.s.recv_start); })[0];
      var moved = mine.filter(function (x) { return x.c.was && x.c.now && x.c.was !== x.c.now; })
        .sort(function (a, b) { return Math.abs(b.c.was - b.c.now) - Math.abs(a.c.was - a.c.now); })[0];
      box.innerHTML = '';
      var line = soon ? soon.c.name + ' 원서접수 ' + label(soon.s) + ' (' + soon.s.recv_start + ')'
        : moved ? moved.c.name + ' AI 언급, 지난주 ' + moved.c.was + '위에서 이번 주 ' + moved.c.now + '위'
        : '이번 주에는 순위가 바뀐 자격증이 없습니다.';
      var a = el('a', null, '보관함 보기'); a.href = root + 'saved.html';
      box.append(el('b', null, '보관한 자격증 ' + mine.length + '개'), el('span', null, line), a); box.hidden = false;
    });
  }

  function el(tag, cls, text) { var x = document.createElement(tag); if (cls) x.className = cls; if (text != null) x.textContent = text; return x; }
  function showSaved() {
    var list = document.getElementById('savedList'), saved = getSaved();
    if (!saved.length) { list.innerHTML = '<li class="empty">보관한 자격증이 없습니다. 카드 오른쪽 위 책갈피를 눌러 보관하세요.</li>'; return; }
    list.innerHTML = '<li class="empty">불러오는 중입니다.</li>';
    loadCerts(function (all) {
      if (!all) { list.innerHTML = '<li class="empty">자격증 정보를 불러오지 못했습니다. 잠시 뒤 새로고침해 주세요.</li>'; return; }
      list.innerHTML = '';
      saved.forEach(function (code) {
        var c = all[code];
        if (!c) return;
        var s = nextRound(c), li = el('li', 'card');
        var top = el('div', 'ctop'), rk = el('span', 'rk num', s ? label(s) : '일정 확인 필요');
        var btn = el('button', 'save'); btn.dataset.code = code; btn.setAttribute('aria-label', c.name + ' 보관함에서 빼기');
        top.append(rk, btn);
        var a = el('a', 'cname', c.name); a.href = root + 'cert/' + code + '.html';
        var when = el('p', 'bigcap', s ? '원서접수 ' + s.recv_start + ' ~ ' + (s.recv_end || '') : '다음 접수일은 큐넷에서 확인하세요.');
        var foot = el('p', 'rule', (c.recv ? '20대 취득 ' + c.recv.toLocaleString() + '명 · ' : '') + (c.ai ? 'AI 언급 ' + c.ai + '위' : 'AI 언급 없음'));
        li.append(top, a, when, foot); list.append(li);
      });
      if (!list.children.length) list.innerHTML = '<li class="empty">보관한 자격증 정보가 이번 주 목록에 없습니다.</li>';
      paint();
    });
  }

  //내 상황으로 좁혀 보기
  var SITKEY = 'cert-radar-situ';
  function curAge() { var r = document.querySelector('.tabs input:checked'); return r ? r.value : '20대'; }
  function aiText(c) { return c.ai ? 'AI 언급 ' + c.ai + '위' : 'AI 언급 없음'; }
  function situ() {
    var box = document.getElementById('situ'); if (!box) return;
    var pick = {}, age = curAge();
    box.querySelectorAll('select').forEach(function (x) { pick[x.dataset.k] = x.value; });
    put(SITKEY, JSON.stringify(pick));
    box.querySelector('.agenow').textContent = age === '전체' ? '사람들이' : age + '가';
    box.querySelectorAll('.tries button').forEach(function (b) {
      b.setAttribute('aria-pressed', b.dataset.group === pick.group && b.dataset.goal === pick.goal);
    });
    var list = box.querySelector('.situlist'), sum = box.querySelector('.situsum');
    //조건을 고르기 전에는 아래 전체 순위와 같은 목록이 되므로 보여 주지 않음
    if (!pick.group && !pick.goal && !pick.when) { list.innerHTML = ''; sum.hidden = true; return; }
    loadCerts(function (all) {
      list.innerHTML = ''; sum.hidden = false;
      if (!all) { sum.textContent = '자격증 정보를 불러오지 못했습니다. 잠시 뒤 새로고침해 주세요.'; return; }
      var rows = [];
      Object.keys(all).forEach(function (code) {
        var c = all[code], a = (c.ages || {})[age] || {}, skill = /기능사$/.test(c.name);
        if (!a.rank || (pick.group && c.group !== pick.group)) return;
        if (pick.goal === 'spec' && (skill || !/(기사|2급|1급)$/.test(c.name.replace(/\(.*\)$/, '')))) return;
        if (pick.goal === 'skill' && !skill) return;
        var s = nextRound(c);
        if (pick.when && (!s || daysUntil(s.recv_start) > +pick.when)) return;
        rows.push({ code: code, c: c, a: a, s: s });
      });
      rows.sort(function (x, y) { return x.a.rank - y.a.rank; });
      if (!rows.length) { sum.textContent = '조건에 맞는 자격증이 없습니다. 조건을 하나 풀거나 나이대를 바꿔 보세요.'; return; }
      sum.textContent = '조건에 맞는 자격증 ' + rows.length + '개' + (rows.length > 3 ? ' 가운데 취득자가 많은 3개' : '');
      rows.slice(0, 3).forEach(function (r, i) {
        var li = el('li'), a = el('a'); a.href = root + 'cert/' + r.code + '.html';
        var reason;
        if (!r.a.ai) reason = 'AI 답변에는 나오지 않은 자격증입니다.';
        else if (r.a.ai - r.a.rank >= 10) reason = '취득 순위에 비해 AI 언급은 적은 편입니다.';
        else if (r.a.rank - r.a.ai >= 10) reason = '취득 순위에 비해 AI 언급이 많은 편입니다.';
        else reason = '취득 순위와 AI 언급 순위가 비슷합니다.';
        a.append(el('span', 'sno num', String(i + 1)), el('b', 'sname', r.c.name), el('span', 'scnt num', r.a.n.toLocaleString() + '명 취득'));
        var dl = el('dl');
        [['실제 취득', r.a.rank + '위'], ['AI 언급', r.a.ai ? r.a.ai + '위' : '없음']].forEach(function (x) {
          var w = el('div'); w.append(el('dt', null, x[0]), el('dd', 'num', x[1])); dl.append(w);
        });
        a.append(dl, el('span', 'sreason', reason));
        if (r.s) a.append(el('span', 'swhen', '원서접수 ' + label(r.s)));
        li.append(a); list.append(li);
      });
    });
  }
  (function () {
    var box = document.getElementById('situ'); if (!box) return;
    var saved = {}; try { saved = JSON.parse(get(SITKEY, '{}')); } catch (e) {}
    function set(x, v) { x.value = v; if (x.selectedIndex < 0) x.value = ''; }
    box.querySelectorAll('select').forEach(function (x) {
      if (saved[x.dataset.k] != null) set(x, saved[x.dataset.k]);
      x.addEventListener('change', situ);
    });
    box.querySelectorAll('.tries button').forEach(function (b) {
      b.addEventListener('click', function () {
        var on = b.getAttribute('aria-pressed') === 'true';
        box.querySelectorAll('select').forEach(function (x) { set(x, on ? '' : (b.dataset[x.dataset.k] || '')); });
        situ();
      });
    });
    ready = true; situ();
  })();

  //응시 확인: 고른 조건으로 판정표를 읽어 다시 그림
  (function () {
    var box = document.getElementById('me'); if (!box) return;
    var MEKEY = 'cert-radar-me', keys = ['edu', 'field', 'career', 'have'], open = false, rules = null, turn = 0;
    var list = document.getElementById('exams'), all = document.getElementById('allx'), first = {};
    var MARK = { ok: '볼 수 있음', soon: '3월부터', ask: '확인 필요', no: '아직' };
    var onWho = /\/who\//.test(location.pathname);
    function md(d) { return +d.slice(5, 7) + '월 ' + +d.slice(8) + '일'; }
    function days(s) { return md(s.recv_start) + '~' + (s.recv_start.slice(0, 7) === s.recv_end.slice(0, 7) ? +s.recv_end.slice(8) + '일' : md(s.recv_end)); }
    function no(s) { var m = /제(\d+)회/.exec(s.round); return m ? m[1] : ''; }
    function round(c, from) {  //접수가 남았고 응시자격 기준일이 from 뒤인 첫 회차
      return c.rounds.filter(function (s) { return daysUntil(s.recv_end) >= 0 && (s.base || s.exam_end || '') >= from; })
        .sort(function (a, b) { return a.recv_start.localeCompare(b.recv_start); })[0];
    }
    function near(best, edu, j) {
      var box = document.getElementById('near'), p = el('p', 'nt'); box.innerHTML = ''; box.append(p);
      if (!best) { p.textContent = '고른 조건으로 접수할 수 있는 다음 회차가 아직 공고되지 않았습니다.'; return; }
      var c = best.c, s = best.s;
      p.append(el('b', null, c.name));
      if (best.st === 'soon') p.append(', 지금은 안 되지만 ' + no(s) + '회는 볼 수 있습니다. 원서접수는 ', el('b', 'num', days(s)), '이고, 응시자격은 ' + md(s.base || s.exam_end) + ' 기준이라 그때 ' + j.up[edu] + '이면 됩니다.');
      else p.append(' ' + no(s) + '회 원서접수는 ', el('b', 'num', days(s)), '입니다.');
      var row = el('div', 'next'), cal = el('button', 'btn ics', '접수일 캘린더에 넣기'), keep = el('button', 'btn save', '보관함에 넣기');
      cal.type = keep.type = 'button'; cal.dataset.s = JSON.stringify(Object.assign({ name: c.name }, s)); keep.dataset.code = c.code;
      row.append(cal, keep); box.append(row); paint();
    }
    function sel(k) { return document.getElementById(k); }
    keys.forEach(function (k) { first[k] = sel(k).value; });
    function load(done) {
      if (rules) return done(rules);
      var slow = setTimeout(function () { toast('응시 기준을 불러오는 중입니다.'); }, 400);
      fetch(root + 'check.json?v=' + (document.body.dataset.ver || '')).then(function (r) { if (!r.ok) throw r; return r.json(); })
        .then(function (j) { rules = j; }).catch(function () {}).then(function () { clearTimeout(slow); done(rules); });
    }
    function fold() {
      Array.prototype.forEach.call(list.children, function (li, i) { li.classList.toggle('hide', !open && i >= 8); });
      all.textContent = open ? '접기' : '나머지 ' + all.dataset.n + '개 보기'; all.setAttribute('aria-expanded', open);
    }
    function run() {
      var me = {}, mine = ++turn; keys.forEach(function (k) { me[k] = sel(k).value; });
      load(function (j) {
        if (mine !== turn) return;
        if (!j) { keys.forEach(function (k) { sel(k).value = first[k]; }); toast('응시 기준을 불러오지 못했습니다. 잠시 뒤 다시 골라 주세요.'); return; }
        put(MEKEY, JSON.stringify(me));
        var n = { ok: 0, soon: 0, ask: 0, no: 0 }, picks = [];
        list.innerHTML = '';
        j.certs.forEach(function (c) {
          var r = j.rules[[c.level, me.edu, me.career, me.have, c.group === me.field ? 1 : 0].join('|')], li = el('li', r[0]);
          n[r[0]]++;
          var a = el('a'); a.href = root + 'cert/' + c.code + '.html'; a.append(el('b', null, c.name), el('span', 'why', j.texts[r[1]]));
          var s = r[0] === 'no' ? null : round(c, j.from[r[2]]);
          if (s) a.append(el('span', 'nxt num', no(s) + '회 원서접수 ' + days(s)));
          else if (c.always && r[0] === 'ok') a.append(el('span', 'nxt', '연중 상시시험, 큐넷에서 접수'));
          if (s && (r[0] === 'ok' || r[0] === 'soon')) picks.push({ c: c, s: s, st: r[0], k: [r[0] !== 'soon', c.level === '없음', c.group !== me.field, s.recv_start, -c.n] });
          var src = el('a', 'srcn num', '답변 ' + c.n + '편'); src.href = c.src;
          li.append(el('span', 'mk', MARK[r[0]]), a, src); list.append(li);
        });
        fold();
        picks.sort(function (a, b) { for (var i = 0; i < 5; i++) if (a.k[i] !== b.k[i]) return a.k[i] < b.k[i] ? -1 : 1; return 0; });
        near(picks[0], me.edu, j);
        var big = document.getElementById('okn'); big.textContent = n.ok; big.append(el('small', null, '/' + j.certs.length));
        var rest = [n.soon ? '3월부터 ' + n.soon + '개' : '', n.ask ? '확인 필요 ' + n.ask + '개' : '', n.no ? '아직 ' + n.no + '개' : ''].filter(Boolean).join(', ');
        document.getElementById('oks').textContent = 'AI가 말한 국가기술자격 ' + j.certs.length + '개 중 ' + n.ok + '개를 지금 볼 수 있습니다.' + (rest ? ' 나머지는 ' + rest + '입니다.' : '');
        var names = j.certs.filter(function (c) { return c.level !== '없음'; }).slice(0, 3).map(function (c) { return c.name; }).join(', ');
        document.getElementById('askt').textContent = '나는 ' + j.edu[me.edu] + '이고 전공(경력) 분야는 ' + me.field + '야. 관련 실무 경력은 ' +
          (me.career === '0' ? '없어' : me.career === '4' ? '4년 이상이야' : me.career + '년이야') + '. 가진 국가기술자격은 ' +
          (me.have === '0' ? '없어' : sel('have').selectedOptions[0].text + '야') + '. ' + names + ' 시험을 지금 볼 수 있는지, 못 보면 언제부터 볼 수 있는지 큐넷 응시자격 기준으로 알려 줘.';
      });
    }
    keys.forEach(function (k) { sel(k).addEventListener('change', run); });
    all.addEventListener('click', function () { open = !open; fold(); });
    document.getElementById('copyask').addEventListener('click', function () {
      var t = document.getElementById('askt').textContent;
      (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject())
        .then(function () { toast('질문을 복사했습니다. 쓰는 AI에 붙여넣으세요.'); }, function () { toast('질문을 길게 눌러 복사해 주세요.'); });
    });
    document.getElementById('sendme').addEventListener('click', function () {
      var q = keys.map(function (k) { return k + '=' + encodeURIComponent(sel(k).value); }).join('&');
      var u = new URL(root + 'index.html?' + q, location.href).href;
      (navigator.clipboard ? navigator.clipboard.writeText(u) : Promise.reject())
        .then(function () { toast('고른 조건이 담긴 링크를 복사했습니다.'); }, function () { toast('링크를 복사하지 못했습니다. 주소창에서 복사해 주세요.'); });
    });
    try {  //받은 링크의 조건이 먼저, 없으면 지난번 조건 그대로 (학력별 쪽은 그 학력 그대로)
      var link = new URLSearchParams(location.search), was = link.get('edu') ? {} : onWho ? null : JSON.parse(get(MEKEY, 'null'));
      if (link.get('edu')) keys.forEach(function (k) { was[k] = link.get(k) || first[k]; });
      if (was) { keys.forEach(function (k) { sel(k).value = was[k]; if (sel(k).selectedIndex < 0) sel(k).value = first[k]; }); run(); }
    } catch (e) {}
  })();

  //지금 보는 구역을 위쪽 메뉴에 표시
  (function () {
    var links = Array.prototype.slice.call(document.querySelectorAll('.bar nav a')), home = document.querySelector('.hero');
    if (!home) return;
    //지금 쪽에 있는 구역만 따라감 (나이대 쪽은 '또래 순위'가 첫 구역)
    var here = links.filter(function (a) { return onAge ? /\/age\//.test(a.pathname) : a.pathname === location.pathname || a.pathname === location.pathname + 'index.html'; });
    var spots = here.map(function (a) { return { a: a, el: a.hash ? document.getElementById(a.hash.slice(1)) : null }; })
      .filter(function (x) { return x.el; });
    var first = here.filter(function (a) { return !a.hash; })[0] || links[0], wait = false;
    function mark() {
      wait = false;
      var now = first, line = innerHeight * 0.35;
      spots.forEach(function (x) { if (x.el.getBoundingClientRect().top <= line) now = x.a; });
      if (spots.length && innerHeight + scrollY >= document.documentElement.scrollHeight - 4) now = spots[spots.length - 1].a;
      links.forEach(function (a) {
        a.classList.toggle('on', a === now);
        if (a === now) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
      });
    }
    addEventListener('scroll', function () { if (!wait) { wait = true; requestAnimationFrame(mark); } }, { passive: true });
    mark();
  })();

  //두 자격증 비교
  (function () {
    var box = document.getElementById('cmp'); if (!box) return;
    var A = document.getElementById('ca'), B = document.getElementById('cb'), G = document.getElementById('cage');
    var p = new URLSearchParams(location.search);
    if (p.get('a')) A.value = p.get('a');
    if (p.get('b')) B.value = p.get('b');
    if (p.get('age')) G.value = p.get('age');
    function col(code, all, age, other) {
      var c = all[code], a = c.ages[age] || {}, o = other ? (all[other].ages[age] || {}) : {};
      var s = nextRound(c), d = el('section', 'box ccol');
      var h = el('a', 'cname', c.name); h.href = root + 'cert/' + code + '.html';
      d.append(el('p', 'kicker', c.field || c.grade), h);
      var big = el('p', 'bignum num', (a.n || 0).toLocaleString()); big.append(el('small', null, '명'));
      if (other && a.n > (o.n || 0)) big.classList.add('win');
      d.append(big, el('p', 'bigcap', age + ' 취득자 수'));
      var dl = el('dl', 'stats');
      [['AI 언급 순위', c.ai ? c.ai + '위' : '언급 없음'], [age + ' 취득 순위', a.rank ? a.rank + '위' : '-'],
       ['전체 취득자', ((c.ages['전체'] || {}).n || 0).toLocaleString() + '명']].forEach(function (x) {
        var w = el('div'); w.append(el('dt', null, x[0]), el('dd', 'num', x[1])); dl.append(w);
      });
      d.append(dl);
      var bars = el('ol', 'cbars'), top = 1;
      Object.keys(c.ages).forEach(function (k) { if (k !== '전체') top = Math.max(top, c.ages[k].n || 0); });
      Object.keys(c.ages).forEach(function (k) {
        if (k === '전체') return;
        var v = c.ages[k].n || 0, li = el('li', k === age ? 'cur' : '');
        var bar = el('span', 'bar'), fill = el('i'); fill.style.width = Math.max(1, Math.round(v / top * 100)) + '%'; bar.append(fill);
        li.append(el('span', 'lab num', k), bar, el('span', 'val num', v < 10 ? '자료 부족' : v.toLocaleString()));
        bars.append(li);
      });
      d.append(el('h3', null, '나이대별 취득'), bars);
      d.append(el('p', 'rule', s ? '다음 원서접수 ' + s.recv_start + ' (' + label(s) + ')' : '다음 접수일은 큐넷에서 확인하세요.'));
      return d;
    }
    function draw() {
      var u = new URL(location.href);
      ['a', 'b', 'age'].forEach(function (k, i) { var v = [A, B, G][i].value; if (v) u.searchParams.set(k, v); else u.searchParams.delete(k); });
      history.replaceState(null, '', u);
      if (!A.value || !B.value) { box.innerHTML = '<p class="empty">비교할 자격증 두 개를 골라 주세요.</p>'; return; }
      loadCerts(function (all) {
        if (!all) { box.innerHTML = '<p class="empty">자격증 정보를 불러오지 못했습니다.</p>'; return; }
        box.innerHTML = '';
        //한 줄 결론: 취득자 수와 AI 언급 순위를 각각 비교
        var a = all[A.value], b = all[B.value], g = G.value;
        var na = ((a.ages[g] || {}).n || 0), nb = ((b.ages[g] || {}).n || 0);
        var line = '';
        if (na && nb && na !== nb) {
          var big = na > nb ? a : b, small = na > nb ? b : a, r = Math.max(na, nb) / Math.min(na, nb);
          line = g + ' 취득자는 ' + iga(big.name) + ' ' + iga(small.name, 1) + '보다 ' + Math.abs(na - nb).toLocaleString() + '명 많습니다' + (r >= 1.95 ? '(' + r.toFixed(1) + '배)' : '') + '. ';
        }
        if (a.ai && b.ai) line += 'AI 언급 순위는 ' + iga(a.ai < b.ai ? a.name : b.name) + ' 더 높습니다(' + Math.min(a.ai, b.ai) + '위 대 ' + Math.max(a.ai, b.ai) + '위).';
        else if (a.ai || b.ai) line += 'AI 답변에는 ' + (a.ai ? a.name : b.name) + '만 나옵니다.';
        else line += '두 자격증 모두 AI 답변에는 나오지 않습니다.';
        var sum = el('p', 'cmpline', line); sum.style.gridColumn = '1 / -1';
        box.append(sum, col(A.value, all, G.value, B.value), col(B.value, all, G.value, A.value));
      });
    }
    [A, B, G].forEach(function (x) { x.addEventListener('change', draw); });
    draw();
  })();

  paint();
  showDday();
  if (document.getElementById('savedList')) showSaved();
})();
