/* GameRadar 数据层 v1
 * 读：页面仍用发布时内嵌的快照（快、离线可用、白屏风险为零）
 * 写：直连 Postgres 的 REST 接口（Supabase PostgREST），失败进本地队列，恢复网络后自动补发
 * 未配置 GR_DB 时全部退化为「只写本机」，页面行为和现在完全一致
 */
(function (w) {
  var CFG = w.GR_DB || {};
  var ON = !!(CFG.url && CFG.key);
  var QKEY = 'gr-wq-v1';

  function load() {
    try { return JSON.parse(w.localStorage.getItem(QKEY) || '[]'); } catch (e) { return []; }
  }
  function save(a) {
    try { w.localStorage.setItem(QKEY, JSON.stringify(a)); } catch (e) {}
  }
  function endpoint(table, query) {
    return CFG.url.replace(/\/+$/, '') + '/rest/v1/' + table + (query ? '?' + query : '');
  }
  function headers(json, prefer) {
    var h = {
      apikey: CFG.key,
      Authorization: 'Bearer ' + CFG.key,
      Accept: 'application/json'
    };
    if (json) h['Content-Type'] = 'application/json';
    h.Prefer = prefer || (CFG.prefer !== false ? 'return=representation' : '');
    return h;
  }

  function req(method, table, query, body, prefer) {
    var opt = { method: method, headers: headers(!!body, prefer) };
    if (body) opt.body = JSON.stringify(body);
    return w.fetch(endpoint(table, query), opt).then(function (r) {
      if (!r.ok) {
        return r.text().then(function (t) {
          var err = new Error(method + ' ' + table + ' → ' + r.status + ' ' + t.slice(0, 180));
          err.status = r.status;
          throw err;
        });
      }
      return r.status === 204 ? null : r.json().catch(function () { return null; });
    });
  }

  function enqueue(op) {
    var a = load();
    // 同一行的同一字段反复改，只留最后一次，别在队列里堆 200 条
    a = a.filter(function (x) {
      return !(x.method === op.method && x.table === op.table && x.query === op.query);
    });
    a.push(op);
    if (a.length > 300) a = a.slice(-300);
    save(a);
  }

  function flush() {
    if (!ON) return Promise.resolve({ done: 0, left: load().length });
    var a = load(), left = [], done = 0;
    return a.reduce(function (chain, op) {
      return chain.then(function () {
        return req(op.method, op.table, op.query, op.body).then(
          function () { done++; },
          function (e) {
            // 4xx 是参数问题，重发也没用，直接丢；5xx / 断网才留着
            if (!(e.status && e.status >= 400 && e.status < 500)) left.push(op);
          }
        );
      });
    }, Promise.resolve()).then(function () {
      save(left);
      return { done: done, left: left.length };
    });
  }

  function write(method, table, query, body, prefer) {
    if (!ON) return Promise.resolve({ ok: false, offline: true });
    return req(method, table, query, body, prefer).then(
      function (d) { return { ok: true, data: d }; },
      function (e) {
        if (!(e.status && e.status >= 400 && e.status < 500)) {
          enqueue({ method: method, table: table, query: query, body: body, at: Date.now() });
          return { ok: false, queued: true, error: e.message };
        }
        return { ok: false, error: e.message };
      }
    );
  }

  w.GRDB = {
    on: ON,
    status: function () { return { on: ON, queued: load().length, url: CFG.url || '' }; },
    flush: function () { return flush(); },
    setKeywordStatus: function (id, status) {
      return write('PATCH', 'keywords', 'id=eq.' + id, { status: status });
    },
    patchKeyword: function (id, fields) {
      return write('PATCH', 'keywords', 'id=eq.' + id, fields);
    },
    addProject: function (row) {
      return write('POST', 'projects', '', row);
    },
    // 同一个词只该有一条立项记录，重复确认时按 keyword_id 合并而不是报 409
    upsertProject: function (row) {
      return write('POST', 'projects', 'on_conflict=keyword_id', row,
        'resolution=merge-duplicates,return=representation');
    },
    patchProject: function (id, fields) {
      return write('PATCH', 'projects', 'id=eq.' + id, fields);
    },
    addEvidence: function (row) {
      return write('POST', 'keyword_evidence', '', row);
    },
    saveWeights: function (weights) {
      return write('PATCH', 'settings', 'id=eq.1', { weights: weights });
    },
    setSignalHandled: function (id, handled) {
      return write('PATCH', 'signals', 'id=eq.' + id, {
        handled: handled, handled_at: new Date().toISOString()
      });
    }
  };

  if (ON) {
    w.addEventListener('online', function () { flush(); });
    setTimeout(function () { flush(); }, 1500);
  }
})(window);