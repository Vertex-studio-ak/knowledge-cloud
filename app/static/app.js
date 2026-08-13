/* Knowledge Cloud — Premium Dark Console v5
   Full application: Auth · Sections · Detail · Developer · Analytics · Overview
   Pure API consumer. All storage/processing lives on the server. */
(function () {
  'use strict';
  const h = React.createElement;
  const { useState, useEffect, useCallback, useRef, useMemo } = React;
  const U = window.UI;
  const API = window.API;
  const fmtB = window.formatBytes;
  const fmtD = window.formatDate;

  /* ══════════════════════════════════════════════════════════════════════
     AUTH SCREEN
     ══════════════════════════════════════════════════════════════════════ */
  function AuthScreen({ onAuth }) {
    const [mode, setMode] = useState('login');
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [err, setErr] = useState('');
    const [busy, setBusy] = useState(false);

    function submit(e) {
      e.preventDefault();
      setErr(''); setBusy(true);
      const call = mode === 'login'
        ? API.login(email, password)
        : API.register(email, password);
      call.then(d => onAuth(d.user))
          .catch(ex => setErr(ex.message))
          .finally(() => setBusy(false));
    }

    const heroCode =
      '# Semantic search for your AI agent\n' +
      'curl -X POST /api/v1/memory/search \\\\\n' +
      '  -H "Authorization: Bearer <kc_live_...>" \\\\\n' +
      '  -d \'{"query": "refund policy", "top_k": 3}\'';

    return h('div', { className: 'auth-wrap' },

      /* ── Hero ── */
      h('div', { className: 'auth-hero' },
        h('div', { className: 'auth-brand' },
          h('div', { className: 'auth-brand-mark' }, 'KC'),
          h('span', { className: 'auth-brand-name' }, 'Knowledge Cloud')
        ),
        h('h1', null,
          'Cloud knowledge for ',
          h('em', null, 'AI agents')
        ),
        h('p', null,
          'Upload instructions and documents once. Any external agent retrieves exactly what it needs — via REST, MCP, or function calling.'
        ),
        h('div', { className: 'auth-features' },
          h('div', { className: 'auth-feature' },
            h('div', { className: 'auth-feature-icon i' }, 'I'),
            h('div', { className: 'auth-feature-body' },
              h('strong', null, 'Instructions'),
              h('span', null, 'Delivered in full on every request — role definitions, rules, guidelines.')
            )
          ),
          h('div', { className: 'auth-feature' },
            h('div', { className: 'auth-feature-icon m' }, 'M'),
            h('div', { className: 'auth-feature-body' },
              h('strong', null, 'Memory'),
              h('span', null, 'Chunking + embeddings. Returns only the semantically relevant segments.')
            )
          ),
          h('div', { className: 'auth-feature' },
            h('div', { className: 'auth-feature-icon a' }, '⇌'),
            h('div', { className: 'auth-feature-body' },
              h('strong', null, 'REST · MCP · Tool Calling'),
              h('span', null, 'One unified API contract for three integration methods.')
            )
          )
        ),
        h('div', { className: 'auth-code-preview' }, heroCode)
      ),

      /* ── Form ── */
      h('div', { className: 'auth-panel' },
        h('div', { className: 'auth-card' },
          h('div', { className: 'auth-card-header' },
            h('h2', null, mode === 'login' ? 'Welcome back' : 'Create account'),
            h('p', null, mode === 'login'
              ? 'Sign in to manage your knowledge storage.'
              : 'Free plan — 1.5 GB storage. No credit card required.')
          ),
          h(U.Alert, { kind: 'error' }, err),
          h('form', { onSubmit: submit },
            h(U.Field, { label: 'Email address' },
              h('input', {
                type: 'email', value: email, required: true,
                autoComplete: 'email', placeholder: 'you@company.com',
                onChange: e => setEmail(e.target.value),
              })
            ),
            h(U.Field, {
              label: 'Password',
              hint: mode === 'register' ? 'At least 8 characters.' : null,
            },
              h('input', {
                type: 'password', value: password, required: true, minLength: 8,
                autoComplete: mode === 'login' ? 'current-password' : 'new-password',
                placeholder: '••••••••',
                onChange: e => setPassword(e.target.value),
              })
            ),
            h('button', {
              className: 'btn btn-primary btn-block btn-lg',
              type: 'submit', disabled: busy,
            },
              busy ? h(U.Spinner) : null,
              mode === 'login' ? 'Sign In' : 'Create Account'
            )
          ),
          h('div', { className: 'auth-switch' },
            mode === 'login' ? "Don't have an account? " : 'Already have an account? ',
            h('button', {
              className: 'link-btn',
              onClick: () => { setMode(mode === 'login' ? 'register' : 'login'); setErr(''); },
            }, mode === 'login' ? 'Sign up free' : 'Sign in')
          )
        )
      )
    );
  }

  /* ══════════════════════════════════════════════════════════════════════
     SECTIONS PAGE
     ══════════════════════════════════════════════════════════════════════ */
  function SectionsPage({ onOpen, toast }) {
    const [sections, setSections] = useState([]);
    const [loading, setLoading] = useState(true);
    const [showNew, setShowNew] = useState(false);
    const [query, setQuery] = useState('');
    const [name, setName] = useState('');
    const [type, setType] = useState('memory');
    const [desc, setDesc] = useState('');
    const [err, setErr] = useState('');
    const [modalErr, setModalErr] = useState('');
    const [busy, setBusy] = useState(false);

    const load = useCallback(() => {
      API.listSections()
        .then(d => { setSections(d.sections); setLoading(false); })
        .catch(e => { setErr(e.message); setLoading(false); });
    }, []);

    useEffect(() => { load(); }, [load]);

    useEffect(() => {
      const pending = sections.some(s => s.files_pending > 0);
      if (!pending) return;
      const t = setInterval(load, 2500);
      return () => clearInterval(t);
    }, [sections, load]);

    function create(e) {
      e.preventDefault();
      setModalErr(''); setBusy(true);
      API.createSection({ name, type, description: desc || null })
        .then(() => {
          setShowNew(false); setName(''); setDesc(''); setType('memory');
          toast('Section created'); load();
        })
        .catch(ex => setModalErr(ex.message))
        .finally(() => setBusy(false));
    }

    const filtered = useMemo(() =>
      query
        ? sections.filter(s =>
            s.name.toLowerCase().includes(query.toLowerCase()) ||
            (s.description || '').toLowerCase().includes(query.toLowerCase()))
        : sections,
      [sections, query]
    );

    if (loading) {
      return h('div', { className: 'page-content' },
        h('div', { className: 'page-head' },
          h('div', { className: 'page-head-left' },
            h('h1', { className: 'page-title' }, 'Sections')
          )
        ),
        h('div', { className: 'grid grid-2' },
          h(U.SkeletonCard), h(U.SkeletonCard),
          h(U.SkeletonCard), h(U.SkeletonCard)
        )
      );
    }

    return h('div', { className: 'page-content' },
      h('div', { className: 'page-head' },
        h('div', { className: 'page-head-left' },
          h('h1', { className: 'page-title' }, 'Sections'),
          h('p', { className: 'page-sub' },
            'Instructions are delivered in full. Memory sections return relevant parts via semantic search.')
        ),
        h('div', { className: 'page-actions' },
          h('button', {
            className: 'btn btn-primary',
            onClick: () => setShowNew(true),
          },
            h(U.Icon, { name: 'plus', size: 15 }), 'New Section'
          )
        )
      ),

      err ? h(U.Alert, { kind: 'error' }, err) : null,

      sections.length > 0
        ? h('div', { className: 'sections-toolbar' },
            h('div', { className: 'search-input-wrap' },
              h(U.Icon, { name: 'search', size: 15 }),
              h('input', {
                type: 'search', value: query, placeholder: 'Search sections…',
                onChange: e => setQuery(e.target.value),
                'aria-label': 'Search sections',
              })
            )
          )
        : null,

      filtered.length === 0 && sections.length === 0
        ? h(U.Empty, {
            iconName: 'schema', title: 'No sections yet',
            text: 'Create a section to start storing instructions or memory documents for your agents.',
            action: h('button', {
              className: 'btn btn-primary',
              onClick: () => setShowNew(true),
            }, h(U.Icon, { name: 'plus', size: 15 }), 'Create first section'),
          })
        : filtered.length === 0
        ? h(U.Empty, {
            iconName: 'search', title: 'No results',
            text: `No sections match "${query}".`,
          })
        : h('div', { className: 'grid grid-2' },
            filtered.map(s => h(SectionCard, { key: s.id, s, onOpen }))
          ),

      /* New Section modal */
      showNew ? h(U.Modal, {
        title: 'New Section',
        subtitle: 'The type determines how data is processed and cannot be changed later.',
        iconName: 'schema', icon: 'accent',
        onClose: () => { setShowNew(false); setModalErr(''); },
      },
        h(U.Alert, { kind: 'error' }, modalErr),
        h('form', { onSubmit: create },
          h(U.Field, { label: 'Name' },
            h('input', {
              value: name, required: true, autoFocus: true,
              placeholder: 'e.g. Support Policy',
              onChange: e => setName(e.target.value),
            })
          ),
          h(U.Field, { label: 'Type' },
            h('div', { className: 'type-picker' },
              h('button', {
                type: 'button',
                className: 'type-option' + (type === 'instruction' ? ' sel-instruction' : ''),
                onClick: () => setType('instruction'),
              },
                h('div', { className: 'opt-title' }, 'Instructions'),
                h('div', { className: 'opt-desc' }, 'Full content delivered on every request.')
              ),
              h('button', {
                type: 'button',
                className: 'type-option' + (type === 'memory' ? ' sel-memory' : ''),
                onClick: () => setType('memory'),
              },
                h('div', { className: 'opt-title' }, 'Memory'),
                h('div', { className: 'opt-desc' }, 'Chunked + vector search. Returns only relevant parts.')
              )
            )
          ),
          h(U.Field, {
            label: 'Description',
            hint: 'Optional — helps you identify this section later.',
          },
            h('textarea', {
              value: desc, rows: 2, placeholder: 'What this section is for',
              onChange: e => setDesc(e.target.value),
            })
          ),
          h('div', { className: 'modal-footer' },
            h('button', {
              type: 'button', className: 'btn btn-ghost',
              onClick: () => { setShowNew(false); setModalErr(''); },
            }, 'Cancel'),
            h('button', { type: 'submit', className: 'btn btn-primary', disabled: busy },
              busy ? h(U.Spinner) : null, 'Create Section'
            )
          )
        )
      ) : null
    );
  }

  function SectionCard({ s, onOpen }) {
    const hasIssues = s.files_failed > 0;
    const isPending = s.files_pending > 0;
    const isReady = !hasIssues && !isPending && s.file_count > 0;

    return h('div', {
      className: 'section-card type-' + s.type,
      onClick: () => onOpen(s.id),
      role: 'button', tabIndex: 0,
      onKeyDown: e => { if (e.key === 'Enter') onOpen(s.id); },
      'aria-label': 'Open section ' + s.name,
    },
      h('div', { className: 'section-card-body' },
        h('div', { className: 'section-card-top' },
          h('span', { className: 'section-card-name' }, s.name),
          h(U.Tag, { type: s.type })
        ),
        h('p', { className: 'section-card-desc' }, s.description || 'No description')
      ),
      h('div', { className: 'section-card-footer' },
        h('div', { className: 'section-card-stat' },
          h(U.Icon, { name: 'file', size: 12 }),
          h('span', null, s.file_count + (s.file_count === 1 ? ' file' : ' files'))
        ),
        h('div', { className: 'section-card-stat' },
          h('span', null, fmtB(s.bytes_used))
        ),
        isPending ? h(U.StatusPip, { status: 'processing' })
          : hasIssues ? h(U.StatusPip, { status: 'error' })
          : isReady  ? h(U.StatusPip, { status: 'ready' })
          : null
      )
    );
  }

  /* ══════════════════════════════════════════════════════════════════════
     SECTION DETAIL
     ══════════════════════════════════════════════════════════════════════ */
  function SectionDetail({ sectionId, onBack, toast }) {
    const [data, setData] = useState(null);
    const [err, setErr] = useState('');
    const [uploading, setUploading] = useState([]);
    const [showNote, setShowNote] = useState(false);
    const [noteTitle, setNoteTitle] = useState('');
    const [noteBody, setNoteBody] = useState('');
    const [editing, setEditing] = useState(null);
    const [confirmDel, setConfirmDel] = useState(false);

    const load = useCallback(() => {
      API.getSection(sectionId).then(setData).catch(e => setErr(e.message));
    }, [sectionId]);

    useEffect(() => { load(); }, [load]);

    useEffect(() => {
      if (!data) return;
      const pending = (data.files || []).some(f =>
        f.status === 'queued' || f.status === 'processing');
      if (!pending) return;
      const t = setInterval(load, 2000);
      return () => clearInterval(t);
    }, [data, load]);

    function upload(files) {
      setErr('');
      setUploading(files.map(f => f.name));
      files.reduce((chain, file) =>
        chain.then(() =>
          API.uploadFile(sectionId, file).catch(ex => {
            setErr(prev => (prev ? prev + ' · ' : '') + file.name + ': ' + ex.message);
          })
        ), Promise.resolve()
      ).then(() => { setUploading([]); load(); });
    }

    function addNote(e) {
      e.preventDefault();
      API.createNote(sectionId, noteTitle, noteBody)
        .then(() => {
          setShowNote(false); setNoteTitle(''); setNoteBody('');
          toast('Note added'); load();
        })
        .catch(ex => setErr(ex.message));
    }

    function saveEdit(e) {
      e.preventDefault();
      API.updateFile(sectionId, editing.id, {
        filename: editing.filename, content: editing.content,
      }).then(() => {
        setEditing(null); toast('Saved — re-indexing'); load();
      }).catch(ex => setErr(ex.message));
    }

    function openEdit(f) {
      API.getFile(sectionId, f.id)
        .then(full => setEditing({ id: full.id, filename: full.filename, content: full.content || '' }))
        .catch(ex => setErr(ex.message));
    }

    function removeFile(f) {
      API.deleteFile(sectionId, f.id)
        .then(() => { toast('File deleted'); load(); })
        .catch(ex => setErr(ex.message));
    }

    function retry(f) {
      API.reprocessFile(sectionId, f.id).then(load).catch(ex => setErr(ex.message));
    }

    function removeSection() {
      API.deleteSection(sectionId)
        .then(() => { toast('Section deleted'); onBack(); })
        .catch(ex => setErr(ex.message));
    }

    if (!data) {
      return h('div', { className: 'page-content' },
        err ? h(U.Alert, { kind: 'error' }, err)
            : h('div', { style: { display: 'flex', alignItems: 'center', gap: 12, color: 'var(--text-3)', paddingTop: 40 } },
                h(U.Spinner, { size: 'md' }), 'Loading section…')
      );
    }

    const isMemory = data.type === 'memory';

    return h('div', { className: 'page-content' },

      /* Breadcrumb */
      h('div', { className: 'breadcrumb' },
        h('div', { className: 'breadcrumb-item' },
          h('button', { className: 'breadcrumb-link', onClick: onBack }, 'Sections')
        ),
        h('span', { className: 'breadcrumb-sep' },
          h(U.Icon, { name: 'chevron_right', size: 14 })
        ),
        h('div', { className: 'breadcrumb-item' },
          h('span', { className: 'breadcrumb-current' }, data.name)
        )
      ),

      /* Section header */
      h('div', { className: 'section-detail-header' },
        h('div', { className: 'section-detail-title' },
          h('h1', null, data.name),
          h(U.Tag, { type: data.type })
        ),
        h('div', { style: { display: 'flex', gap: 8 } },
          h('button', {
            className: 'btn btn-ghost btn-sm',
            onClick: () => setShowNote(true),
          }, h(U.Icon, { name: 'note', size: 14 }), 'Add Note'),
          h('button', {
            className: 'btn btn-danger btn-sm',
            onClick: () => setConfirmDel(true),
          }, h(U.Icon, { name: 'trash', size: 14 }), 'Delete')
        )
      ),

      /* Stats bar */
      h('div', { className: 'card mb-6' },
        h('div', { className: 'section-stats-bar' },
          h('div', { className: 'section-stat-item' },
            h('div', { className: 'section-stat-label' }, 'Files'),
            h('div', { className: 'section-stat-value' }, data.file_count)
          ),
          h('div', { className: 'section-stat-item' },
            h('div', { className: 'section-stat-label' }, 'Size'),
            h('div', { className: 'section-stat-value' }, fmtB(data.bytes_used))
          ),
          h('div', { className: 'section-stat-item' },
            h('div', { className: 'section-stat-label' }, 'Ready'),
            h('div', { className: 'section-stat-value' }, data.files_ready)
          ),
          isMemory ? h('div', { className: 'section-stat-item' },
            h('div', { className: 'section-stat-label' }, 'Failed'),
            h('div', { className: 'section-stat-value' }, data.files_failed)
          ) : null,
          h('div', { className: 'section-stat-item', style: { marginLeft: 'auto' } },
            h('div', { className: 'section-stat-label' }, 'Mode'),
            h('div', { className: 'section-stat-value', style: { fontSize: 13, fontWeight: 500 } },
              isMemory ? 'Semantic search' : 'Full delivery'
            )
          )
        )
      ),

      err ? h(U.Alert, { kind: 'error' }, err) : null,

      /* Main layout */
      h('div', { className: 'section-layout' },

        /* File list */
        h('div', null,
          h('div', { className: 'card' },
            h('div', { className: 'card-header' },
              h('h3', null,
                h(U.Icon, { name: 'file', size: 15 }),
                'Files'
              ),
              h('div', { className: 'card-actions' },
                h('span', { className: 'card-sub' },
                  isMemory ? 'auto-chunked for search' : 'stored in full'
                )
              )
            ),
            (data.files || []).length === 0
              ? h(U.Empty, {
                  iconName: 'upload',
                  title: 'No files yet',
                  text: 'Upload files or add a note to get started.',
                })
              : h('div', { className: 'file-list' },
                  data.files.map(f => h(FileRow, {
                    key: f.id, f, isMemory,
                    onEdit: () => openEdit(f),
                    onDelete: () => removeFile(f),
                    onRetry: () => retry(f),
                  }))
                )
          )
        ),

        /* Sidebar */
        h('div', { className: 'section-sidebar-panel' },
          h(U.DropZone, { onFiles: upload }),
          uploading.length > 0
            ? h('div', { className: 'upload-progress' },
                uploading.map((name, i) =>
                  h('div', { className: 'upload-item', key: i },
                    h('span', { className: 'spin-xs' }),
                    h('span', { className: 'upload-item-name' }, name)
                  )
                )
              )
            : null
        )
      ),

      /* Add Note modal */
      showNote ? h(U.Modal, {
        title: 'Add Note', subtitle: 'Manually entered text — no file upload needed.',
        iconName: 'note', icon: 'accent',
        onClose: () => setShowNote(false),
      },
        h('form', { onSubmit: addNote },
          h(U.Field, { label: 'Title' },
            h('input', {
              value: noteTitle, required: true, autoFocus: true,
              placeholder: 'e.g. Agent instructions',
              onChange: e => setNoteTitle(e.target.value),
            })
          ),
          h(U.Field, { label: 'Content' },
            h('textarea', {
              value: noteBody, required: true, rows: 8,
              placeholder: 'You are a support assistant. Answer briefly and politely.',
              onChange: e => setNoteBody(e.target.value),
            })
          ),
          h('div', { className: 'modal-footer' },
            h('button', { type: 'button', className: 'btn btn-ghost', onClick: () => setShowNote(false) }, 'Cancel'),
            h('button', { type: 'submit', className: 'btn btn-primary' },
              h(U.Icon, { name: 'plus', size: 14 }), 'Add Note'
            )
          )
        )
      ) : null,

      /* Edit file modal */
      editing ? h(U.Modal, {
        title: 'Edit File', subtitle: 'Saving triggers re-indexing.',
        iconName: 'edit', icon: 'neutral',
        onClose: () => setEditing(null),
      },
        h('form', { onSubmit: saveEdit },
          h(U.Field, { label: 'Filename' },
            h('input', {
              value: editing.filename,
              onChange: e => setEditing({ ...editing, filename: e.target.value }),
            })
          ),
          h(U.Field, { label: 'Content' },
            h('textarea', {
              value: editing.content, rows: 12,
              onChange: e => setEditing({ ...editing, content: e.target.value }),
            })
          ),
          h('div', { className: 'modal-footer' },
            h('button', { type: 'button', className: 'btn btn-ghost', onClick: () => setEditing(null) }, 'Cancel'),
            h('button', { type: 'submit', className: 'btn btn-primary' }, 'Save Changes')
          )
        )
      ) : null,

      /* Delete section confirm */
      confirmDel ? h(U.Modal, {
        title: 'Delete this section?',
        subtitle: 'All files and vector indices will be permanently deleted. This cannot be undone.',
        iconName: 'trash', icon: 'danger',
        onClose: () => setConfirmDel(false),
      },
        h('div', { className: 'modal-footer' },
          h('button', { className: 'btn btn-ghost', onClick: () => setConfirmDel(false) }, 'Cancel'),
          h('button', { className: 'btn btn-danger', onClick: removeSection },
            h(U.Icon, { name: 'trash', size: 14 }), 'Delete Permanently'
          )
        )
      ) : null
    );
  }

  function FileRow({ f, isMemory, onEdit, onDelete, onRetry }) {
    const ext = (f.filename.split('.').pop() || 'txt').slice(0, 4);
    const isNote = f.source === 'note';

    return h('div', { className: 'file-row' },
      h('div', { className: 'file-icon' + (isNote ? ' note' : '') },
        isNote ? h(U.Icon, { name: 'note', size: 15 }) : ext
      ),
      h('div', { className: 'file-body' },
        h('div', { className: 'file-name' }, f.filename),
        h('div', { className: 'file-meta' },
          h('span', null, fmtB(f.size_bytes)),
          h('span', { className: 'file-meta-sep' }, '·'),
          h('span', null, fmtD(f.created_at)),
          isMemory && f.chunk_count
            ? h(React.Fragment, null,
                h('span', { className: 'file-meta-sep' }, '·'),
                h('span', null, f.chunk_count + ' chunks')
              )
            : null
        ),
        f.status === 'error' && f.error_message
          ? h('div', { className: 'file-error-msg' },
              h(U.Icon, { name: 'alert_circle', size: 12 }), f.error_message
            )
          : null
      ),
      h('div', { className: 'file-status' },
        h(U.StatusPip, { status: f.status })
      ),
      h('div', { className: 'file-actions' },
        f.status === 'error'
          ? h('button', {
              className: 'btn btn-ghost btn-xs', onClick: onRetry,
              title: 'Retry processing',
            }, h(U.Icon, { name: 'refresh', size: 12 }))
          : null,
        h('button', {
          className: 'btn btn-ghost btn-xs', onClick: onEdit,
          title: 'Edit file',
        }, h(U.Icon, { name: 'edit', size: 12 })),
        h('button', {
          className: 'btn btn-ghost-danger btn-xs', onClick: onDelete,
          title: 'Delete file',
        }, h(U.Icon, { name: 'trash', size: 12 }))
      )
    );
  }

  /* ══════════════════════════════════════════════════════════════════════
     DEVELOPER PAGE
     ══════════════════════════════════════════════════════════════════════ */
  function DeveloperPage({ toast }) {
    const [keys, setKeys] = useState([]);
    const [sections, setSections] = useState([]);
    const [fresh, setFresh] = useState(null);
    const [showNew, setShowNew] = useState(false);
    const [keyName, setKeyName] = useState('');
    const [scoped, setScoped] = useState([]);
    const [tab, setTab] = useState('keys');
    const [schemas, setSchemas] = useState(null);
    const [err, setErr] = useState('');
    const [testKey, setTestKey] = useState('');
    const [testQuery, setTestQuery] = useState('');
    const [testOut, setTestOut] = useState(null);
    const [testBusy, setTestBusy] = useState(false);
    const [langTab, setLangTab] = useState('curl');

    const load = useCallback(() => {
      Promise.all([API.listKeys(), API.listSections()])
        .then(r => { setKeys(r[0].keys); setSections(r[1].sections); })
        .catch(e => setErr(e.message));
    }, []);

    useEffect(() => { load(); }, [load]);
    useEffect(() => {
      if (tab === 'schemas' && !schemas) {
        API.toolSchemas().then(setSchemas).catch(e => setErr(e.message));
      }
    }, [tab, schemas]);

    function create(e) {
      e.preventDefault();
      API.createKey(keyName, scoped)
        .then(d => {
          setFresh(d); setShowNew(false); setKeyName(''); setScoped([]);
          setTestKey(d.api_key); load();
        })
        .catch(ex => setErr(ex.message));
    }
    function revoke(k) {
      API.revokeKey(k.id).then(() => { toast('Key revoked'); load(); }).catch(ex => setErr(ex.message));
    }
    function remove(k) {
      API.deleteKey(k.id).then(() => { toast('Key deleted'); load(); }).catch(ex => setErr(ex.message));
    }
    function runTest(e) {
      e.preventDefault();
      setTestBusy(true); setTestOut(null);
      API.searchAs(testKey, { query: testQuery, top_k: 3 })
        .then(setTestOut)
        .catch(ex => setTestOut({ error: ex.message }))
        .finally(() => setTestBusy(false));
    }

    const base = window.location.origin;

    const curlCode =
      '# 1. Instructions — retrieved in full\n' +
      'curl -s "' + base + '/api/v1/instructions?merged=true" \\\\\n' +
      '  -H "Authorization: Bearer $KC_API_KEY"\n\n' +
      '# 2. Memory search — semantic retrieval\n' +
      'curl -s -X POST "' + base + '/api/v1/memory/search" \\\\\n' +
      '  -H "Authorization: Bearer $KC_API_KEY" \\\\\n' +
      '  -H "Content-Type: application/json" \\\\\n' +
      '  -d \'{"query": "refund policy", "top_k": 3}\'\n\n' +
      '# 3. Full context (instructions + memory)\n' +
      'curl -s "' + base + '/api/v1/context?query=refund+policy" \\\\\n' +
      '  -H "Authorization: Bearer $KC_API_KEY"';

    const jsCode =
      'const KC_KEY = process.env.KC_API_KEY;\n' +
      'const BASE = "' + base + '";\n\n' +
      'async function kc(path, body) {\n' +
      '  const res = await fetch(BASE + path, {\n' +
      '    method: body ? "POST" : "GET",\n' +
      '    headers: {\n' +
      '      "Authorization": `Bearer ${KC_KEY}`,\n' +
      '      "Content-Type": "application/json",\n' +
      '    },\n' +
      '    body: body ? JSON.stringify(body) : undefined,\n' +
      '  });\n' +
      '  if (!res.ok) throw new Error(await res.text());\n' +
      '  return res.json();\n' +
      '}\n\n' +
      '// Fetch system prompt for the agent\n' +
      'const { merged_content } = await kc("/api/v1/instructions?merged=true");\n\n' +
      '// Retrieve relevant facts\n' +
      'const { results } = await kc("/api/v1/memory/search", {\n' +
      '  query: "warranty options", top_k: 3,\n' +
      '});\n' +
      'console.log(results.map(r => r.text).join("\\n---\\n"));';

    const pyCode =
      'import os, requests\n\n' +
      'BASE = "' + base + '"\n' +
      'HEAD = {"Authorization": f"Bearer {os.environ[\'KC_API_KEY\']}"}\n\n' +
      'def instructions() -> str:\n' +
      '    r = requests.get(f"{BASE}/api/v1/instructions",\n' +
      '                     params={"merged": "true"}, headers=HEAD, timeout=15)\n' +
      '    r.raise_for_status()\n' +
      '    return r.json()["merged_content"]\n\n' +
      'def search(query: str, top_k: int = 3) -> list:\n' +
      '    r = requests.post(f"{BASE}/api/v1/memory/search",\n' +
      '                      json={"query": query, "top_k": top_k},\n' +
      '                      headers=HEAD, timeout=15)\n' +
      '    r.raise_for_status()\n' +
      '    return r.json()["results"]\n\n' +
      '# Use in your agent\n' +
      'system_prompt = instructions()\n' +
      'facts = "\\n".join(f["text"] for f in search("delivery times"))';

    const mcpCode = JSON.stringify({
      mcpServers: {
        'knowledge-cloud': {
          url: base + '/mcp',
          headers: { Authorization: 'Bearer kc_live_your_key' },
        },
      },
    }, null, 2);

    const DEV_TABS = [
      { id: 'keys',       icon: 'key',    label: 'API Keys' },
      { id: 'quickstart', icon: 'bolt',   label: 'Quickstart' },
      { id: 'mcp',        icon: 'server', label: 'MCP Server' },
      { id: 'schemas',    icon: 'schema', label: 'Tool Schemas' },
      { id: 'playground', icon: 'play',   label: 'Playground' },
    ];

    const LANG_TABS = [
      { id: 'curl', label: 'cURL', dot: '#e8b96f' },
      { id: 'js',   label: 'JavaScript', dot: '#f7df1e' },
      { id: 'py',   label: 'Python', dot: '#3776ab' },
    ];

    const langCode = { curl: curlCode, js: jsCode, py: pyCode };
    const langLabel = { curl: 'curl', js: 'JavaScript', py: 'Python' };

    return h('div', { className: 'page-content' },
      h('div', { className: 'page-head' },
        h('div', { className: 'page-head-left' },
          h('h1', { className: 'page-title' }, 'Developer'),
          h('p', { className: 'page-sub' }, 'API keys, integration guides, tool schemas, and live playground.')
        ),
        h('div', { className: 'page-actions' },
          h('button', { className: 'btn btn-primary', onClick: () => setShowNew(true) },
            h(U.Icon, { name: 'plus', size: 15 }), 'Create Key'
          )
        )
      ),

      err ? h(U.Alert, { kind: 'error' }, err) : null,

      fresh ? h('div', { className: 'key-reveal' },
        h('div', { className: 'key-reveal-header' },
          h(U.Icon, { name: 'alert_tri', size: 15 }),
          'Copy this key now — it will not be shown again.'
        ),
        h('div', { className: 'key-reveal-box' },
          h('code', null, fresh.api_key),
          h('button', {
            className: 'btn btn-ghost btn-sm',
            onClick: () => {
              navigator.clipboard && navigator.clipboard.writeText(fresh.api_key);
              toast('Key copied to clipboard');
            },
          }, h(U.Icon, { name: 'copy', size: 13 }), 'Copy')
        ),
        h('button', { className: 'key-reveal-dismiss', onClick: () => setFresh(null) },
          'I\'ve saved this key — dismiss'
        )
      ) : null,

      /* Layout */
      h('div', { className: 'dev-layout' },

        /* Sub-nav */
        h('nav', { className: 'dev-sidebar', 'aria-label': 'Developer sections' },
          DEV_TABS.map(t =>
            h('button', {
              key: t.id,
              className: 'dev-tab' + (tab === t.id ? ' active' : ''),
              onClick: () => setTab(t.id),
              'aria-current': tab === t.id ? 'page' : undefined,
            },
              h(U.Icon, { name: t.icon, size: 15 }),
              h('span', null, t.label)
            )
          )
        ),

        /* Content pane */
        h('div', { className: 'dev-content' },

          /* ── API Keys ── */
          tab === 'keys' ? h('div', null,
            h('div', { className: 'card' },
              h('div', { className: 'card-header' },
                h('h3', null, h(U.Icon, { name: 'key', size: 15 }), 'API Keys'),
                h('span', { className: 'card-sub' }, 'Stored as SHA-256 hashes — plaintext never saved')
              ),
              keys.length === 0
                ? h(U.Empty, {
                    iconName: 'key',
                    title: 'No API keys',
                    text: 'Create a key to connect your agents via REST, MCP, or function calling.',
                    action: h('button', { className: 'btn btn-primary btn-sm', onClick: () => setShowNew(true) },
                      h(U.Icon, { name: 'plus', size: 13 }), 'Create Key'
                    ),
                  })
                : h('div', { className: 'table-wrap' },
                    h('table', { className: 'tbl' },
                      h('thead', null, h('tr', null,
                        h('th', null, 'Name'), h('th', null, 'Key'), h('th', null, 'Scope'),
                        h('th', null, 'Requests'), h('th', null, 'Last Used'),
                        h('th', null, 'Status'), h('th', null, '')
                      )),
                      h('tbody', null,
                        keys.map(k =>
                          h('tr', { key: k.id },
                            h('td', null, h('span', { style: { fontWeight: 500, color: 'var(--text)' } }, k.name)),
                            h('td', null, h('code', { className: 'key-masked' }, k.masked)),
                            h('td', null,
                              k.scoped_section_names.length
                                ? k.scoped_section_names.map((n, i) =>
                                    h('span', { key: i, className: 'key-scope-badge', style: { marginRight: 4 } }, n)
                                  )
                                : h('span', { style: { color: 'var(--text-3)', fontSize: 12 } }, 'All sections')
                            ),
                            h('td', { className: 'num' }, k.request_count),
                            h('td', null, fmtD(k.last_used_at)),
                            h('td', null,
                              k.revoked
                                ? h(U.StatusPip, { status: 'error', title: 'Revoked' })
                                : h(U.StatusPip, { status: 'ready', title: 'Active' })
                            ),
                            h('td', null,
                              h('div', { style: { display: 'flex', gap: 4, justifyContent: 'flex-end' } },
                                !k.revoked
                                  ? h('button', { className: 'btn btn-ghost btn-xs', onClick: () => revoke(k) },
                                      'Revoke'
                                    )
                                  : null,
                                h('button', { className: 'btn btn-ghost-danger btn-xs', onClick: () => remove(k) },
                                  h(U.Icon, { name: 'trash', size: 12 })
                                )
                              )
                            )
                          )
                        )
                      )
                    )
                  )
            )
          ) : null,

          /* ── Quickstart ── */
          tab === 'quickstart' ? h('div', null,
            h('div', { className: 'info-box' },
              'All requests require the ',
              h('code', null, 'Authorization: Bearer <key>'), ' header. ',
              'Interactive API spec at ', h('a', { href: '/api/docs', target: '_blank', rel: 'noopener' }, '/api/docs'), '.'
            ),
            h('div', { className: 'card' },
              h('div', { className: 'lang-tabs' },
                LANG_TABS.map(lt =>
                  h('button', {
                    key: lt.id,
                    className: 'lang-tab' + (langTab === lt.id ? ' active' : ''),
                    onClick: () => setLangTab(lt.id),
                  },
                    h('span', {
                      className: 'lang-tab-dot',
                      style: { background: lt.dot, opacity: langTab === lt.id ? 1 : .5 },
                    }),
                    lt.label
                  )
                )
              ),
              h('div', { style: { padding: '0 0 0' } },
                h(U.CodeBlock, {
                  code: langCode[langTab],
                  label: langLabel[langTab],
                })
              )
            )
          ) : null,

          /* ── MCP Server ── */
          tab === 'mcp' ? h('div', null,
            h('div', { className: 'info-box' },
              'MCP connects Knowledge Cloud to Claude Desktop, Cursor, and other MCP-compatible clients without custom code.',
              h('br'),
              'Endpoint: ', h('code', null, base + '/mcp')
            ),
            h('div', { className: 'mb-6' },
              h(U.CodeBlock, { label: 'claude_desktop_config.json', code: mcpCode })
            ),
            h('div', { className: 'card' },
              h('div', { className: 'card-header' },
                h('h3', null, h(U.Icon, { name: 'server', size: 15 }), 'Available MCP Tools')
              ),
              h('div', { className: 'card-body' },
                h('div', { className: 'mcp-tools' },
                  h('div', { className: 'mcp-tool-row' },
                    h('code', { className: 'mcp-tool-name' }, 'search_memory'),
                    h('div', { className: 'mcp-tool-desc' }, 'Semantic search across all accessible Memory sections.')
                  ),
                  h('div', { className: 'mcp-tool-row' },
                    h('code', { className: 'mcp-tool-name' }, 'get_instructions'),
                    h('div', { className: 'mcp-tool-desc' }, 'Retrieve all Instructions in full — for system prompts.')
                  ),
                  h('div', { className: 'mcp-tool-row' },
                    h('code', { className: 'mcp-tool-name' }, 'list_sections'),
                    h('div', { className: 'mcp-tool-desc' }, 'List all sections accessible with the current API key.')
                  )
                )
              )
            )
          ) : null,

          /* ── Tool Schemas ── */
          tab === 'schemas' ? h('div', null,
            h('div', { className: 'info-box', style: { marginBottom: 20 } },
              'Copy and paste these JSON schemas into your agent\'s tool definitions.'
            ),
            !schemas
              ? h(U.Empty, { iconName: 'schema', title: 'Loading schemas…' })
              : h('div', null,
                  h(U.Accordion, { title: 'OpenAI — tools', defaultOpen: true },
                    h('div', { style: { padding: 0 } },
                      h(U.CodeBlock, { label: 'OpenAI', code: JSON.stringify(schemas.openai, null, 2) })
                    )
                  ),
                  h(U.Accordion, { title: 'Anthropic — tools' },
                    h('div', { style: { padding: 0 } },
                      h(U.CodeBlock, { label: 'Anthropic', code: JSON.stringify(schemas.anthropic, null, 2) })
                    )
                  ),
                  h(U.Accordion, { title: 'Google Gemini — function_declarations' },
                    h('div', { style: { padding: 0 } },
                      h(U.CodeBlock, { label: 'Gemini', code: JSON.stringify(schemas.google, null, 2) })
                    )
                  ),
                  h(U.Accordion, { title: 'Endpoint mapping' },
                    h('div', { style: { padding: 0 } },
                      h(U.CodeBlock, { label: 'Mapping', code: JSON.stringify(schemas.endpoint_mapping, null, 2) })
                    )
                  )
                )
          ) : null,

          /* ── Playground ── */
          tab === 'playground' ? h('div', null,
            h('div', { className: 'info-box' },
              'Execute live queries against the real API. Results replicate exactly what your agent receives.'
            ),
            h('div', { className: 'card playground-card' },
              h('div', { className: 'card-header' },
                h('h3', null, h(U.Icon, { name: 'play', size: 15 }), 'Live Query')
              ),
              h('form', { onSubmit: runTest, style: { padding: 20 } },
                h(U.Field, {
                  label: 'API Key',
                  hint: 'Auto-filled when you create a new key above.',
                },
                  h('input', {
                    value: testKey, placeholder: 'kc_live_…', required: true,
                    onChange: e => setTestKey(e.target.value),
                  })
                ),
                h(U.Field, { label: 'Search Query' },
                  h('input', {
                    value: testQuery, required: true,
                    placeholder: 'e.g. refund policy',
                    onChange: e => setTestQuery(e.target.value),
                  })
                ),
                h('button', { className: 'btn btn-primary', type: 'submit', disabled: testBusy },
                  testBusy ? h(U.Spinner) : h(U.Icon, { name: 'play', size: 14 }),
                  testBusy ? 'Running…' : 'Run Query'
                )
              ),
              testOut ? h('div', { className: 'playground-result' },
                testOut.error
                  ? h(U.Alert, { kind: 'error' }, testOut.error)
                  : (testOut.results && testOut.results.length
                      ? h('div', null,
                          h('div', {
                            style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 },
                          },
                            h('span', { style: { fontWeight: 600, color: 'var(--text)' } },
                              testOut.result_count + ' segments found'
                            ),
                            h('span', { style: { fontSize: 12, color: 'var(--text-3)' } },
                              'top score ' + testOut.top_score
                            )
                          ),
                          testOut.results.map(r =>
                            h('div', { className: 'result-item', key: r.chunk_id },
                              h('div', { className: 'result-header' },
                                h('span', { className: 'result-source' }, r.section_name + ' / ' + r.filename),
                                h('span', { className: 'result-score' }, r.score)
                              ),
                              h('div', { className: 'result-text' }, r.text)
                            )
                          )
                        )
                      : h(U.Alert, { kind: 'warn' }, 'No results — no relevant knowledge found for this query.')
                  )
              ) : null
            )
          ) : null
        )
      ),

      /* Create Key modal */
      showNew ? h(U.Modal, {
        title: 'New API Key',
        subtitle: 'Optionally restrict this key to specific sections.',
        iconName: 'key', icon: 'accent',
        onClose: () => setShowNew(false),
      },
        h('form', { onSubmit: create },
          h(U.Field, {
            label: 'Key Name',
            hint: 'Helps distinguish keys between integrations.',
          },
            h('input', {
              value: keyName, required: true, autoFocus: true,
              placeholder: 'e.g. Production Assistant',
              onChange: e => setKeyName(e.target.value),
            })
          ),
          h(U.Field, {
            label: 'Section Access',
            hint: 'Leave empty to grant access to all sections.',
          },
            sections.length === 0
              ? h('p', { style: { fontSize: 13, color: 'var(--text-3)' } },
                  'No sections yet. Create sections first.'
                )
              : h('div', { className: 'check-list' },
                  sections.map(s =>
                    h('label', { className: 'check-item', key: s.id },
                      h('input', {
                        type: 'checkbox',
                        checked: scoped.indexOf(s.id) >= 0,
                        onChange: e => setScoped(
                          e.target.checked
                            ? scoped.concat([s.id])
                            : scoped.filter(x => x !== s.id)
                        ),
                      }),
                      h('span', { className: 'check-item-name' }, s.name),
                      h(U.Tag, { type: s.type })
                    )
                  )
                )
          ),
          h('div', { className: 'modal-footer' },
            h('button', { type: 'button', className: 'btn btn-ghost', onClick: () => setShowNew(false) }, 'Cancel'),
            h('button', { type: 'submit', className: 'btn btn-primary' },
              h(U.Icon, { name: 'plus', size: 14 }), 'Create Key'
            )
          )
        )
      ) : null
    );
  }

  /* ══════════════════════════════════════════════════════════════════════
     ANALYTICS PAGE
     ══════════════════════════════════════════════════════════════════════ */
  function AnalyticsPage() {
    const [range, setRange] = useState('week');
    const [usage, setUsage] = useState(null);
    const [top, setTop] = useState(null);
    const [history, setHistory] = useState(null);
    const [hideContent, setHideContent] = useState(false);
    const [err, setErr] = useState('');
    const [loading, setLoading] = useState(true);

    useEffect(() => {
      setLoading(true); setErr('');
      Promise.all([
        API.usage(range),
        API.topQueries(range),
        API.requestHistory({ range, limit: 40, hide_content: hideContent }),
      ])
        .then(r => { setUsage(r[0]); setTop(r[1]); setHistory(r[2]); setLoading(false); })
        .catch(e => { setErr(e.message); setLoading(false); });
    }, [range, hideContent]);

    const RANGES = [
      ['day', 'Today'], ['week', 'Week'], ['month', 'Month'], ['quarter', '90 days'],
    ];

    if (err) return h('div', { className: 'page-content' }, h(U.Alert, { kind: 'error' }, err));

    const st = usage && usage.storage;
    const rq = usage && usage.requests;
    const series = rq
      ? (rq.series || []).map(p => {
          const d = new Date(p.t);
          return {
            label: rq.bucket === 'hour'
              ? d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
              : d.toLocaleDateString('en-US', { day: '2-digit', month: '2-digit' }),
            total: p.total, errors: p.errors,
          };
        })
      : [];

    const maxSection = st ? Math.max(1, ...(st.by_section || []).map(s => s.bytes)) : 1;
    const maxEndpoint = rq ? Math.max(1, ...(rq.by_endpoint || []).map(e => e.count)) : 1;

    return h('div', { className: 'page-content' },
      h('div', { className: 'page-head' },
        h('div', { className: 'page-head-left' },
          h('h1', { className: 'page-title' }, 'Analytics'),
          h('p', { className: 'page-sub' }, 'Queries, storage usage, and knowledge gaps.')
        ),
        h('div', { className: 'page-actions' },
          h('div', { className: 'range-tabs' },
            RANGES.map(r =>
              h('button', {
                key: r[0],
                className: 'range-tab' + (range === r[0] ? ' active' : ''),
                onClick: () => setRange(r[0]),
              }, r[1])
            )
          )
        )
      ),

      /* Storage warning */
      (st && st.critical) ? h(U.Alert, { kind: 'error' },
        'Storage nearly full: ' + st.percent_used + '% used. Delete files or upgrade.'
      ) : (st && st.warning) ? h(U.Alert, { kind: 'warn' },
        st.percent_used + '% of storage used.'
      ) : null,

      /* Metric row */
      loading
        ? h('div', { className: 'grid grid-4 mb-6' },
            h(U.SkeletonStat), h(U.SkeletonStat), h(U.SkeletonStat), h(U.SkeletonStat)
          )
        : h('div', { className: 'grid grid-4 mb-6' },
            h(U.Stat, { k: 'Requests', v: rq.total, d: 'this period' }),
            h(U.Stat, { k: 'Avg Latency', v: rq.avg_latency_ms != null ? rq.avg_latency_ms + ' ms' : '—', d: 'search + response' }),
            h(U.Stat, { k: 'Knowledge Gaps', v: rq.empty_result_searches, d: 'queries with no results' }),
            h(U.Stat, { k: 'Total Chunks', v: usage.totals.chunks, d: usage.totals.files + ' files indexed' })
          ),

      /* Charts row */
      h('div', { className: 'grid grid-2 mb-6' },
        h('div', { className: 'card' },
          h('div', { className: 'card-header' },
            h('h3', null, h(U.Icon, { name: 'analytics', size: 15 }), 'Queries Over Time'),
            h('span', { className: 'card-sub' }, rq ? (rq.bucket === 'hour' ? 'Hourly' : 'Daily') : '')
          ),
          h('div', { className: 'card-body' },
            h(U.BarChart, { data: series })
          )
        ),
        h('div', { className: 'card' },
          h('div', { className: 'card-header' },
            h('h3', null, h(U.Icon, { name: 'cpu', size: 15 }), 'Storage'),
            st ? h('span', { className: 'card-sub' }, fmtB(st.used_bytes) + ' / ' + fmtB(st.limit_bytes)) : null
          ),
          h('div', { className: 'card-body' },
            st ? h('div', null,
              h(U.QuotaBar, { percent: st.percent_used, warning: st.warning, critical: st.critical }),
              h('p', { style: { fontSize: 12, color: 'var(--text-3)', margin: '8px 0 16px' } },
                st.percent_used + '% used · ' + st.plan + ' plan · ' + fmtB(st.available_bytes) + ' free'
              ),
              (st.by_section || []).length === 0
                ? h('p', { style: { fontSize: 13, color: 'var(--text-3)' } }, 'No section data.')
                : st.by_section.map(s =>
                    h(U.HBar, {
                      key: s.section_id, label: s.name,
                      value: s.bytes, max: maxSection, display: fmtB(s.bytes),
                    })
                  )
            ) : null
          )
        )
      ),

      /* Endpoint load + Knowledge Gaps */
      h('div', { className: 'grid grid-2 mb-6' },
        h('div', { className: 'card' },
          h('div', { className: 'card-header' },
            h('h3', null, h(U.Icon, { name: 'server', size: 15 }), 'Endpoint Load')
          ),
          h('div', { className: 'card-body' },
            rq && (rq.by_endpoint || []).length > 0
              ? rq.by_endpoint.map(e =>
                  h(U.HBar, {
                    key: e.endpoint, label: e.endpoint, value: e.count,
                    max: maxEndpoint,
                    display: e.count + (e.avg_latency_ms ? ' · ' + e.avg_latency_ms + 'ms' : ''),
                  })
                )
              : h('p', { style: { fontSize: 13, color: 'var(--text-3)' } }, 'No requests yet.')
          )
        ),
        h('div', { className: 'card' },
          h('div', { className: 'card-header' },
            h('h3', null, h(U.Icon, { name: 'search', size: 15 }), 'Knowledge Gaps'),
            h('span', { className: 'card-sub' }, 'Queries that returned no results')
          ),
          h('div', null,
            (!top || !top.knowledge_gaps.length)
              ? h('div', { className: 'card-body' },
                  h('p', { style: { fontSize: 13, color: 'var(--text-3)' } },
                    'No gaps — all queries returned results. Great coverage!'
                  )
                )
              : h('div', { className: 'table-wrap' },
                  h('table', { className: 'tbl' },
                    h('thead', null, h('tr', null,
                      h('th', null, 'Query'), h('th', null, 'Count')
                    )),
                    h('tbody', null,
                      top.knowledge_gaps.slice(0, 8).map((g, i) =>
                        h('tr', { key: i },
                          h('td', { className: 'trunc' }, g.query),
                          h('td', { className: 'num' }, g.count)
                        )
                      )
                    )
                  )
                )
          )
        )
      ),

      /* Popular queries */
      h('div', { className: 'card mb-6' },
        h('div', { className: 'card-header' },
          h('h3', null, h(U.Icon, { name: 'analytics', size: 15 }), 'Popular Queries'),
          h('span', { className: 'card-sub' }, 'Most frequent agent searches')
        ),
        (!top || !top.top_queries.length)
          ? h('div', { className: 'card-body' },
              h('p', { style: { fontSize: 13, color: 'var(--text-3)' } }, 'No query data for this period.')
            )
          : h('div', { className: 'table-wrap' },
              h('table', { className: 'tbl' },
                h('thead', null, h('tr', null,
                  h('th', null, 'Query'), h('th', null, 'Count'),
                  h('th', null, 'Avg Results'), h('th', null, 'Avg Relevance')
                )),
                h('tbody', null,
                  top.top_queries.slice(0, 10).map((q, i) =>
                    h('tr', { key: i },
                      h('td', { className: 'trunc' }, q.query),
                      h('td', { className: 'num' }, q.count),
                      h('td', { className: 'num' }, q.avg_results != null ? q.avg_results : '—'),
                      h('td', { className: 'num' }, q.avg_score != null ? q.avg_score : '—')
                    )
                  )
                )
              )
            )
      ),

      /* Request log */
      h('div', { className: 'card' },
        h('div', { className: 'card-header' },
          h('h3', null, h(U.Icon, { name: 'file', size: 15 }), 'Request Log'),
          h('label', {
            style: { display: 'flex', alignItems: 'center', gap: 7, fontSize: 12, color: 'var(--text-2)', cursor: 'pointer' },
          },
            h('input', {
              type: 'checkbox', checked: hideContent,
              style: { accentColor: 'var(--accent)', width: 14, height: 14 },
              onChange: e => setHideContent(e.target.checked),
            }),
            'Hide query content'
          )
        ),
        (!history || !history.requests.length)
          ? h('div', { className: 'card-body' },
              h('p', { style: { fontSize: 13, color: 'var(--text-3)' } }, 'No requests in this period.')
            )
          : h('div', { className: 'table-wrap' },
              h('table', { className: 'tbl' },
                h('thead', null, h('tr', null,
                  h('th', null, 'Time'), h('th', null, 'Endpoint'), h('th', null, 'Transport'),
                  h('th', null, 'Section'), h('th', null, 'Query'), h('th', null, 'Found'),
                  h('th', null, 'Latency'), h('th', null, 'Code')
                )),
                h('tbody', null,
                  history.requests.map(r =>
                    h('tr', { key: r.id },
                      h('td', { style: { whiteSpace: 'nowrap', fontSize: 12 } }, fmtD(r.created_at)),
                      h('td', null, h('code', { style: { fontSize: 11 } }, r.endpoint)),
                      h('td', null, h(U.Tag, { type: 'neutral', label: r.transport })),
                      h('td', null, r.section || '—'),
                      h('td', { className: 'trunc' },
                        r.query_redacted
                          ? h('span', { style: { color: 'var(--text-3)', fontStyle: 'italic', fontSize: 12 } }, 'hidden')
                          : (r.query || '—')
                      ),
                      h('td', { className: 'num' }, r.result_count != null ? r.result_count : '—'),
                      h('td', { className: 'num' }, r.latency_ms != null ? r.latency_ms + ' ms' : '—'),
                      h('td', {
                        className: 'num',
                        style: { color: r.status_code >= 400 ? 'var(--danger)' : 'var(--ok)', fontWeight: 600 },
                      }, r.status_code)
                    )
                  )
                )
              )
            )
      )
    );
  }

  /* ══════════════════════════════════════════════════════════════════════
     OVERVIEW PAGE
     ══════════════════════════════════════════════════════════════════════ */
  function OverviewPage({ user, go }) {
    const [usage, setUsage] = useState(null);
    const [sections, setSections] = useState([]);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
      Promise.all([API.usage('week'), API.listSections()])
        .then(r => { setUsage(r[0]); setSections(r[1].sections); setLoading(false); })
        .catch(() => setLoading(false));
    }, []);

    const instrCount = sections.filter(s => s.type === 'instruction').length;
    const memCount   = sections.filter(s => s.type === 'memory').length;

    const ENDPOINTS = [
      { method: 'GET',  path: '/api/v1/instructions', desc: 'Full instructions' },
      { method: 'POST', path: '/api/v1/memory/search', desc: 'Semantic search' },
      { method: 'GET',  path: '/api/v1/context',       desc: 'Combined context' },
      { method: 'POST', path: '/mcp',                   desc: 'MCP JSON-RPC' },
      { method: 'GET',  path: '/api/docs',              desc: 'OpenAPI spec' },
    ];

    return h('div', { className: 'page-content' },

      /* Welcome banner */
      h('div', { className: 'overview-welcome' },
        h('h2', null, 'Good day', user && user.email ? ', ' + user.email.split('@')[0] : ''),
        h('p', null, 'Your knowledge storage for AI agents. Upload documents, generate API keys, and connect your agents in minutes.')
      ),

      /* Stats */
      loading
        ? h('div', { className: 'grid grid-4 mb-6' },
            h(U.SkeletonStat), h(U.SkeletonStat), h(U.SkeletonStat), h(U.SkeletonStat)
          )
        : h('div', { className: 'grid grid-4 mb-6' },
            h(U.Stat, { k: 'Instruction Sections', v: instrCount, d: 'delivered in full' }),
            h(U.Stat, { k: 'Memory Sections', v: memCount, d: 'semantic search' }),
            h(U.Stat, { k: 'Total Files', v: usage ? usage.totals.files : '—', d: usage ? usage.totals.chunks + ' chunks' : '' }),
            h(U.Stat, { k: 'Requests (week)', v: usage ? usage.requests.total : '—' })
          ),

      usage && usage.storage.warning
        ? h(U.Alert, { kind: usage.storage.critical ? 'error' : 'warn' },
            usage.storage.percent_used + '% of ' + fmtB(usage.storage.limit_bytes) + ' used.'
          )
        : null,

      /* Two-column cards */
      h('div', { className: 'grid grid-2' },

        h('div', { className: 'card' },
          h('div', { className: 'card-header' },
            h('h3', null, h(U.Icon, { name: 'bolt', size: 15 }), 'Getting Started')
          ),
          h('div', { className: 'card-body' },
            h('div', { className: 'setup-steps' },
              h('div', { className: 'setup-step' + (instrCount > 0 ? ' done' : '') },
                h('div', { className: 'step-num' },
                  instrCount > 0 ? h(U.Icon, { name: 'check', size: 13 }) : '1'
                ),
                h('div', { className: 'step-body' },
                  h('strong', null, 'Create an Instructions section'),
                  h('span', null, 'Add your agent\'s rules, role, and guidelines.')
                )
              ),
              h('div', { className: 'setup-step' + (memCount > 0 ? ' done' : '') },
                h('div', { className: 'step-num' },
                  memCount > 0 ? h(U.Icon, { name: 'check', size: 13 }) : '2'
                ),
                h('div', { className: 'step-body' },
                  h('strong', null, 'Create a Memory section'),
                  h('span', null, 'Upload product docs, FAQs, or knowledge base files.')
                )
              ),
              h('div', { className: 'setup-step' },
                h('div', { className: 'step-num' }, '3'),
                h('div', { className: 'step-body' },
                  h('strong', null, 'Generate an API key'),
                  h('span', null, 'Go to Developer and create a key for your integration.')
                )
              ),
              h('div', { className: 'setup-step' },
                h('div', { className: 'step-num' }, '4'),
                h('div', { className: 'step-body' },
                  h('strong', null, 'Connect your agent'),
                  h('span', null, 'Use REST, MCP, or function calling — same API, your choice.')
                )
              )
            ),
            h('div', { style: { display: 'flex', gap: 8, marginTop: 20 } },
              h('button', { className: 'btn btn-primary btn-sm', onClick: () => go('sections') },
                h(U.Icon, { name: 'sections', size: 13 }), 'Open Sections'
              ),
              h('button', { className: 'btn btn-ghost btn-sm', onClick: () => go('developer') },
                h(U.Icon, { name: 'key', size: 13 }), 'Create API Key'
              )
            )
          )
        ),

        h('div', { className: 'card' },
          h('div', { className: 'card-header' },
            h('h3', null, h(U.Icon, { name: 'code', size: 15 }), 'API Endpoints')
          ),
          h('div', { className: 'card-body', style: { paddingTop: 4 } },
            h('div', { className: 'endpoints-list' },
              ENDPOINTS.map((ep, i) =>
                h('div', { className: 'endpoint-row', key: i },
                  h('span', { className: 'endpoint-method method-' + ep.method.toLowerCase() },
                    ep.method
                  ),
                  h('code', { className: 'endpoint-path' }, ep.path),
                  h('span', { className: 'endpoint-desc' }, ep.desc)
                )
              )
            ),
            h('a', {
              href: '/api/docs', target: '_blank', rel: 'noopener',
              style: { display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, marginTop: 16, color: 'var(--accent)' },
            },
              h(U.Icon, { name: 'code', size: 13 }), 'Open interactive API docs'
            )
          )
        )
      )
    );
  }

  /* ══════════════════════════════════════════════════════════════════════
     APP SHELL
     ══════════════════════════════════════════════════════════════════════ */
  function App() {
    const [user, setUser] = useState(undefined);
    const [page, setPage] = useState('overview');
    const [openSection, setOpenSection] = useState(null);
    const [usage, setUsage] = useState(null);
    const [toasts, setToasts] = useState([]);

    /* Toast queue */
    const toast = useCallback((msg, kind = 'ok') => {
      const id = Date.now();
      setToasts(prev => [...prev, { id, msg, kind }]);
      setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), 2800);
    }, []);

    /* Session check */
    useEffect(() => {
      API.me()
        .then(d => setUser(d.user))
        .catch(() => setUser(null));
    }, []);

    /* Refresh quota on page change */
    const refreshQuota = useCallback(() => {
      if (!user) return;
      API.usage('day').then(d => setUsage(d.storage)).catch(() => {});
    }, [user]);

    useEffect(() => { refreshQuota(); }, [refreshQuota, page, openSection]);

    /* Boot state */
    if (user === undefined) {
      return h('div', { className: 'boot' },
        h('div', { className: 'boot-logo' }, 'KC'),
        h('div', { className: 'boot-spinner' }),
        h('p', null, 'Loading…')
      );
    }

    /* Auth */
    if (user === null) {
      return h(AuthScreen, { onAuth: u => { setUser(u); setPage('overview'); } });
    }

    function go(p) { setOpenSection(null); setPage(p); }

    const NAV = [
      { id: 'overview',  icon: 'home',      label: 'Overview' },
      { id: 'sections',  icon: 'sections',  label: 'Sections' },
      { id: 'developer', icon: 'developer', label: 'Developer' },
      { id: 'analytics', icon: 'analytics', label: 'Analytics' },
    ];

    let content;
    if (openSection) {
      content = h(SectionDetail, { sectionId: openSection, toast, onBack: () => setOpenSection(null) });
    } else if (page === 'overview') {
      content = h(OverviewPage, { user, go });
    } else if (page === 'sections') {
      content = h(SectionsPage, { onOpen: setOpenSection, toast });
    } else if (page === 'developer') {
      content = h(DeveloperPage, { toast });
    } else {
      content = h(AnalyticsPage);
    }

    const isActive = id =>
      !openSection && page === id
        ? 'nav-item active'
        : id === 'sections' && openSection
        ? 'nav-item active'
        : 'nav-item';

    return h('div', { className: 'shell' },

      /* ── Sidebar ── */
      h('aside', { className: 'sidebar', role: 'navigation', 'aria-label': 'Main navigation' },
        h('div', { className: 'sidebar-brand' },
          h('div', { className: 'brand-mark' }, 'KC'),
          h('span', { className: 'brand-name' }, 'Knowledge Cloud')
        ),
        h('div', { className: 'sidebar-nav' },
          NAV.map(n =>
            h('button', {
              key: n.id,
              className: isActive(n.id),
              onClick: () => go(n.id),
              'aria-current': isActive(n.id).includes('active') ? 'page' : undefined,
            },
              h(U.Icon, { name: n.icon, size: 16 }),
              h('span', { className: 'nav-label' }, n.label)
            )
          )
        ),
        h('div', { className: 'sidebar-foot' },
          usage ? h('div', { className: 'quota-mini' },
            h('div', { className: 'quota-mini-labels' },
              h('span', null, fmtB(usage.used_bytes)),
              h('span', null, usage.percent_used + '%')
            ),
            h('div', { className: 'quota-track' },
              h('div', {
                className: 'quota-fill' + (usage.critical ? ' crit' : usage.warning ? ' warn' : ''),
                style: { width: Math.min(100, usage.percent_used) + '%' },
              })
            )
          ) : null,
          h('div', { className: 'user-row' },
            h('div', { className: 'avatar' }, (user.email || '?')[0].toUpperCase()),
            h('div', { className: 'user-email', title: user.email }, user.email),
            h('button', {
              className: 'btn btn-icon sm',
              title: 'Sign out',
              onClick: () => API.logout().then(() => setUser(null)),
              'aria-label': 'Sign out',
            }, h(U.Icon, { name: 'logout', size: 14 }))
          )
        )
      ),

      /* ── Main ── */
      h('main', { className: 'main', role: 'main' }, content),

      /* ── Toasts ── */
      h('div', { className: 'toast-container', 'aria-live': 'polite' },
        toasts.map(t =>
          h('div', { key: t.id, className: 'toast toast-' + t.kind },
            h('span', { className: 'toast-icon' },
              h(U.Icon, { name: t.kind === 'ok' ? 'check_circle' : 'alert_circle', size: 16 })
            ),
            h('span', null, t.msg)
          )
        )
      )
    );
  }

  ReactDOM.createRoot(document.getElementById('root')).render(h(App));
})();
