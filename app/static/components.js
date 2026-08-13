/* Knowledge Cloud — Premium Component Library v5
   Pure React.createElement (no JSX/Babel) */
(function (global) {
  'use strict';
  const h = React.createElement;
  const { useState, useEffect, useRef, useCallback } = React;

  /* ─── SVG ICON SET ───────────────────────────────────────────────────── */
  function Icon({ name, size = 16, className = '' }) {
    const paths = {
      overview: `M3 3h7v7H3V3zm0 11h7v7H3v-7zm11-11h7v7h-7V3zm0 11h7v7h-7v-7z`,
      sections: `M2 6h20M2 12h20M2 18h20M8 3v18M16 3v18`,
      developer: `M16 18l6-6-6-6M8 6l-6 6 6 6`,
      analytics: `M18 20V10M12 20V4M6 20v-6`,
      check: `M20 6L9 17l-5-5`,
      x: `M18 6L6 18M6 6l12 12`,
      plus: `M12 5v14M5 12h14`,
      search: `M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z`,
      key: `M21 2l-2 2m-7.61 7.61a5.5 5.5 0 11-7.778 7.778 5.5 5.5 0 017.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4`,
      play: `M5 3l14 9L5 21V3z`,
      copy: `M8 4H6a2 2 0 00-2 2v12a2 2 0 002 2h8a2 2 0 002-2v-2M8 4a2 2 0 012-2h4a2 2 0 012 2v0a2 2 0 01-2 2h-4a2 2 0 01-2-2v0zM16 12H12m4 4h-4`,
      clipboard: `M16 4h2a2 2 0 012 2v14a2 2 0 01-2 2H6a2 2 0 01-2-2V6a2 2 0 012-2h2M9 2h6a1 1 0 011 1v2H8V3a1 1 0 011-1z`,
      chevron_right: `M9 18l6-6-6-6`,
      chevron_down:  `M6 9l6 6 6-6`,
      arrow_left: `M19 12H5m7-7l-7 7 7 7`,
      logout: `M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1`,
      alert_tri: `M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0zM12 9v4M12 17h.01`,
      alert_circle: `M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10zM12 8v4M12 16h.01`,
      check_circle: `M22 11.08V12a10 10 0 11-5.93-9.14M22 4L12 14.01l-3-3`,
      info: `M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10zM12 16v-4M12 8h.01`,
      upload: `M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M17 8l-5-5-5 5M12 3v12`,
      file: `M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6zM14 2v6h6`,
      edit: `M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z`,
      trash: `M3 6h18M8 6V4h8v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6`,
      refresh: `M23 4v6h-6M1 20v-6h6M3.51 9a9 9 0 0114.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0020.49 15`,
      note: `M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7M18 2l2 2-9 9H9v-2l9-9z`,
      bolt: `M13 2L3 14h9l-1 8 10-12h-9l1-8z`,
      server: `M2 8a2 2 0 012-2h16a2 2 0 012 2v1a2 2 0 01-2 2H4a2 2 0 01-2-2V8zM2 14a2 2 0 012-2h16a2 2 0 012 2v1a2 2 0 01-2 2H4a2 2 0 01-2-2v-1z`,
      code: `M10 20l4-16M18 6l4 4-4 4M6 18l-4-4 4-4`,
      schema: `M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5`,
      cpu: `M9 3H5a2 2 0 00-2 2v4m6-6h10a2 2 0 012 2v4M9 3v18m0 0h10a2 2 0 002-2V9M9 21H5a2 2 0 01-2-2V9m0 0h18`,
      home: `M3 9l9-7 9 7v11a2 2 0 01-2 2H5a2 2 0 01-2-2zM9 22V12h6v10`,
      filter: `M22 3H2l8 9.46V19l4 2v-8.54L22 3z`,
      eye_off: `M17.94 17.94A10.07 10.07 0 0112 20c-7 0-11-8-11-8a18.45 18.45 0 015.06-5.94M9.9 4.24A9.12 9.12 0 0112 4c7 0 11 8 11 8a18.5 18.5 0 01-2.16 3.19m-6.72-1.07a3 3 0 11-4.24-4.24M1 1l22 22`,
      eye: `M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8zM12 9a3 3 0 100 6 3 3 0 000-6z`,
    };
    const d = paths[name] || '';
    return h('svg', {
      xmlns: 'http://www.w3.org/2000/svg',
      width: size, height: size,
      viewBox: '0 0 24 24',
      fill: 'none',
      stroke: 'currentColor',
      strokeWidth: 1.8,
      strokeLinecap: 'round',
      strokeLinejoin: 'round',
      className,
      'aria-hidden': 'true',
    }, d ? h('path', { d }) : null);
  }

  /* ─── FIELD ──────────────────────────────────────────────────────────── */
  function Field({ label, hint, error, children }) {
    return h('div', { className: 'field' },
      label ? h('label', null, label) : null,
      children,
      error  ? h('div', { className: 'field-error' },
        h(Icon, { name: 'alert_circle', size: 12 }), error) : null,
      (!error && hint) ? h('div', { className: 'hint' }, hint) : null
    );
  }

  /* ─── ALERT ──────────────────────────────────────────────────────────── */
  function Alert({ kind = 'error', children }) {
    if (!children) return null;
    const icons = {
      error: 'alert_circle', ok: 'check_circle',
      warn: 'alert_tri', info: 'info',
    };
    return h('div', { className: 'alert alert-' + kind, role: 'alert' },
      h(Icon, { name: icons[kind] || 'alert_circle', size: 15 }),
      h('span', null, children)
    );
  }

  /* ─── TAG ────────────────────────────────────────────────────────────── */
  function Tag({ type, label }) {
    const cls = type === 'instruction' ? 'tag tag-instruction'
              : type === 'memory'      ? 'tag tag-memory'
              :                          'tag tag-neutral';
    const text = label
      || (type === 'instruction' ? 'Instructions'
         : type === 'memory'     ? 'Memory' : type);
    return h('span', { className: cls }, text);
  }

  /* ─── STATUS PIP ─────────────────────────────────────────────────────── */
  const STATUS_LABELS = {
    ready: 'Ready', queued: 'Queued',
    processing: 'Processing', error: 'Error',
  };

  function StatusPip({ status = 'queued', title }) {
    return h('span', {
      className: 'status-pip ' + status,
      title: title || STATUS_LABELS[status] || status,
    },
      h('span', { className: 'dot' }),
      h('span', null, STATUS_LABELS[status] || status)
    );
  }

  /* ─── MODAL ──────────────────────────────────────────────────────────── */
  function Modal({ title, subtitle, icon = 'accent', iconName, onClose, children }) {
    useEffect(() => {
      const onKey = (e) => { if (e.key === 'Escape') onClose(); };
      document.addEventListener('keydown', onKey);
      document.body.style.overflow = 'hidden';
      return () => {
        document.removeEventListener('keydown', onKey);
        document.body.style.overflow = '';
      };
    }, [onClose]);

    return h('div', {
      className: 'modal-backdrop',
      onClick: (e) => { if (e.target === e.currentTarget) onClose(); },
      role: 'dialog', 'aria-modal': 'true', 'aria-label': title,
    },
      h('div', { className: 'modal' },
        h('div', { className: 'modal-header' },
          h('div', { className: 'modal-header-left' },
            iconName ? h('div', { className: 'modal-icon ' + icon },
              h(Icon, { name: iconName, size: 18 })) : null,
            h('div', null,
              h('div', { className: 'modal-title' }, title),
              subtitle ? h('p', { className: 'modal-subtitle' }, subtitle) : null
            )
          ),
          h('button', { className: 'modal-close', onClick: onClose, 'aria-label': 'Close' },
            h(Icon, { name: 'x', size: 18 })
          )
        ),
        h('div', { className: 'modal-body' }, children)
      )
    );
  }

  /* ─── EMPTY STATE ────────────────────────────────────────────────────── */
  function Empty({ iconName = 'file', title = 'Nothing here yet', text, action }) {
    return h('div', { className: 'empty-state' },
      h('div', { className: 'empty-icon' },
        h(Icon, { name: iconName, size: 24 })
      ),
      h('h4', null, title),
      text ? h('p', null, text) : null,
      action || null
    );
  }

  /* ─── SPINNERS ───────────────────────────────────────────────────────── */
  function Spinner({ size = 'sm' }) {
    return h('span', { className: 'spin spin-' + size, 'aria-hidden': 'true' });
  }

  /* ─── SKELETON LOADERS ───────────────────────────────────────────────── */
  function SkeletonCard() {
    return h('div', { className: 'skel-card' },
      h('div', { className: 'skel skel-h' }),
      h('div', { className: 'skel skel-line' }),
      h('div', { className: 'skel skel-line' }),
      h('div', { className: 'skel skel-text' })
    );
  }

  function SkeletonStat() {
    return h('div', { className: 'skel-stat' },
      h('div', { className: 'skel skel-label' }),
      h('div', { className: 'skel skel-value' })
    );
  }

  /* ─── CODE BLOCK ─────────────────────────────────────────────────────── */
  function CodeBlock({ code, label = '', lang = '' }) {
    const [copied, setCopied] = useState(false);

    function copy() {
      const done = () => {
        setCopied(true);
        setTimeout(() => setCopied(false), 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(code).then(done).catch(fallback);
      } else { fallback(); }
      function fallback() {
        const ta = document.createElement('textarea');
        ta.value = code; document.body.appendChild(ta); ta.select();
        try { document.execCommand('copy'); done(); } catch (_) {}
        document.body.removeChild(ta);
      }
    }

    return h('div', { className: 'code-block' },
      h('div', { className: 'code-block-header' },
        h('span', { className: 'code-block-lang' },
          (lang || label) ? h('span', { className: 'code-block-lang-dot' }) : null,
          label || lang
        ),
        h('button', {
          className: 'copy-btn' + (copied ? ' copied' : ''),
          onClick: copy,
          'aria-label': 'Copy code',
        },
          copied
            ? h(Icon, { name: 'check', size: 12 })
            : h(Icon, { name: 'copy', size: 12 }),
          copied ? 'Copied' : 'Copy'
        )
      ),
      h('pre', null, code)
    );
  }

  /* ─── DROP ZONE ──────────────────────────────────────────────────────── */
  function DropZone({ onFiles }) {
    const [over, setOver] = useState(false);
    const inputRef = useRef(null);

    const handle = useCallback((fileList) => {
      const files = Array.prototype.slice.call(fileList || []);
      if (files.length) onFiles(files);
    }, [onFiles]);

    return h('div', {
      className: 'dropzone' + (over ? ' over' : ''),
      onDragOver:  (e) => { e.preventDefault(); setOver(true); },
      onDragEnter: (e) => { e.preventDefault(); setOver(true); },
      onDragLeave: () => setOver(false),
      onDrop: (e) => { e.preventDefault(); setOver(false); handle(e.dataTransfer.files); },
      onClick: () => inputRef.current && inputRef.current.click(),
      role: 'button', tabIndex: 0,
      onKeyDown: (e) => { if (e.key === 'Enter' || e.key === ' ') inputRef.current && inputRef.current.click(); },
      'aria-label': 'Upload files',
    },
      h('input', {
        ref: inputRef, type: 'file', multiple: true,
        style: { display: 'none' },
        accept: '.txt,.md,.pdf,.docx',
        onChange: (e) => { handle(e.target.files); e.target.value = ''; },
      }),
      h('div', { className: 'dropzone-icon' },
        h(Icon, { name: 'upload', size: 28 })
      ),
      h('p', null, over ? 'Release to upload' : 'Drop files here or click to browse'),
      h('div', { className: 'dropzone-types' }, '.txt · .md · .pdf · .docx — max 50 MB each')
    );
  }

  /* ─── BAR CHART ──────────────────────────────────────────────────────── */
  function BarChart({ data = [] }) {
    if (!data.length) {
      return h('div', { className: 'bar-chart-empty' }, 'No data for this period');
    }
    const max = Math.max(...data.map(d => d.total)) || 1;

    return h('div', { className: 'bar-chart' },
      data.map((d, i) => {
        const pct = Math.max(3, Math.round(d.total / max * 100));
        const errPct = d.total ? Math.round((d.errors || 0) / d.total * 100) : 0;
        return h('div', { className: 'bar-col', key: i },
          h('div', { className: 'bar-col-wrap' },
            h('div', {
              className: 'bar-v' + (errPct > 0 ? ' has-err' : ''),
              style: { height: pct + '%', '--errpct': errPct + '%' },
              title: `${d.label}: ${d.total} requests${d.errors ? ` (${d.errors} errors)` : ''}`,
            })
          ),
          h('span', { className: 'bar-label' }, d.label)
        );
      })
    );
  }

  /* ─── HORIZONTAL BAR ─────────────────────────────────────────────────── */
  function HBar({ label, value, max = 1, display }) {
    const pct = Math.max(2, value / max * 100);
    return h('div', { className: 'hbar-row' },
      h('div', { className: 'hbar-label', title: label }, label),
      h('div', { className: 'hbar-track' },
        h('div', { className: 'hbar-fill', style: { width: pct + '%' } })
      ),
      h('div', { className: 'hbar-value' }, display)
    );
  }

  /* ─── STAT CARD ──────────────────────────────────────────────────────── */
  function Stat({ k, v, d, trend }) {
    return h('div', { className: 'stat-card' },
      h('div', { className: 'stat-label' }, k),
      h('div', { className: 'stat-value' },
        v,
        trend ? h('span', { className: 'stat-trend ' + (trend > 0 ? 'up' : 'down') },
          trend > 0 ? '↑' : '↓', ' ', Math.abs(trend) + '%'
        ) : null
      ),
      d ? h('div', { className: 'stat-detail' }, d) : null
    );
  }

  /* ─── QUOTA BAR ──────────────────────────────────────────────────────── */
  function QuotaBar({ percent = 0, warning, critical }) {
    const pct = Math.min(100, percent);
    const cls = critical ? 'crit' : warning ? 'warn' : '';
    return h('div', { className: 'quota-bar-full' },
      h('div', { className: 'quota-bar-fill ' + cls, style: { width: pct + '%' } })
    );
  }

  /* ─── ACCORDION ──────────────────────────────────────────────────────── */
  function Accordion({ title, defaultOpen = false, children }) {
    const [open, setOpen] = useState(defaultOpen);
    return h('div', { className: 'accordion' },
      h('button', {
        className: 'accordion-head',
        onClick: () => setOpen(!open),
        'aria-expanded': open,
      },
        h('span', null, title),
        h('span', { className: 'accordion-arrow' + (open ? ' open' : '') },
          h(Icon, { name: 'chevron_right', size: 15 })
        )
      ),
      h('div', { className: 'accordion-body' + (open ? ' open' : '') },
        children
      )
    );
  }

  /* ─── EXPORTS ─────────────────────────────────────────────────────────── */
  global.UI = {
    h, Icon,
    Field, Alert, Tag, StatusPip, Modal, Empty,
    Spinner, SkeletonCard, SkeletonStat,
    CodeBlock, DropZone,
    BarChart, HBar, Stat, QuotaBar, Accordion,
    STATUS_LABELS,
  };
})(window);
