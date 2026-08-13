/* Thin API client. All storage/processing lives on the server (§0);
   this file only performs HTTP calls and holds no business logic. */
(function (global) {
  'use strict';

  async function request(method, path, body, options) {
    options = options || {};
    const init = {
      method,
      credentials: 'same-origin',
      headers: {},
    };

    if (body instanceof FormData) {
      init.body = body;                         // let the browser set the boundary
    } else if (body !== undefined && body !== null) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }

    const response = await fetch(path, init);
    const text = await response.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = { raw: text }; }

    if (!response.ok) {
      const err = new Error(extractMessage(data, response.status));
      err.status = response.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  /* The API speaks English. Return the messages directly now that we want English UI. */
  function translate(message) {
    return message;
  }

  /* FastAPI returns either {detail: "..."} or {detail: [{msg, loc}]} */
  function extractMessage(data, status) {
    if (!data) return 'Error ' + status;
    const d = data.detail;
    if (typeof d === 'string') return translate(d);
    if (Array.isArray(d)) {
      return d.map(function (item) { return translate(item.msg || ''); })
        .filter(Boolean).join('; ') || ('Error ' + status);
    }
    return 'Error ' + status;
  }

  const API = {
    // auth
    register: (email, password) => request('POST', '/api/auth/register', { email, password }),
    login: (email, password) => request('POST', '/api/auth/login', { email, password }),
    logout: () => request('POST', '/api/auth/logout'),
    me: () => request('GET', '/api/auth/me'),

    // sections
    listSections: () => request('GET', '/api/v1/sections'),
    createSection: (payload) => request('POST', '/api/v1/sections', payload),
    getSection: (id) => request('GET', '/api/v1/sections/' + id),
    updateSection: (id, payload) => request('PATCH', '/api/v1/sections/' + id, payload),
    deleteSection: (id) => request('DELETE', '/api/v1/sections/' + id),

    // files
    uploadFile: (sectionId, file) => {
      const fd = new FormData();
      fd.append('file', file);
      return request('POST', '/api/v1/sections/' + sectionId + '/files', fd);
    },
    createNote: (sectionId, title, content) =>
      request('POST', '/api/v1/sections/' + sectionId + '/notes', { title, content }),
    getFile: (sectionId, fileId) =>
      request('GET', '/api/v1/sections/' + sectionId + '/files/' + fileId),
    updateFile: (sectionId, fileId, payload) =>
      request('PATCH', '/api/v1/sections/' + sectionId + '/files/' + fileId, payload),
    reprocessFile: (sectionId, fileId) =>
      request('POST', '/api/v1/sections/' + sectionId + '/files/' + fileId + '/reprocess'),
    deleteFile: (sectionId, fileId) =>
      request('DELETE', '/api/v1/sections/' + sectionId + '/files/' + fileId),

    // developer
    listKeys: () => request('GET', '/api/v1/keys'),
    createKey: (name, scoped) =>
      request('POST', '/api/v1/keys', { name, scoped_section_ids: scoped && scoped.length ? scoped : null }),
    updateKey: (id, payload) => request('PATCH', '/api/v1/keys/' + id, payload),
    revokeKey: (id) => request('POST', '/api/v1/keys/' + id + '/revoke'),
    deleteKey: (id) => request('DELETE', '/api/v1/keys/' + id),
    toolSchemas: () => request('GET', '/api/v1/tool-schemas'),

    // analytics
    usage: (range) => request('GET', '/api/v1/analytics/usage?range=' + (range || 'week')),
    requestHistory: (params) => {
      const q = new URLSearchParams(params || {}).toString();
      return request('GET', '/api/v1/analytics/requests' + (q ? '?' + q : ''));
    },
    topQueries: (range) => request('GET', '/api/v1/analytics/top-queries?range=' + (range || 'month')),

    // playground: exercises the real agent contract with a real key
    searchAs: (apiKey, payload) => fetch('/api/v1/memory/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + apiKey },
      body: JSON.stringify(payload),
    }).then(async (r) => {
      const d = await r.json().catch(() => null);
      if (!r.ok) throw new Error(extractMessage(d, r.status));
      return d;
    }),
  };

  global.API = API;
  global.formatBytes = function (bytes) {
    if (bytes === 0 || bytes == null) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    const i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
    return (bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 1) + ' ' + units[i];
  };
  global.formatDate = function (iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    return d.toLocaleString('en-US', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
  };
})(window);
