(function () {
  'use strict';

  // ------------------------------------------------------------------ constants
  const PAGE_TITLES = {
    play: 'Играть', builds: 'Сборки', content: 'Контент', servers: 'Серверы',
    friends: 'Друзья', tunnel: 'Туннель', support: 'Поддержать проект', settings: 'Настройки',
  };
  const ACCENTS = ['green', 'purple', 'blue', 'gold'];
  const LOADER_COVERS = {
    Vanilla: 'bg_forest.jpg', Fabric: 'bg_cherry.jpg', Forge: 'bg_nether.jpg',
    NeoForge: 'bg_cave.jpg', Quilt: 'bg_ocean.jpg',
  };
  const BG_FALLBACK = [
    { name: 'bg_forest.jpg', title: 'Лес' }, { name: 'bg_cherry.jpg', title: 'Сакура' },
    { name: 'bg_night.jpg', title: 'Ночь' }, { name: 'bg_day.jpg', title: 'Свет' },
    { name: 'bg_cave.jpg', title: 'Пещера' }, { name: 'bg_nether.jpg', title: 'Незер' },
    { name: 'bg_end.jpg', title: 'Край' }, { name: 'bg_ocean.jpg', title: 'Океан' },
    { name: 'bg_village.jpg', title: 'Деревня' },
  ];
  const NICK_RE = /^[A-Za-z0-9_]{1,16}$/;
  const POPULAR_VERSIONS = ['1.21.4', '1.21.1', '1.20.6', '1.20.1', '1.19.4', '1.18.2', '1.16.5', '1.12.2', '1.8.9'];
  const NICK_A = ['Swift', 'Pixel', 'Craft', 'Lucky', 'Iron', 'Shadow', 'Frost', 'Blaze', 'Ender', 'Nova', 'Turbo', 'Epic', 'Silent', 'Neon', 'Cosmic', 'Golden'];
  const NICK_B = ['Steve', 'Alex', 'Miner', 'Wolf', 'Dragon', 'Fox', 'Blade', 'Knight', 'Builder', 'Gamer', 'Creeper', 'Pilot', 'Ghost', 'Tiger', 'Scout', 'Raven'];
  const ROOM_RE = /^[A-Z0-9]{6}$/;

  // ------------------------------------------------------------------ поддержка проекта
  // Добавляй способы поддержки сюда — вкладка «Поддержать» обновится сама.
  // Поля: title (название), desc (короткое описание), url (ссылка https://...),
  //       icon (heart | card | star | gift) или image (путь к картинке, например '../assets/icon.png'),
  //       action (текст на карточке, необязательно).
  // Пример:
  //   { title: 'Boosty', desc: 'Разовая поддержка или подписка', url: 'https://boosty.to/...', icon: 'heart', action: 'Открыть' },
  const SUPPORT_METHODS = [
    {
      title: 'Telegram канал',
      desc: 'Новости лаунчера и жизнь разработчика',
      url: 'https://t.me/Spooxydev',
      image: '../assets/support_telegram.png',
      action: 'Подписаться',
    },
    {
      title: 'DonationAlerts',
      desc: 'Поддержать разработку донатом',
      url: 'https://www.donationalerts.com/r/spoox',
      image: '../assets/support_donationalerts.png',
      action: 'Поддержать',
    },
  ];
  const SUPPORT_ICONS = {
    heart: '<path d="M12 20.5S3.5 15.2 3.5 9.3A4.8 4.8 0 0 1 12 6.6a4.8 4.8 0 0 1 8.5 2.7c0 5.9-8.5 11.2-8.5 11.2z"/>',
    card: '<rect x="2.5" y="5" width="19" height="14" rx="3"/><path d="M2.5 10h19"/><path d="M6.5 15h4"/>',
    star: '<path d="M12 3.5l2.6 5.5 6 .8-4.4 4.2 1.1 6-5.3-2.9-5.3 2.9 1.1-6L3.4 9.8l6-.8L12 3.5z"/>',
    gift: '<rect x="3.5" y="8" width="17" height="4" rx="1"/><path d="M5 12v7.5h14V12"/><path d="M12 8v11.5"/><path d="M12 8S10.8 4 8.4 4a2.2 2.2 0 0 0 0 4H12zM12 8s1.2-4 3.6-4a2.2 2.2 0 0 1 0 4H12z"/>',
  };

  const state = {
    config: {},
    builds: [],
    activeId: null,
    backgrounds: [],
    loaders: [],
    history: [],
    servers: [],
    friends: [],
    specs: null,
    specsLoaded: false,
    mods: [],
    versionsCache: {},
    versionReq: 0,
    editingId: null,
    busy: false,
    tab: 'play',
    tunnel: { running: false, status: 'idle', address: '', error: '', log: [] },
    tunnelRole: 'host',
    tunnelTimer: null,
    supportItems: [],
    modsCatalog: { items: [], total: 0, offset: 0, limit: 24, query: '', version: '', loader: 'fabric', loading: false, source: 'modrinth' },
    installedMods: [],
    bgLayer: 'bgA',
    appVersion: '1.0.0',
    defaultMcDir: '',
    javaInfo: null,
  };

  // ------------------------------------------------------------------ tiny helpers
  function $(id) { return document.getElementById(id); }

  function fmtNum(n) {
    n = Number(n || 0);
    if (n >= 1000000) return (n / 1000000).toFixed(1).replace(/\.0$/, '') + 'M';
    if (n >= 1000) return (n / 1000).toFixed(1).replace(/\.0$/, '') + 'K';
    return String(Math.round(n));
  }

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  }

  function plural(n, forms) {
    const a = Math.abs(n) % 100;
    const b = a % 10;
    if (a > 10 && a < 20) return n + ' ' + forms[2];
    if (b > 1 && b < 5) return n + ' ' + forms[1];
    if (b === 1) return n + ' ' + forms[0];
    return n + ' ' + forms[2];
  }

  function fmtSize(bytes) {
    const n = Number(bytes) || 0;
    if (n >= 1048576) return (n / 1048576).toFixed(1) + ' MB';
    if (n >= 1024) return Math.round(n / 1024) + ' KB';
    return n + ' B';
  }

  function fmtTime(ts) {
    if (!ts) return '';
    const d = new Date(ts * 1000);
    const now = new Date();
    const pad = function (n) { return String(n).padStart(2, '0'); };
    const hm = pad(d.getHours()) + ':' + pad(d.getMinutes());
    if (d.toDateString() === now.toDateString()) return 'сегодня, ' + hm;
    return pad(d.getDate()) + '.' + pad(d.getMonth() + 1) + ', ' + hm;
  }

  let toastTimer = null;
  function showToast(message, type) {
    const toast = $('toast');
    if (!toast) return;
    toast.textContent = String(message == null ? '' : message);
    toast.className = 'toast show ' + (type || 'info');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.classList.remove('show'); }, type === 'error' ? 5200 : 3200);
  }

  // ------------------------------------------------------------------ browser demo mode (for website preview)
  function setupBrowserDemo() {
    if (window.pywebview && window.pywebview.api) return;
    const demo = {
      config: { username: 'Player', ram_gb: 4, version: '1.21.4', loader: 'Fabric', accent: 'green', background: 'bg_forest.jpg', minecraft_directory: 'C:/Users/Player/AppData/Roaming/.minecraft' },
      builds: [
        { id: 1, name: 'Fabric 1.21.4', version: '1.21.4', loader: 'Fabric', ram_gb: 4, description: 'Сборка для игры и модов', is_active: 1 },
        { id: 2, name: 'Vanilla 1.21.1', version: '1.21.1', loader: 'Vanilla', ram_gb: 4, description: 'Чистый Minecraft', is_active: 0 },
      ],
      activeId: 1,
      servers: [{ id: 1, name: 'Hypixel', host: 'mc.hypixel.net', port: 25565 }],
      friends: [{ id: 1, name: 'Steve' }],
      installed: [],
    };
    const ok = (extra) => Object.assign({ ok: true }, extra || {});
    window.__veloce_demo = true;
    window.pywebview = {
      api: {
        async get_init() {
          return ok({ config: demo.config, builds: demo.builds, activeId: demo.activeId, backgrounds: window.__demo_backgrounds || null, loaders: [
            {value:'Vanilla',label:'Vanilla'},{value:'Fabric',label:'Fabric'},{value:'Forge',label:'Forge'},{value:'Quilt',label:'Quilt'},{value:'NeoForge',label:'NeoForge'}
          ], appVersion: '1.0.0', minecraftDir: demo.config.minecraft_directory, dataDir: 'demo' });
        },
        async get_versions() {
          return ok({ versions: ['1.21.4','1.21.1','1.20.6','1.20.4','1.20.1','1.19.4','1.18.2','1.16.5','1.12.2','1.8.9'], latest: '1.21.4' });
        },
        async list_builds() { return ok({ builds: demo.builds, activeId: demo.activeId }); },
        async save_build(payload) {
          const b = Object.assign({ id: demo.builds.length + 1, is_active: demo.builds.length ? 0 : 1 }, payload || {});
          demo.builds.unshift(b); return ok({ build: b, builds: demo.builds });
        },
        async delete_build(id) { demo.builds = demo.builds.filter(b=>b.id!=id); if(!demo.builds.find(b=>b.is_active)&&demo.builds[0]) demo.builds[0].is_active=1; demo.activeId=(demo.builds.find(b=>b.is_active)||{}).id; return ok({builds:demo.builds, activeId:demo.activeId}); },
        async set_active_build(id) { demo.builds.forEach(b=>b.is_active=(b.id==id?1:0)); demo.activeId=id; return ok({builds:demo.builds, activeId:demo.activeId}); },
        async save_config(patch) { demo.config = Object.assign({}, demo.config, patch||{}); return ok({config: demo.config}); },
        async get_system_specs() { return ok({ ram_gb:16, cpu:'Demo CPU', cores:8, gpu:'Demo GPU', recommended_ram_gb:4 }); },
        async list_servers() { return ok({ servers: demo.servers }); },
        async add_server(payload) { const s={id:demo.servers.length+1, name:payload.name, host:payload.host, port:payload.port||25565}; demo.servers.push(s); return ok({server:s, servers:demo.servers}); },
        async remove_server(id) { demo.servers = demo.servers.filter(s=>s.id!=id); return ok({servers:demo.servers}); },
        async list_friends() { return ok({ friends: demo.friends }); },
        async add_friend(payload) { const f={id:demo.friends.length+1, name:payload.name}; demo.friends.push(f); return ok({friend:f, friends:demo.friends}); },
        async remove_friend(id) { demo.friends = demo.friends.filter(f=>f.id!=id); return ok({friends:demo.friends}); },
        async search_mods(payload) {
          try {
            const q = encodeURIComponent((payload&&payload.query)||'');
            const ver = encodeURIComponent((payload&&payload.version)||'');
            const loader = encodeURIComponent((payload&&payload.loader)||'fabric');
            const limit = encodeURIComponent((payload&&payload.limit)||24);
            const offset = encodeURIComponent((payload&&payload.offset)||0);
            const facets = encodeURIComponent(JSON.stringify([['project_type:mod'], ...(ver?[[`versions:${decodeURIComponent(ver)}`]]:[]), ...(loader?[[`categories:${decodeURIComponent(loader)}`]]:[])]));
            const url = `https://api.modrinth.com/v2/search?query=${q}&facets=${facets}&limit=${limit}&offset=${offset}`;
            const r = await fetch(url);
            const data = await r.json();
            const hits = data.hits || [];
            return ok({ items: hits.map(h => ({ slug:h.slug, project_id:h.project_id, title:h.title, description:h.description, icon_url:h.icon_url, downloads:h.downloads, author:h.author, page_url:`https://modrinth.com/mod/${h.slug}`, installed: demo.installed.includes(h.slug) })), total:data.total_hits||0, offset:data.offset||0, limit:data.limit||24 });
          } catch (e) {
            const sample = [
              {slug:'sodium',project_id:'AANobbMI',title:'Sodium',description:'Современный мод оптимизации рендеринга для Minecraft.',icon_url:'https://cdn.modrinth.com/data/AANobbMI/icon.png',downloads:267000000,author:'jellysquid3',page_url:'https://modrinth.com/mod/sodium',installed:false},
              {slug:'lithium',project_id:'gvQqBUqZ',title:'Lithium',description:'Оптимизация игровой логики и серверной части без изменения механик.',icon_url:'https://cdn.modrinth.com/data/gvQqBUqZ/icon.png',downloads:180000000,author:'jellysquid3',page_url:'https://modrinth.com/mod/lithium',installed:false},
              {slug:'iris',project_id:'YL57xq9U',title:'Iris Shaders',description:'Шейдеры для Fabric/Sodium.',icon_url:'https://cdn.modrinth.com/data/YL57xq9U/icon.png',downloads:150000000,author:'coderbot',page_url:'https://modrinth.com/mod/iris',installed:false},
            ].filter(m => !payload?.query || m.title.toLowerCase().includes(String(payload.query).toLowerCase()));
            return ok({ items: sample, total: sample.length, offset:0, limit:24 });
          }
        },
        async install_mod() { return {ok:false, error:'В веб-превью установка модов недоступна. Скачай лаунчер.'}; },
        async list_mods() { return ok({ items: [] }); },
        async delete_mod() { return {ok:false, error:'В веб-превью удаление недоступно.'}; },
        async launch() { return {ok:false, error:'В веб-превью запуск Minecraft недоступен. Скачай Veloce Launcher для Windows.'}; },
        async install_version() { return {ok:false, error:'В веб-превью установка недоступна. Скачай Veloce Launcher.'}; },
        async detect_java() { return ok({ found:false, path:'', message:'Веб-превью' }); },
        async open_url(url) { if(url) window.open(url, '_blank'); return ok(); },
        async tunnel_start() { return {ok:false, error:'Туннель доступен в приложении Veloce Launcher.'}; },
        async tunnel_stop() { return ok({status:'idle'}); },
        async tunnel_status() { return ok({status:'idle', running:false, log:[]}); },
        async detect_lan_port() { return {ok:true, port:null}; },
      }
    };
    window.pywebview.api = new Proxy(window.pywebview.api, {
      get(target, prop) {
        if (prop in target) return target[prop];
        return async () => ({ ok: true });
      }
    });
  }
  setupBrowserDemo();

  // ------------------------------------------------------------------ pywebview bridge
  async function rawApi(name) {
    const api = window.pywebview && window.pywebview.api;
    if (!api || typeof api[name] !== 'function') {
      throw new Error('Связь с лаунчером недоступна (' + name + ').');
    }
    const args = Array.prototype.slice.call(arguments, 1);
    const res = await api[name].apply(api, args);
    return res == null ? { ok: true } : res;
  }

  async function api(name) {
    const args = Array.prototype.slice.call(arguments, 1);
    const res = await rawApi.apply(null, [name].concat(args));
    if (res && res.ok === false) throw new Error(res.error || 'Не удалось выполнить действие.');
    return res;
  }

  async function copyText(text, okMessage) {
    const value = String(text || '').trim();
    if (!value) return false;
    try {
      await navigator.clipboard.writeText(value);
    } catch (err) {
      try {
        const area = document.createElement('textarea');
        area.value = value;
        area.style.position = 'fixed';
        area.style.opacity = '0';
        document.body.appendChild(area);
        area.select();
        document.execCommand('copy');
        area.remove();
      } catch (err2) { /* clipboard unavailable */ }
    }
    showToast(okMessage || 'Скопировано.', 'success');
    return true;
  }

  // ------------------------------------------------------------------ modal
  let modalResolve = null;
  function openModal(opts) {
    const options = opts || {};
    return new Promise(function (resolve) {
      modalResolve = resolve;
      $('modalTitle').textContent = options.title || 'Подтверждение';
      $('modalText').textContent = options.text || '';
      $('modalOk').textContent = options.okText || 'Подтвердить';
      $('modalCancel').textContent = options.cancelText || 'Отмена';
      $('modalOk').className = 'btn ' + (options.danger ? 'btn-danger' : 'btn-primary');
      $('modal').hidden = false;
    });
  }
  function closeModal(result) {
    if (!modalResolve) return;
    const resolve = modalResolve;
    modalResolve = null;
    $('modal').hidden = true;
    resolve(result);
  }

  // ------------------------------------------------------------------ backgrounds / accent
  function bgUrl(name) { return '../assets/' + encodeURIComponent(name); }

  function bgTitle(name) {
    const list = state.backgrounds.length ? state.backgrounds : BG_FALLBACK;
    const found = list.find(function (b) { return b.name === name; });
    return found ? found.title : name;
  }

  function markActiveBackground() {
    const current = state.config.background || 'bg_forest.jpg';
    document.querySelectorAll('.bg-tile').forEach(function (tile) {
      tile.classList.toggle('active', tile.dataset.bg === current);
    });
  }

  function setBackground(name, instant) {
    const list = state.backgrounds.length ? state.backgrounds : BG_FALLBACK;
    const valid = list.some(function (b) { return b.name === name; }) ? name : 'bg_forest.jpg';
    const url = bgUrl(valid);
    const incoming = $(state.bgLayer === 'bgA' ? 'bgB' : 'bgA');
    const current = $(state.bgLayer);
    if (!incoming || !current) return;
    incoming.style.backgroundImage = 'url("' + url + '")';
    if (instant) {
      incoming.style.transition = 'none';
      current.style.transition = 'none';
    }
    void incoming.offsetWidth;
    incoming.classList.add('show');
    current.classList.remove('show');
    if (instant) {
      void incoming.offsetWidth;
      incoming.style.transition = '';
      current.style.transition = '';
    }
    state.bgLayer = state.bgLayer === 'bgA' ? 'bgB' : 'bgA';
    const heroArt = $('heroArt');
    if (heroArt) heroArt.style.backgroundImage = 'url("' + url + '")';
    state.config.background = valid;
    markActiveBackground();
  }

  async function applyBackground(name) {
    setBackground(name, false);
    try {
      const res = await rawApi('save_config', { background: name });
      if (res.ok && res.config) state.config = res.config;
      showToast('Фон изменён: ' + bgTitle(name), 'success');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  function renderBackgrounds() {
    const list = state.backgrounds.length ? state.backgrounds : BG_FALLBACK;
    const wrap = $('bgPicker');
    if (!wrap) return;
    wrap.innerHTML = '';
    list.forEach(function (bg) {
      const tile = document.createElement('button');
      tile.type = 'button';
      tile.className = 'bg-tile';
      tile.dataset.bg = bg.name;
      tile.title = bg.title;
      tile.innerHTML =
        '<span class="bg-thumb" style="background-image:url(\'' + bgUrl(bg.name) + '\')"></span>' +
        '<span class="bg-name">' + esc(bg.title) + '</span>' +
        '<span class="bg-check"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 12.5l5 5 10-11"/></svg></span>';
      tile.addEventListener('click', function () { applyBackground(bg.name); });
      wrap.appendChild(tile);
    });
    markActiveBackground();
  }

  function applyAccent(accent, persist) {
    const value = ACCENTS.indexOf(accent) !== -1 ? accent : 'green';
    document.body.dataset.accent = value;
    document.querySelectorAll('.accent-option').forEach(function (btn) {
      btn.classList.toggle('active', btn.dataset.accent === value);
    });
    state.config.accent = value;
    if (!persist) return;
    rawApi('save_config', { accent: value }).then(function (res) {
      if (res.ok && res.config) state.config = res.config;
      showToast('Акцент изменён.', 'success');
    }).catch(function (err) { showToast(err.message, 'error'); });
  }

  // ------------------------------------------------------------------ config persistence
  async function persistConfig(patch, okMessage) {
    try {
      const res = await rawApi('save_config', patch);
      if (res && res.ok === false) throw new Error(res.error || 'Не удалось сохранить настройки.');
      if (res && res.config) state.config = res.config;
      if (okMessage) showToast(okMessage, 'success');
      return true;
    } catch (err) {
      showToast(err.message, 'error');
      return false;
    }
  }

  // ------------------------------------------------------------------ builds state
  function activeBuild() {
    const found = state.builds.find(function (b) { return b.id === state.activeId; });
    return found || state.builds[0] || null;
  }

  function loaderCover(loader) {
    return bgUrl(LOADER_COVERS[loader] || 'bg_forest.jpg');
  }

  function buildCover(build) {
    return build && build.cover ? bgUrl(build.cover) : loaderCover(build ? build.loader : 'Vanilla');
  }

  function refreshHeroText() {
    const b = activeBuild() || {};
    const cfg = state.config || {};
    $('heroTitle').textContent = b.name || ('Minecraft ' + (b.version || cfg.version || ''));
    $('heroDesc').textContent = b.description ? b.description : 'Активная сборка готова к запуску.';
    $('heroLoader').textContent = b.loader || 'Vanilla';
    $('heroVersion').textContent = b.version || '—';
    $('heroRam').textContent = (b.ram_gb || cfg.ram_gb || 4) + ' ГБ';
    const optPill = $('optVersionPill');
    if (optPill) optPill.textContent = 'Minecraft ' + (b.version || '—') + ' · ' + (b.loader || 'Vanilla');
    const javaInfo = state.javaInfo;
    $('heroJava').textContent = cfg.java_path ? 'Своя' : 'Авто';
    if (javaInfo && javaInfo.ok && javaInfo.major) $('heroJava').textContent = 'Java ' + javaInfo.major;
    if (javaInfo && !javaInfo.ok) $('heroJava').textContent = 'Не найдена';
  }

  function renderQuickBuilds() {
    const wrap = $('quickBuilds');
    if (!wrap) return;
    wrap.innerHTML = '';
    if (!state.builds.length) {
      wrap.innerHTML = '<div class="empty-note">Сборок пока нет. Создай первую.</div>';
      return;
    }
    state.builds.forEach(function (b) {
      const active = b.id === state.activeId;
      const item = document.createElement('div');
      item.className = 'qbuild' + (active ? ' active' : '');
      item.dataset.id = b.id;
      item.title = active ? b.name : 'Сделать активной';
      item.innerHTML =
        '<div class="qbuild-cover" style="background-image:url(\'' + buildCover(b) + '\')"></div>' +
        '<div class="qbuild-info"><div class="qbuild-name">' + esc(b.name) + '</div>' +
        '<div class="qbuild-meta">Minecraft ' + esc(b.version) + ' · ' + esc(b.loader) + ' · ' + Number(b.ram_gb) + ' ГБ</div></div>' +
        '<span class="qbuild-tag">' + (active ? 'Активна' : 'Выбрать') + '</span>';
      item.addEventListener('click', function () { onQuickBuildClick(b); });
      wrap.appendChild(item);
    });
  }

  async function onQuickBuildClick(build) {
    if (build.id === state.activeId) return;
    if (state.busy) { showToast('Дождись завершения текущей операции.', 'warn'); return; }
    await selectBuild(build.id);
  }

  function renderBuilds() {
    const wrap = $('buildsGrid');
    if (!wrap) return;
    $('buildsCount').textContent = plural(state.builds.length, ['сборка', 'сборки', 'сборок']);
    wrap.innerHTML = '';
    if (!state.builds.length) {
      wrap.innerHTML = '<div class="empty-note">Сборок пока нет — нажми «Новая сборка».</div>';
      return;
    }
    state.builds.forEach(function (b) {
      const active = b.id === state.activeId;
      const card = document.createElement('div');
      card.className = 'build-card' + (active ? ' active' : '');
      card.dataset.id = b.id;
      card.innerHTML =
        '<div class="build-cover" style="background-image:url(\'' + buildCover(b) + '\')">' +
        '<span class="build-badge">' + esc(b.loader) + '</span><span class="build-active-tag">Активна</span></div>' +
        '<div class="build-body"><div class="build-name">' + esc(b.name) + '</div>' +
        '<div class="build-meta">Minecraft ' + esc(b.version) + ' · ' + Number(b.ram_gb) + ' ГБ RAM</div>' +
        '<div class="build-desc">' + esc(b.description || 'Без описания') + '</div>' +
        '<div class="build-actions">' +
        '<button class="btn btn-primary btn-sm" data-action="select" type="button">' + (active ? 'Играть' : 'Выбрать') + '</button>' +
        '<button class="btn btn-ghost btn-sm" data-action="edit" type="button">Изменить</button>' +
        '<button class="btn btn-ghost btn-sm btn-danger-ghost" data-action="remove" type="button">Удалить</button>' +
        '</div></div>';
      wrap.appendChild(card);
    });
  }

  async function selectBuild(id) {
    if (state.busy) { showToast('Дождись завершения текущей операции.', 'warn'); return; }
    try {
      const res = await api('set_active_build', id);
      const list = await api('get_builds');
      state.builds = list.items || state.builds;
      state.activeId = list.activeId || res.activeId || id;
      if (res.config) state.config = res.config;
      renderAll();
      detectJava();
      const b = activeBuild();
      showToast('Активная сборка: ' + (b ? b.name : ''), 'success');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function removeBuild(build) {
    if (state.builds.length <= 1) {
      showToast('Нельзя удалить единственную сборку.', 'warn');
      return;
    }
    const ok = await openModal({
      title: 'Удалить сборку?',
      text: 'Сборка «' + build.name + '» (Minecraft ' + build.version + ', ' + build.loader + ') будет удалена из списка. Файлы игры останутся на месте.',
      okText: 'Удалить',
      danger: true,
    });
    if (!ok) return;
    try {
      const res = await api('remove_build', build.id);
      state.builds = res.items || [];
      state.activeId = res.activeId || null;
      if (res.config) state.config = res.config;
      if (state.editingId === build.id) closeEditor();
      renderAll();
      detectJava();
      showToast('Сборка удалена.', 'success');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  // ------------------------------------------------------------------ editor
  function fillLoaderSelect() {
    const sel = $('buildLoader');
    if (!sel) return;
    sel.innerHTML = '';
    const list = state.loaders.length ? state.loaders : [
      { value: 'Vanilla', label: 'Vanilla', supported: true },
      { value: 'Fabric', label: 'Fabric', supported: true },
    ];
    list.forEach(function (item) {
      const opt = document.createElement('option');
      opt.value = item.value;
      opt.textContent = item.label;
      opt.disabled = item.supported === false;
      sel.appendChild(opt);
    });
  }

  function updateBuildRamLabel() {
    const slider = $('buildRam');
    if (slider) $('buildRamValue').textContent = slider.value;
  }

  function renderPopularVersions() {
    const wrap = $('popularVersions');
    const sel = $('buildVersion');
    if (!wrap || !sel) return;
    const available = Array.prototype.slice.call(sel.options).map(function (o) { return o.value; }).filter(Boolean);
    const list = POPULAR_VERSIONS.filter(function (v) { return available.indexOf(v) !== -1; }).slice(0, 8);
    wrap.innerHTML = '';
    if (!list.length) {
      wrap.innerHTML = '<span class="field-hint">Нет популярных версий в списке.</span>';
      return;
    }
    const current = sel.value;
    list.forEach(function (v) {
      const chip = document.createElement('button');
      chip.type = 'button';
      chip.className = 'chip' + (v === current ? ' active' : '');
      chip.textContent = v;
      chip.addEventListener('click', function () {
        sel.value = v;
        renderPopularVersions();
      });
      wrap.appendChild(chip);
    });
  }

  async function loadVersions(loader, snapshots, keepValue) {
    const key = (snapshots ? '1' : '0') + ':' + loader;
    const sel = $('buildVersion');
    const hint = $('buildVersionHint');
    const req = ++state.versionReq;
    let data = state.versionsCache[key];
    if (!data) {
      hint.textContent = 'загрузка...';
      hint.className = 'hint-pill';
      sel.innerHTML = '<option value="">Загрузка списка версий...</option>';
      sel.disabled = true;
      try {
        const res = await rawApi('get_versions', !!snapshots, loader);
        if (req !== state.versionReq) return [];
        if (!res.ok) throw new Error(res.error || 'Не удалось получить список версий.');
        data = { versions: res.versions || [], latest: res.latest || '' };
        state.versionsCache[key] = data;
      } catch (err) {
        if (req !== state.versionReq) return [];
        hint.textContent = 'ошибка сети';
        hint.className = 'hint-pill bad';
        sel.innerHTML = '<option value="">Не удалось загрузить список</option>';
        sel.disabled = false;
        showToast('Не удалось получить список версий: ' + err.message, 'error');
        return [];
      }
    }
    if (req !== state.versionReq) return data.versions;
    sel.innerHTML = '';
    if (!data.versions.length) {
      sel.innerHTML = '<option value="">Нет версий для ' + esc(loader) + '</option>';
    }
    data.versions.forEach(function (v) {
      const opt = document.createElement('option');
      opt.value = v;
      opt.textContent = v;
      sel.appendChild(opt);
    });
    sel.disabled = false;
    hint.textContent = data.versions.length + ' ' + plural(data.versions.length, ['версия', 'версии', 'версий']);
    hint.className = 'hint-pill ok';
    let target = '';
    if (keepValue && data.versions.indexOf(keepValue) !== -1) target = keepValue;
    else if (data.latest && data.versions.indexOf(data.latest) !== -1) target = data.latest;
    else target = data.versions[0] || '';
    sel.value = target;
    renderPopularVersions();
    return data.versions;
  }

  function openEditor(build, isNew) {
    const b = build || {};
    state.editingId = isNew ? null : b.id;
    $('buildFormTitle').textContent = isNew ? 'Новая сборка' : 'Редактирование сборки';
    $('buildFormSub').textContent = isNew ? 'Выбери название, версию и загрузчик' : 'Изменения применятся сразу после сохранения';
    $('buildFormBadge').textContent = isNew ? 'Новая' : 'Редактирование';
    const loader = b.loader || state.config.loader || 'Vanilla';
    $('buildName').value = b.name || ('Minecraft ' + (b.version || state.config.version || '1.21.4'));
    $('buildLoader').value = loader;
    $('buildRam').value = b.ram_gb || state.config.ram_gb || 4;
    $('buildDesc').value = b.description || '';
    $('showSnapshots').checked = !!state.config.show_snapshots;
    updateBuildRamLabel();
    $('buildFormError').textContent = '';
    $('buildEditor').hidden = false;
    loadVersions(loader, $('showSnapshots').checked, b.version || state.config.version || '');
    $('buildEditor').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function closeEditor() {
    state.editingId = null;
    state.versionReq++;
    const editor = $('buildEditor');
    if (editor) editor.hidden = true;
    $('buildFormError').textContent = '';
  }

  function startCreateBuild() {
    switchTab('builds');
    openEditor(null, true);
  }

  function startEditBuild(id) {
    const build = state.builds.find(function (b) { return b.id === id; });
    if (build) openEditor(build, false);
  }

  async function saveBuild() {
    const name = $('buildName').value.trim();
    const version = $('buildVersion').value;
    const loader = $('buildLoader').value;
    const ram = parseInt($('buildRam').value, 10) || 4;
    const description = $('buildDesc').value.trim();
    const errBox = $('buildFormError');
    errBox.textContent = '';
    if (!name) { errBox.textContent = 'Введи название сборки.'; $('buildName').focus(); return; }
    if (!version) { errBox.textContent = 'Выбери версию Minecraft. Если список пуст — проверь интернет.'; return; }
    const editing = state.editingId ? state.builds.find(function (b) { return b.id === state.editingId; }) : null;
    const id = editing ? editing.id : ('b' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6));
    const payload = {
      id: id, name: name, version: version, loader: loader, ram_gb: ram,
      description: description, cover: editing ? (editing.cover || '') : '',
    };
    const btn = $('saveBuildBtn');
    btn.disabled = true;
    try {
      let res = await rawApi('save_build', payload);
      if (res.ok === false) throw new Error(res.error || 'Не удалось сохранить сборку.');
      state.builds = res.items || state.builds;
      state.activeId = res.activeId || state.activeId;
      if (res.config) state.config = res.config;
      if (!editing) {
        // A newly created build immediately becomes the active one.
        await api('set_active_build', id);
        const list = await api('get_builds');
        const cfg = await rawApi('save_config', {});
        state.builds = list.items || state.builds;
        state.activeId = list.activeId || id;
        if (cfg.ok && cfg.config) state.config = cfg.config;
      }
      closeEditor();
      renderAll();
      detectJava();
      showToast(editing ? 'Сборка сохранена.' : 'Сборка создана и выбрана активной.', 'success');
    } catch (err) {
      errBox.textContent = err.message;
      showToast(err.message, 'error');
    } finally {
      btn.disabled = false;
    }
  }

  // ------------------------------------------------------------------ nick
  function currentNickValue() {
    const input = $('nickInput');
    return input ? input.value.trim() : '';
  }

  function updateNickState() {
    const val = currentNickValue();
    const saved = state.config.username || '';
    const box = $('nickBox');
    const stateEl = $('nickState');
    const hint = $('nickHint');
    if (!box || !stateEl || !hint) return;
    const ok = NICK_RE.test(val);
    box.classList.toggle('invalid', val.length > 0 && !ok);
    box.classList.toggle('valid', ok && !!saved && val === saved);
    if (!val) {
      stateEl.textContent = saved ? 'сохранён: ' + saved : '';
      hint.textContent = '1–16 символов: латиница, цифры и «_». Этот ник попадёт в игру.';
    } else if (!ok) {
      stateEl.textContent = 'неверный ник';
      hint.textContent = '1–16 символов: латиница, цифры и «_».';
    } else if (val === saved) {
      stateEl.textContent = 'сохранён';
      hint.textContent = 'Этот ник будет использоваться при запуске игры.';
    } else {
      stateEl.textContent = 'не сохранён';
      hint.textContent = 'Нажми «Сохранить» или Enter, чтобы запомнить ник.';
    }
    $('nickSaveBtn').disabled = !ok || val === saved;
    document.querySelectorAll('.nick-chip').forEach(function (chip) {
      chip.classList.toggle('active', ok && chip.textContent.toLowerCase() === val.toLowerCase());
    });
  }

  function renderNick() {
    const cfg = state.config || {};
    const nick = cfg.username || '';
    const input = $('nickInput');
    if (input && document.activeElement !== input) input.value = nick;
    const chips = $('nickChips');
    if (chips) {
      chips.innerHTML = '';
      (cfg.nicks || []).forEach(function (n) {
        const chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'nick-chip';
        chip.textContent = n;
        chip.title = 'Подставить ник ' + n;
        chip.addEventListener('click', function () {
          input.value = n;
          updateNickState();
          saveNick();
        });
        chips.appendChild(chip);
      });
    }
    const top = $('topNick');
    if (top) {
      $('topNickText').textContent = nick || 'Ник не выбран';
      top.classList.toggle('has-nick', !!nick);
    }
    updateNickState();
  }

  async function saveNick() {
    const val = currentNickValue();
    if (!NICK_RE.test(val)) {
      $('nickBox').classList.add('invalid');
      updateNickState();
      showToast('Ник: 1–16 символов, только латиница, цифры и «_».', 'error');
      $('nickInput').focus();
      return false;
    }
    try {
      const res = await api('save_config', { username: val });
      if (res.config) state.config = res.config;
      $('nickInput').value = state.config.username || val;
      renderNick();
      showToast('Ник сохранён: ' + state.config.username, 'success');
      return true;
    } catch (err) {
      showToast(err.message, 'error');
      return false;
    }
  }

  async function ensureNickOrWarn() {
    const saved = state.config.username || '';
    const typed = currentNickValue();
    if (NICK_RE.test(saved) && (!typed || typed === saved)) return true;
    if (NICK_RE.test(typed)) return saveNick();
    switchTab('play');
    const box = $('nickBox');
    box.classList.add('invalid');
    $('nickState').textContent = typed ? 'неверный ник' : 'укажи ник';
    showToast('Сначала укажи ник в игре: 1–16 символов, латиница, цифры и «_».', 'warn');
    setTimeout(function () {
      $('nickInput').focus();
      box.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }, 60);
    return false;
  }

  function randomNick() {
    const a = NICK_A[Math.floor(Math.random() * NICK_A.length)];
    const b = NICK_B[Math.floor(Math.random() * NICK_B.length)];
    const n = Math.floor(Math.random() * 90 + 10);
    return (a + b + n).slice(0, 16);
  }

  // ------------------------------------------------------------------ render
  function renderAll() {
    refreshHeroText();
    renderQuickBuilds();
    renderBuilds();
    renderNick();
    renderSettingsFields();
  }

  function renderSettingsFields() {
    const cfg = state.config || {};
    if (document.activeElement !== $('gameDir')) $('gameDir').value = cfg.minecraft_directory || '';
    if (document.activeElement !== $('javaPath')) $('javaPath').value = cfg.java_path || '';
    $('closeOnLaunch').checked = !!cfg.close_on_launch;
    const version = 'v' + (state.appVersion || '1.0.0');
    $('settingsVersion').textContent = version;
    $('appVersion').textContent = version;
    document.querySelectorAll('.accent-option').forEach(function (btn) {
      btn.classList.toggle('active', btn.dataset.accent === (cfg.accent || 'green'));
    });
    if ($('tunnelPort') && document.activeElement !== $('tunnelPort') && !$('tunnelPort').value && cfg.tunnel_port) {
      $('tunnelPort').value = cfg.tunnel_port;
    }
    if (cfg.tunnel_mode === 'join' && !tunnelActive()) {
      state.tunnelRole = 'join';
    }
    updateTunnelUi();
  }

  // ------------------------------------------------------------------ status / busy
  function setStatus(text, percent, kind) {
    const label = text || 'Готов к запуску.';
    $('statusText').textContent = label;
    $('statusText').title = label;
    $('sideStatus').textContent = label;
    if (typeof percent === 'number' && isFinite(percent)) {
      const pct = Math.max(0, Math.min(100, Math.round(percent)));
      $('statusPercent').textContent = pct + '%';
      $('progressBar').style.width = pct + '%';
    }
    const cls = 'status-dot' + (kind ? ' ' + kind : '');
    $('statusDot').className = cls;
    $('sideDot').className = cls.replace('status-dot', 'side-dot');
  }

  function setBusy(busy, message) {
    state.busy = !!busy;
    $('playBtn').disabled = state.busy;
    $('installBtn').disabled = state.busy;
    $('optInstallBtn').disabled = state.busy;
    $('playBtnLabel').textContent = state.busy ? 'Выполняется...' : 'Играть';
    const tunnelStart = $('tunnelStartBtn');
    if (tunnelStart) tunnelStart.disabled = state.busy || !!(state.tunnel && state.tunnel.running);
    if (state.busy) setStatus(message || 'Выполняется...', 1, 'busy');
  }

  // ------------------------------------------------------------------ launch
  function launchPayload(extra) {
    const b = activeBuild() || {};
    const cfg = state.config || {};
    const base = {
      username: cfg.username || '',
      version: b.version || cfg.version || '',
      loader: b.loader || cfg.loader || 'Vanilla',
      ram_gb: b.ram_gb || cfg.ram_gb || 4,
      minecraft_directory: cfg.minecraft_directory || '',
      java_path: cfg.java_path || '',
      jvm_args: cfg.jvm_args || '',
      close_on_launch: !!cfg.close_on_launch,
      show_snapshots: !!cfg.show_snapshots,
      build_id: b.id || '',
    };
    return Object.assign(base, extra || {});
  }

  async function startLaunch(extra) {
    if (state.busy) { showToast('Дождись завершения текущей операции.', 'warn'); return; }
    if (!(await ensureNickOrWarn())) return;
    try {
      const res = await rawApi('launch', launchPayload(extra));
      if (!res.ok) {
        setStatus('Ошибка: ' + (res.error || 'не удалось запустить игру'), 0, 'err');
        showToast(res.error || 'Не удалось запустить игру.', 'error');
        return;
      }
      $('fixJavaBtn').hidden = true;
      setStatus('Подготовка к запуску...', 1, 'busy');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function installOnly() {
    if (state.busy) { showToast('Дождись завершения текущей операции.', 'warn'); return; }
    if (!(await ensureNickOrWarn())) return;
    try {
      const res = await rawApi('install_only', launchPayload());
      if (!res.ok) {
        setStatus('Ошибка: ' + (res.error || 'не удалось установить игру'), 0, 'err');
        showToast(res.error || 'Не удалось установить игру.', 'error');
        return;
      }
      $('fixJavaBtn').hidden = true;
      setStatus('Подготовка к установке...', 1, 'busy');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  // ------------------------------------------------------------------ java / settings
  async function detectJava() {
    const b = activeBuild() || {};
    const pill = $('javaDetect');
    try {
      const res = await rawApi('detect_java', state.config.java_path || '', state.config.minecraft_directory || '', b.version || state.config.version || '');
      state.javaInfo = res;
      if (res.ok) {
        const src = { custom: 'своя', runtime: 'runtime Minecraft', system: 'системная' }[res.source] || res.source;
        if (res.suitable) {
          pill.textContent = 'Java ' + (res.major || '?') + ' · ' + src;
          pill.className = 'hint-pill ok';
          pill.title = res.path || '';
        } else {
          pill.textContent = 'Java ' + (res.major || '?') + ' не подходит, нужна ' + res.required + '+';
          pill.className = 'hint-pill bad';
          pill.title = res.path || '';
        }
      } else {
        pill.textContent = 'Java не найдена — выбери вручную';
        pill.className = 'hint-pill bad';
        pill.title = '';
      }
    } catch (err) {
      pill.textContent = 'Проверка Java не удалась';
      pill.className = 'hint-pill bad';
    }
    refreshHeroText();
  }

  async function browseJava() {
    try {
      const res = await rawApi('pick_java_file');
      if (res.cancelled) return;
      if (!res.ok || !res.path) throw new Error(res.error || 'Не удалось выбрать файл.');
      if (!(await persistConfig({ java_path: res.path }, 'Java сохранена.'))) return;
      $('javaPath').value = state.config.java_path || res.path;
      detectJava();
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function browseDir() {
    try {
      const res = await rawApi('pick_mc_folder');
      if (res.cancelled) return;
      if (!res.ok || !res.path) throw new Error(res.error || 'Не удалось выбрать папку.');
      if (!(await persistConfig({ minecraft_directory: res.path }, 'Папка игры сохранена.'))) return;
      $('gameDir').value = state.config.minecraft_directory || res.path;
      detectJava();
      refreshMods(true);
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function openFolder(kind) {
    const method = kind === 'mods' ? 'open_mods_folder' : kind === 'packs' ? 'open_resourcepacks_folder' : 'open_game_folder';
    try {
      const res = await rawApi(method, state.config.minecraft_directory || '');
      if (res.ok === false) throw new Error(res.error || 'Не удалось открыть папку.');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  // ------------------------------------------------------------------ content
  async function loadSpecs() { /* mods/optimization removed */ }
  async function installOptimization() { /* mods/optimization removed */ }
  async function refreshMods() { /* mods removed */ }

  async function createPack() { /* removed */ }

  // ------------------------------------------------------------------ servers
  async function loadServers() {
    try {
      const res = await rawApi('get_servers');
      if (res.ok === false) return;
      state.servers = res.items || [];
      renderServers();
    } catch (err) { /* keep previous list */ }
  }

  function renderServers() {
    const wrap = $('serversList');
    if (!wrap) return;
    wrap.innerHTML = '';
    if (!state.servers.length) {
      wrap.innerHTML = '<div class="empty-note">Серверов пока нет. Добавь первый через форму выше.</div>';
      return;
    }
    state.servers.forEach(function (s) {
      const card = document.createElement('div');
      card.className = 'server-card';
      card.dataset.id = s.id;
      card.innerHTML =
        '<div class="server-top"><span class="server-name">' + esc(s.name) + '</span>' +
        (s.tag ? '<span class="server-tag">' + esc(s.tag) + '</span>' : '') +
        (s.version ? '<span class="server-ver">' + esc(s.version) + '</span>' : '') + '</div>' +
        '<div class="server-ip">' + esc(s.ip) + '</div>' +
        (s.description ? '<div class="server-desc">' + esc(s.description) + '</div>' : '') +
        '<div class="server-actions">' +
        '<button class="btn btn-primary btn-sm" data-action="play" type="button">Играть</button>' +
        '<button class="btn btn-ghost btn-sm" data-action="copy" type="button">Копировать IP</button>' +
        '<button class="btn btn-ghost btn-sm btn-danger-ghost" data-action="remove" type="button">Удалить</button>' +
        '</div>';
      wrap.appendChild(card);
    });
  }

  async function addServer() {
    const name = $('serverName').value.trim();
    const ip = $('serverIp').value.trim();
    const version = $('serverVer').value.trim();
    const tag = $('serverTag').value.trim();
    const description = $('serverDesc').value.trim();
    if (!ip) {
      showToast('Введи IP-адрес сервера.', 'warn');
      $('serverIp').focus();
      return;
    }
    try {
      const res = await api('add_server', { name: name || ip, ip: ip, version: version, tag: tag, description: description });
      state.servers = res.items || [];
      renderServers();
      ['serverName', 'serverIp', 'serverVer', 'serverTag', 'serverDesc'].forEach(function (id) { $(id).value = ''; });
      showToast('Сервер добавлен.', 'success');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function onServersClick(event) {
    const card = event.target.closest('.server-card');
    if (!card) return;
    const btn = event.target.closest('button[data-action]');
    if (!btn) return;
    const id = Number(card.dataset.id);
    const server = state.servers.find(function (s) { return Number(s.id) === id; });
    if (!server) return;
    const action = btn.dataset.action;
    if (action === 'copy') {
      copyText(server.ip, 'IP скопирован: ' + server.ip);
    } else if (action === 'play') {
      switchTab('play');
      await startLaunch({ server: server.ip });
    } else if (action === 'remove') {
      const ok = await openModal({
        title: 'Удалить сервер?',
        text: 'Сервер «' + server.name + '» (' + server.ip + ') будет удалён из списка.',
        okText: 'Удалить',
        danger: true,
      });
      if (!ok) return;
      try {
        const res = await api('remove_server', id);
        state.servers = res.items || [];
        renderServers();
        showToast('Сервер удалён.', 'success');
      } catch (err) {
        showToast(err.message, 'error');
      }
    }
  }

  // ------------------------------------------------------------------ friends
  async function loadFriends() {
    try {
      const res = await rawApi('get_friends');
      if (res.ok === false) return;
      state.friends = res.items || [];
      renderFriends();
    } catch (err) { /* keep previous list */ }
  }

  function renderFriends() {
    const wrap = $('friendsList');
    if (!wrap) return;
    $('friendsCount').textContent = plural(state.friends.length, ['друг', 'друга', 'друзей']);
    wrap.innerHTML = '';
    if (!state.friends.length) {
      wrap.innerHTML = '<div class="empty-note">Друзей пока нет. Добавь друга по нику выше.</div>';
      return;
    }
    state.friends.forEach(function (f) {
      const card = document.createElement('div');
      card.className = 'friend-card';
      card.dataset.id = f.id;
      const letter = String(f.name || '?').slice(0, 1).toUpperCase();
      card.innerHTML =
        '<div class="friend-avatar">' + esc(letter) +
        '<img src="https://minotar.net/helm/' + encodeURIComponent(f.name) + '/64.png" alt="" onerror="this.remove()" /></div>' +
        '<div><div class="friend-name">' + esc(f.name) + '</div><div class="friend-sub">Игрок Minecraft</div></div>' +
        '<div class="friend-actions">' +
        '<button class="btn btn-ghost btn-sm" data-action="copy" type="button">Копировать ник</button>' +
        '<button class="btn btn-ghost btn-sm btn-danger-ghost" data-action="remove" type="button">Удалить</button>' +
        '</div>';
      wrap.appendChild(card);
    });
  }

  async function addFriend() {
    const name = $('friendName').value.trim();
    if (!NICK_RE.test(name)) {
      showToast('Ник друга: 1–16 символов, только латиница, цифры и «_».', 'warn');
      $('friendName').focus();
      return;
    }
    try {
      const res = await api('add_friend', name);
      state.friends = res.items || [];
      renderFriends();
      $('friendName').value = '';
      showToast('Друг добавлен: ' + name, 'success');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function onFriendsClick(event) {
    const card = event.target.closest('.friend-card');
    if (!card) return;
    const btn = event.target.closest('button[data-action]');
    if (!btn) return;
    const id = Number(card.dataset.id);
    const friend = state.friends.find(function (f) { return Number(f.id) === id; });
    if (!friend) return;
    const action = btn.dataset.action;
    if (action === 'copy') {
      copyText(friend.name, 'Ник скопирован: ' + friend.name);
    } else if (action === 'remove') {
      const ok = await openModal({
        title: 'Удалить друга?',
        text: 'Игрок ' + friend.name + ' будет удалён из списка друзей.',
        okText: 'Удалить',
        danger: true,
      });
      if (!ok) return;
      try {
        const res = await api('remove_friend', id);
        state.friends = res.items || [];
        renderFriends();
        showToast('Игрок удалён из друзей.', 'success');
      } catch (err) {
        showToast(err.message, 'error');
      }
    }
  }

  // ------------------------------------------------------------------ mods catalog
  function modVersionValue() {
    const sel = modVersionSelect;
    const v = sel ? String(sel.value || '').trim() : '';
    return v || (activeBuild().version || state.config.version || '1.21.4');
  }

  function modLoaderValue() {
    const sel = modLoaderSelect;
    const v = sel ? String(sel.value || '').trim().toLowerCase() : '';
    return v || 'fabric';
  }

  function syncModFiltersFromBuild() {
    const b = activeBuild() || {};
    const version = b.version || state.config.version || '';
    const loader = String(b.loader || state.config.loader || 'fabric').toLowerCase();
    const verSel = modVersionSelect;
    if (verSel && version) {
      const has = Array.from(verSel.options).some(function (o) { return o.value === version; });
      if (!has) {
        const opt = document.createElement('option');
        opt.value = version; opt.textContent = version;
        verSel.insertBefore(opt, verSel.firstChild);
      }
      if (!verSel.dataset.userSet) verSel.value = version;
    }
    const loaderSel = modLoaderSelect;
    if (loaderSel && loader && !loaderSel.dataset.userSet) {
      const map = { fabric: 'fabric', forge: 'forge', quilt: 'quilt', neoforge: 'neoforge', vanilla: 'fabric' };
      loaderSel.value = map[loader] || 'fabric';
    }
  }

  function fillModVersionSelect() {
    const sel = modVersionSelect;
    if (!sel) return;
    const current = sel.value || (activeBuild().version || state.config.version || '1.21.4');
    const versions = [];
    const seen = new Set();
    function add(v) {
      v = String(v || '').trim();
      if (!v || seen.has(v)) return;
      seen.add(v); versions.push(v);
    }
    add(current);
    POPULAR_VERSIONS.forEach(add);
    (state.mcVersions || []).forEach(add);
    sel.innerHTML = versions.map(function (v) {
      return '<option value="' + esc(v) + '">' + esc(v) + '</option>';
    }).join('');
    sel.value = current;
  }

  function renderModsCatalog() {
    const wrap = $('modsCatalog');
    const sub = $('modsResultsSub');
    const title = $('modsResultsTitle');
    const pill = $('modsCountPill');
    const m = state.modsCatalog;
    if (!wrap) return;
    if (pill) pill.textContent = 'Modrinth';
    if (title) title.textContent = m.query ? ('Результаты: ' + m.query) : 'Популярные моды';
    if (sub) {
      if (m.loading) sub.textContent = 'Загрузка...';
      else sub.textContent = 'Показано ' + m.items.length + ' из ' + (m.total || 0) + ' · ' + (m.version || 'любая версия') + ' · ' + modLoaderValue();
    }
    if (m.loading) {
      wrap.innerHTML = '<div class="empty-note">Загружаю моды...</div>';
      return;
    }
    if (!m.items.length) {
      wrap.innerHTML = '<div class="mods-empty">Ничего не найдено. Попробуй другой запрос, версию или загрузчик.</div>';
      return;
    }
    wrap.innerHTML = m.items.map(function (item) {
      const icon = item.icon_url
        ? '<span class="mod-icon"><img src="' + esc(item.icon_url) + '" alt="" loading="lazy" /></span>'
        : '<span class="mod-icon">🧩</span>';
      const author = item.author ? ('от ' + esc(item.author)) : '';
      const downloads = fmtNum(item.downloads || 0);
      const desc = esc(item.description || 'Без описания');
      const slug = esc(item.slug || '');
      const titleText = esc(item.title || item.slug || 'Мод');
      const page = esc(item.page_url || ('https://modrinth.com/mod/' + (item.slug || '')));
      const installed = !!item.installed;
      const badge = installed ? '<span class="mod-badge installed">Установлен</span>' : '';
      const installBtn = installed
        ? '<button class="btn btn-ghost btn-sm mod-installed-btn" type="button" disabled>Установлен</button>'
        : '<button class="btn btn-primary btn-sm" data-mod-action="install" data-slug="' + slug + '" data-title="' + titleText + '">Скачать</button>';
      return '' +
        '<div class="mod-card' + (installed ? ' is-installed' : '') + '" data-slug="' + slug + '" data-title="' + titleText + '">' +
          icon +
          '<div class="mod-body">' +
            '<div class="mod-title-row"><div class="mod-title" title="' + titleText + '">' + titleText + '</div>' + badge +
            '<div class="mod-author" title="' + author + '">' + author + '</div></div>' +
            '<div class="mod-desc" title="' + desc + '">' + desc + '</div>' +
            '<div class="mod-meta"><span>⬇ ' + downloads + '</span><span>' + esc(m.version || '') + '</span><span>' + esc(modLoaderValue()) + '</span></div>' +
          '</div>' +
          '<div class="mod-actions">' +
            installBtn +
            '<button class="btn btn-ghost btn-sm" data-mod-action="open" data-url="' + page + '">Страница</button>' +
          '</div>' +
        '</div>';
    }).join('');
  }

  function renderInstalledMods() {
    const wrap = $('installedModsList');
    const sub = $('installedModsSub');
    if (!wrap) return;
    const items = Array.isArray(state.installedMods) ? state.installedMods : [];
    if (sub) sub.textContent = items.length ? ('Установлено модов: ' + items.length) : 'В папке mods пока пусто';
    if (!items.length) {
      wrap.innerHTML = '<div class="empty-note">Установленных модов нет.</div>';
      return;
    }
    wrap.innerHTML = items.map(function (m) {
      const name = m.filename || m.name || 'mod.jar';
      const title = m.title || name;
      const metaParts = [];
      if (m.title && m.title !== name) metaParts.push(name);
      if (m.version) metaParts.push('v' + m.version);
      const meta = metaParts.join(' · ');
      return '' +
        '<div class="installed-mod-row">' +
          '<div style="min-width:0">' +
            '<div class="installed-mod-name" title="' + esc(title) + '">' + esc(title) + '</div>' +
            '<div class="installed-mod-meta" title="' + esc(meta) + '">' + esc(meta || 'Локальный файл') + '</div>' +
          '</div>' +
          '<div class="installed-mod-size">' + fmtBytes(m.size || 0) + '</div>' +
          '<button class="btn btn-danger btn-sm" data-del-mod="' + esc(name) + '">Удалить</button>' +
        '</div>';
    }).join('');
  }

  async function loadInstalledMods(silent) {
    try {
      const res = await rawApi('list_mods', state.config.minecraft_directory || '');
      if (res && res.ok === false) throw new Error(res.error || 'Не удалось получить список модов.');
      state.installedMods = Array.isArray(res.items) ? res.items : [];
      renderInstalledMods();
    } catch (err) {
      state.installedMods = [];
      renderInstalledMods();
      if (!silent) showToast(err.message || 'Не удалось загрузить установленные моды.', 'error');
    }
  }

  async function deleteInstalledMod(filename) {
    const name = String(filename || '');
    if (!name) return;
    const ok = await openModal({
      title: 'Удалить мод?',
      text: 'Удалить файл "' + name + '" из папки mods?',
      okText: 'Удалить',
      danger: true,
    });
    if (!ok) return;
    try {
      const res = await rawApi('delete_mod', { filename: name, mc_dir: state.config.minecraft_directory || '' });
      if (res && res.ok === false) throw new Error(res.error || 'Не удалось удалить мод.');
      showToast(res.message || 'Мод удалён.', 'success');
      // update local catalog installed flags
      const lower = name.toLowerCase();
      if (state.modsCatalog && Array.isArray(state.modsCatalog.items)) {
        state.modsCatalog.items = state.modsCatalog.items.map(function (it) {
          // best effort: if manifest slug matched removed file we'll refresh anyway
          return it;
        });
      }
      await loadInstalledMods(true);
      searchMods(false);
    } catch (err) {
      showToast(err.message || 'Не удалось удалить мод.', 'error');
    }
  }

  async function searchMods(resetOffset) {
    const m = state.modsCatalog;
    if (resetOffset) m.offset = 0;
    m.query = ($('modSearchInput') ? $('modSearchInput').value : '').trim();
    m.version = modVersionValue();
    m.loader = modLoaderValue();
    m.loading = true;
    renderModsCatalog();
    try {
      const res = await rawApi('search_mods', {
        source: 'modrinth',
        query: m.query,
        version: m.version,
        loader: m.loader,
        limit: m.limit,
        offset: m.offset,
        mc_dir: state.config.minecraft_directory || '',
      });
      if (res && res.ok === false) throw new Error(res.error || 'Поиск не удался.');
      m.items = Array.isArray(res.items) ? res.items : [];
      m.total = Number(res.total || 0);
      m.offset = Number(res.offset || 0);
      m.limit = Number(res.limit || m.limit);
      m.loading = false;
      renderModsCatalog();
    } catch (err) {
      m.loading = false;
      m.items = [];
      m.total = 0;
      renderModsCatalog();
      const sub = $('modsResultsSub');
      if (sub) sub.textContent = err.message || 'Ошибка поиска.';
      showToast(err.message || 'Не удалось загрузить моды.', 'error');
    }
  }

  async function installModFromCatalog(slug, title, forceDeps) {
    if (state.busy) { showToast('Дождись завершения текущей операции.', 'warn'); return; }
    const version = modVersionValue();
    const loader = modLoaderValue();
    if (!slug) return;
    if (!version) { showToast('Выбери версию Minecraft.', 'warn'); return; }
    try {
      const res = await rawApi('install_mod', {
        slug: slug,
        title: title || slug,
        version: version,
        loader: loader,
        mc_dir: state.config.minecraft_directory || '',
        install_deps: !!forceDeps,
      });
      if (res && res.needs_deps) {
        const missing = Array.isArray(res.missing) ? res.missing : [];
        const names = missing.map(function (m) { return '• ' + (m.title || m.slug || 'Зависимость'); }).join('\n');
        const ok = await openModal({
          title: 'Нужны зависимости',
          text: 'Для «' + (title || slug) + '» нужны дополнительные моды:\n\n' + (names || '• зависимости') + '\n\nСкачать их автоматически вместе с модом?',
          okText: 'Скачать всё',
        });
        if (ok) await installModFromCatalog(slug, title, true);
        return;
      }
      if (res && res.ok === false) {
        showToast(res.error || 'Не удалось установить мод.', 'error');
        return;
      }
      showToast('Скачиваю мод «' + (title || slug) + '»...', 'info');
    } catch (err) {
      showToast(err.message || 'Не удалось установить мод.', 'error');
    }
  }

  // ------------------------------------------------------------------ tunnel (Veloce LAN)
  function sanitizeRoom(value) {
    return String(value || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 6);
  }

  function tunnelActive() {
    const d = state.tunnel || {};
    if (d.running) return true;
    return ['starting', 'connecting', 'online', 'stopping'].indexOf(String(d.status || '')) !== -1;
  }

  function updateTunnelUi() {
    const d = Object.assign({ running: false, status: 'idle', mode: '', address: '', room: '', error: '', log: [], peers: 0, host_port: 0, local_port: 0 }, state.tunnel || {});
    state.tunnel = d;
    const st = String(d.status || 'idle');
    const running = !!d.running;
    const online = running && st === 'online';
    const active = running || ['starting', 'connecting', 'stopping'].indexOf(st) !== -1;

    if (active && (d.mode === 'host' || d.mode === 'join')) state.tunnelRole = d.mode;
    const role = state.tunnelRole === 'join' ? 'join' : 'host';

    const pill = $('tunnelStatePill');
    if (pill) {
      if (online) { pill.textContent = 'Онлайн'; pill.className = 'pill pill-ok'; }
      else if (active) { pill.textContent = 'Подключение...'; pill.className = 'pill pill-warn'; }
      else if (st === 'error') { pill.textContent = 'Ошибка'; pill.className = 'pill pill-bad'; }
      else { pill.textContent = 'Выключен'; pill.className = 'pill'; }
    }

    const locked = active || !!state.busy;
    [['roleHostBtn', 'host'], ['roleJoinBtn', 'join']].forEach(function (pair) {
      const btn = $(pair[0]);
      if (!btn) return;
      btn.classList.toggle('active', role === pair[1]);
      btn.setAttribute('aria-selected', role === pair[1] ? 'true' : 'false');
      btn.disabled = locked;
    });
    if ($('roleHostPanel')) $('roleHostPanel').hidden = role !== 'host';
    if ($('roleJoinPanel')) $('roleJoinPanel').hidden = role !== 'join';
    if ($('tunnelStepsHost')) $('tunnelStepsHost').hidden = role !== 'host';
    if ($('tunnelStepsJoin')) $('tunnelStepsJoin').hidden = role !== 'join';
    if ($('tunnelHelpTitle')) $('tunnelHelpTitle').textContent = role === 'host' ? 'Как играть вдвоём' : 'Как подключиться к другу';
    if ($('tunnelHelpSub')) $('tunnelHelpSub').textContent = role === 'host' ? 'Хост создаёт комнату — друг подключается по коду' : 'Нужен только код комнаты от хоста';

    const label = $('tunnelAddressLabel');
    if (label) label.textContent = role === 'host' ? 'Код комнаты для друга' : 'Адрес для Minecraft (вставь в игру)';

    const addr = $('tunnelAddress');
    if (addr) addr.value = online ? (role === 'host' ? (d.room || '') : (d.address || '')) : '';

    const hint = $('tunnelHint');
    if (hint) {
      if (d.error) {
        hint.textContent = 'Ошибка: ' + d.error;
        hint.style.color = '#ff9a9a';
      } else if (online && role === 'host') {
        const peers = Number(d.peers) || 0;
        hint.textContent = peers > 0
          ? 'Комната ' + d.room + ' активна · друг в сети: ' + peers + '. Можно подключаться.'
          : 'Комната ' + d.room + ' активна. Передай код другу — как только он подключится, здесь появится «друг в сети».';
        hint.style.color = '#c9f3c7';
      } else if (online) {
        hint.textContent = 'Готово! В Minecraft подключись к ' + d.address + ' (порт мира хоста: ' + (d.host_port || '') + ').';
        hint.style.color = '#c9f3c7';
      } else if (running) {
        hint.textContent = role === 'host'
          ? 'Подключаемся к бесплатному relay... Комната появится через пару секунд.'
          : 'Ищем комнату ' + (d.room || '') + '... Это занимает несколько секунд.';
        hint.style.color = '';
      } else {
        hint.textContent = 'Статус: выключен.';
        hint.style.color = '';
      }
    }

    const log = $('tunnelLog');
    if (log) {
      const lines = Array.isArray(d.log) ? d.log : [];
      log.textContent = lines.length ? lines.join('\n') : 'Сеть не запускалась.';
      log.scrollTop = log.scrollHeight;
    }

    const startBtn = $('tunnelStartBtn');
    const stopBtn = $('tunnelStopBtn');
    if (startBtn) {
      startBtn.disabled = active || !!state.busy;
      startBtn.textContent = active ? (online ? 'Сеть работает' : 'Подключение...') : (role === 'host' ? 'Создать сеть' : 'Подключиться');
    }
    if (stopBtn) stopBtn.disabled = !active;
  }

  function renderTunnel(status) {
    state.tunnel = Object.assign({ running: false, status: 'idle', mode: '', address: '', room: '', error: '', log: [], peers: 0, host_port: 0, local_port: 0 }, status || {});
    updateTunnelUi();
  }

  function scheduleTunnelPoll() {
    if (state.tunnelTimer) { clearTimeout(state.tunnelTimer); state.tunnelTimer = null; }
    if (!tunnelActive()) return;
    state.tunnelTimer = setTimeout(async function () {
      state.tunnelTimer = null;
      try {
        const r = await rawApi('tunnel_status');
        if (r && r.ok !== false) renderTunnel(r);
      } catch (err) { /* ignore polling errors */ }
      scheduleTunnelPoll();
    }, 1000);
  }

  async function refreshTunnel() {
    try {
      const r = await rawApi('tunnel_status');
      if (r && r.ok !== false) { renderTunnel(r); scheduleTunnelPoll(); }
    } catch (err) { /* ignore */ }
  }

  async function startTunnel() {
    if (tunnelActive()) return;
    const role = state.tunnelRole === 'join' ? 'join' : 'host';
    const payload = { mode: role };
    if (role === 'host') {
      const port = parseInt($('tunnelPort').value, 10);
      if (!port || port < 1 || port > 65535) {
        showToast('Укажи порт из Minecraft (1–65535).', 'warn');
        $('tunnelPort').focus();
        return;
      }
      payload.port = port;
    } else {
      const room = sanitizeRoom($('tunnelRoom').value);
      $('tunnelRoom').value = room;
      if (!ROOM_RE.test(room)) {
        showToast('Код комнаты — 6 символов: буквы и цифры.', 'warn');
        $('tunnelRoom').focus();
        return;
      }
      payload.room = room;
    }
    $('tunnelStartBtn').disabled = true;
    try {
      const res = await rawApi('tunnel_start', payload);
      if (!res || res.ok === false) {
        $('tunnelStartBtn').disabled = false;
        showToast((res && (res.error || res.message)) || 'Не удалось запустить сеть.', 'error');
        return;
      }
      if (res.status) renderTunnel(res.status);
      if (res.warning) showToast(res.warning, 'warn');
      else showToast(role === 'host' ? 'Создаю комнату...' : 'Ищу комнату...', 'info');
      scheduleTunnelPoll();
      const savedPort = role === 'host' ? String(payload.port) : ($('tunnelPort').value || '');
      rawApi('save_config', { tunnel_port: savedPort, tunnel_mode: role }).then(function (r) {
        if (r && r.ok && r.config) state.config = r.config;
      }).catch(function () {});
    } catch (err) {
      $('tunnelStartBtn').disabled = false;
      showToast(err.message, 'error');
    }
  }

  async function stopTunnel() {
    try {
      if (state.tunnelTimer) { clearTimeout(state.tunnelTimer); state.tunnelTimer = null; }
      const r = await rawApi('tunnel_stop');
      renderTunnel(r && r.ok !== false ? r : { running: false, status: 'stopped', log: [] });
      showToast('Сеть остановлена.', 'info');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function portFromMinecraft() {
    try {
      const res = await rawApi('detect_lan_port');
      if (res.port) {
        $('tunnelPort').value = String(res.port);
        showToast('Порт из Minecraft: ' + res.port, 'success');
      } else {
        showToast('В свежем логе Minecraft порт не найден. Открой мир для сети и попробуй ещё раз.', 'warn');
      }
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  // ------------------------------------------------------------------ support
  function renderSupport() {
    const grid = $('supportMethods');
    const empty = $('supportEmpty');
    if (!grid) return;
    grid.innerHTML = '';
    const items = (SUPPORT_METHODS || []).filter(function (m) { return m && m.title && m.url; });
    state.supportItems = items;
    if (empty) empty.hidden = items.length > 0;
    grid.hidden = items.length === 0;
    items.forEach(function (m, index) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'support-card';
      btn.dataset.index = String(index);
      const iconKey = SUPPORT_ICONS[m.icon] ? m.icon : 'heart';
      const iconHtml = m.image
        ? '<img class="support-card-img" src="' + esc(m.image) + '" alt="" loading="lazy" />'
        : '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + SUPPORT_ICONS[iconKey] + '</svg>';
      const iconClass = m.image ? 'support-card-icon has-image' : 'support-card-icon';
      const action = m.action ? '<span class="support-card-action">' + esc(m.action) + '</span>' : '';
      btn.innerHTML =
        '<span class="' + iconClass + '">' + iconHtml + '</span>' +
        '<span class="support-card-body"><span class="support-card-title">' + esc(m.title) + '</span>' +
        '<span class="support-card-desc">' + esc(m.desc || '') + '</span>' + action + '</span>' +
        '<span class="support-card-arrow">→</span>';
      grid.appendChild(btn);
    });
  }

  async function onSupportClick(e) {
    const card = e.target.closest('.support-card');
    if (!card) return;
    const item = (state.supportItems || [])[Number(card.dataset.index)];
    const url = String((item && item.url) || '').trim();
    if (!/^https?:\/\//i.test(url)) {
      showToast('Ссылка для поддержки указана неверно.', 'error');
      return;
    }
    try {
      const res = await rawApi('open_url', url);
      if (res && res.ok === false) showToast(res.error || 'Не удалось открыть ссылку.', 'error');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  // ------------------------------------------------------------------ history
  async function loadHistory() {
    try {
      const res = await rawApi('get_history', 10);
      if (res.ok === false) return;
      state.history = res.items || [];
      renderHistory();
    } catch (err) { /* ignore */ }
  }

  function renderHistory() {
    const wrap = $('historyList');
    if (!wrap) return;
    wrap.innerHTML = '';
    if (!state.history.length) {
      wrap.innerHTML = '<div class="empty-note">Запусков ещё не было — нажми «Играть».</div>';
      return;
    }
    state.history.slice(0, 8).forEach(function (h) {
      const item = document.createElement('div');
      item.className = 'history-item';
      item.innerHTML =
        '<span class="history-ic"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M7 4.5l12 7.5-12 7.5V4.5z"/></svg></span>' +
        '<div><div class="history-name">' + esc(h.username || 'Игрок') + ' · Minecraft ' + esc(h.version || '') + '</div>' +
        '<div class="history-sub">' + esc(h.loader || 'Vanilla') + '</div></div>' +
        '<span class="history-time">' + fmtTime(h.ts) + '</span>';
      wrap.appendChild(item);
    });
  }

  // ------------------------------------------------------------------ tabs
  function switchTab(tab) {
    if (!PAGE_TITLES[tab]) tab = 'play';
    state.tab = tab;
    document.querySelectorAll('.nav-item').forEach(function (btn) {
      btn.classList.toggle('active', btn.dataset.tab === tab);
    });
    document.querySelectorAll('.page').forEach(function (page) {
      page.classList.toggle('active', page.id === 'tab-' + tab);
    });
    $('pageTitle').textContent = PAGE_TITLES[tab];
    const content = $('content');
    if (content) content.scrollTop = 0;
    if (tab === 'content') {
      fillModVersionSelect();
      syncModFiltersFromBuild();
      if (!state.modsCatalog.items.length && !state.modsCatalog.loading) searchMods(true);
      else renderModsCatalog();
      loadInstalledMods(true);
    } else if (tab === 'servers') {
      loadServers();
    } else if (tab === 'friends') {
      loadFriends();
    } else if (tab === 'tunnel') {
      refreshTunnel();
    } else if (tab === 'support') {
      renderSupport();
    } else if (tab === 'settings') {
      detectJava();
    }
  }

  // ------------------------------------------------------------------ events from Python
  window.__veloce_emit = function (event, payload) {
    try {
      const data = payload || {};
      if (event === 'status') {
        setStatus(data.text, typeof data.percent === 'number' ? data.percent : undefined, state.busy ? 'busy' : 'ok');
      } else if (event === 'busy') {
        setBusy(!!data.busy, data.message);
      } else if (event === 'error') {
        showToast(data.message || 'Ошибка', 'error');
      } else if (event === 'launched') {
        loadHistory();
      } else if (event === 'install_done') {
        if (data.ok) {
          showToast(data.message || 'Готово.', 'success');
          setStatus(data.message || 'Готово.', 100, 'ok');
        } else {
          showToast(data.error || 'Ошибка установки.', 'error');
          if (data.code === 'java_missing') $('fixJavaBtn').hidden = false;
        }
      } else if (event === 'mod_done') {
        if (data.ok) {
          showToast(data.message || 'Мод установлен.', 'success');
          const slug = String(data.slug || '').toLowerCase();
          if (slug && state.modsCatalog && Array.isArray(state.modsCatalog.items)) {
            state.modsCatalog.items = state.modsCatalog.items.map(function (it) {
              if (String(it.slug || '').toLowerCase() === slug) return Object.assign({}, it, { installed: true });
              return it;
            });
          }
          const deps = Array.isArray(data.installed_deps) ? data.installed_deps : [];
          if (deps.length && state.modsCatalog && Array.isArray(state.modsCatalog.items)) {
            const depSlugs = new Set(deps.map(function (d) { return String(d.slug || '').toLowerCase(); }));
            state.modsCatalog.items = state.modsCatalog.items.map(function (it) {
              if (depSlugs.has(String(it.slug || '').toLowerCase())) return Object.assign({}, it, { installed: true });
              return it;
            });
          }
          renderModsCatalog();
          if (state.tab === 'content') { searchMods(false); loadInstalledMods(true); }
        } else {
          showToast(data.error || 'Не удалось установить мод.', 'error');
        }
      } else if (event === 'tunnel') {
        renderTunnel(data);
        scheduleTunnelPoll();
      }
    } catch (err) {
      window.__jsErrors.push('emit ' + event + ': ' + (err && err.message ? err.message : err));
    }
  };

  // ------------------------------------------------------------------ static bindings
  function bindStaticEvents() {
    document.querySelectorAll('.nav-item').forEach(function (btn) {
      btn.addEventListener('click', function () { switchTab(btn.dataset.tab); });
    });

    $('btnMin').addEventListener('click', function () { rawApi('window_minimize').catch(function () {}); });
    $('btnMax').addEventListener('click', function () { rawApi('window_toggle_maximize').catch(function () {}); });
    $('btnClose').addEventListener('click', function () { rawApi('window_close').catch(function () {}); });
    const drag = document.querySelector('.topbar-drag');
    if (drag) drag.addEventListener('dblclick', function () { rawApi('window_toggle_maximize').catch(function () {}); });
    $('topSettingsBtn').addEventListener('click', function () { switchTab('settings'); });
    $('topNick').addEventListener('click', function () {
      switchTab('play');
      setTimeout(function () {
        $('nickInput').focus();
        $('nickInput').select();
        $('nickBox').scrollIntoView({ block: 'center', behavior: 'smooth' });
      }, 80);
    });

    // play
    $('playBtn').addEventListener('click', function () { startLaunch(); });
    $('installBtn').addEventListener('click', installOnly);
    $('tuneBtn').addEventListener('click', function () {
      switchTab('settings');
      setTimeout(function () { $('settingsLaunch').scrollIntoView({ block: 'start', behavior: 'smooth' }); }, 60);
    });
    $('fixJavaBtn').addEventListener('click', browseJava);
    $('quickNewBuild').addEventListener('click', startCreateBuild);
    $('nickInput').addEventListener('input', updateNickState);
    $('nickInput').addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); saveNick(); } });
    $('nickSaveBtn').addEventListener('click', saveNick);
    $('nickRandomBtn').addEventListener('click', function () {
      $('nickInput').value = randomNick();
      updateNickState();
      $('nickInput').focus();
    });

    // builds
    $('newBuildBtn').addEventListener('click', startCreateBuild);
    $('buildsGrid').addEventListener('click', function (e) {
      const card = e.target.closest('.build-card');
      if (!card) return;
      const btn = e.target.closest('button[data-action]');
      const build = state.builds.find(function (b) { return b.id === card.dataset.id; });
      if (!build) return;
      const action = btn ? btn.dataset.action : 'select';
      if (action === 'select') {
        if (build.id === state.activeId) { if (btn) switchTab('play'); } else { selectBuild(build.id); }
      } else if (action === 'edit') {
        startEditBuild(build.id);
      } else if (action === 'remove') {
        removeBuild(build);
      }
    });
    $('buildName').addEventListener('input', function () { $('buildFormError').textContent = ''; });
    $('buildLoader').addEventListener('change', function () {
      $('buildFormError').textContent = '';
      loadVersions($('buildLoader').value, $('showSnapshots').checked, '');
    });
    $('buildVersion').addEventListener('change', function () { $('buildFormError').textContent = ''; renderPopularVersions(); });
    $('showSnapshots').addEventListener('change', function () {
      loadVersions($('buildLoader').value, $('showSnapshots').checked, $('buildVersion').value);
    });
    $('buildRam').addEventListener('input', updateBuildRamLabel);
    $('saveBuildBtn').addEventListener('click', saveBuild);
    $('cancelBuildBtn').addEventListener('click', closeEditor);

    // settings
    $('browseDirBtn').addEventListener('click', browseDir);
    $('browseJavaBtn').addEventListener('click', browseJava);
    $('openGameBtn').addEventListener('click', function () { openFolder('game'); });
    $('gameDir').addEventListener('change', async function () {
      let value = $('gameDir').value.trim();
      if (!value) value = state.defaultMcDir || '';
      const ok = await persistConfig({ minecraft_directory: value }, 'Папка игры сохранена.');
      $('gameDir').value = ok ? (state.config.minecraft_directory || value) : (state.config.minecraft_directory || '');
      if (ok) { detectJava(); refreshMods(true); }
    });
    $('javaPath').addEventListener('change', async function () {
      const value = $('javaPath').value.trim();
      const ok = await persistConfig({ java_path: value }, value ? 'Java сохранена.' : 'Java: автоматический выбор.');
      $('javaPath').value = ok ? (state.config.java_path || '') : (state.config.java_path || '');
      if (ok) detectJava();
    });
    $('closeOnLaunch').addEventListener('change', function () {
      persistConfig({ close_on_launch: $('closeOnLaunch').checked });
    });
    $('accentPicker').addEventListener('click', function (e) {
      const btn = e.target.closest('.accent-option');
      if (btn) applyAccent(btn.dataset.accent, true);
    });

    // content

    // servers
    $('addServerBtn').addEventListener('click', addServer);
    $('serverIp').addEventListener('keydown', function (e) { if (e.key === 'Enter') addServer(); });
    $('serversList').addEventListener('click', onServersClick);

    // friends
    $('addFriendBtn').addEventListener('click', addFriend);
    $('friendName').addEventListener('keydown', function (e) { if (e.key === 'Enter') addFriend(); });
    $('friendsList').addEventListener('click', onFriendsClick);

    // tunnel (Veloce LAN)
    $('tunnelStartBtn').addEventListener('click', startTunnel);
    $('tunnelStopBtn').addEventListener('click', stopTunnel);
    $('portFromMcBtn').addEventListener('click', portFromMinecraft);
    [['roleHostBtn', 'host'], ['roleJoinBtn', 'join']].forEach(function (pair) {
      const btn = $(pair[0]);
      if (!btn) return;
      btn.addEventListener('click', function () {
        if (tunnelActive()) return;
        state.tunnelRole = pair[1];
        updateTunnelUi();
        rawApi('save_config', { tunnel_mode: pair[1] }).then(function (r) {
          if (r && r.ok && r.config) state.config = r.config;
        }).catch(function () {});
      });
    });
    if ($('tunnelRoom')) {
      $('tunnelRoom').addEventListener('input', function () {
        const clean = sanitizeRoom(this.value);
        if (this.value !== clean) this.value = clean;
      });
      $('tunnelRoom').addEventListener('keydown', function (e) {
        if (e.key === 'Enter') { e.preventDefault(); startTunnel(); }
      });
    }
    if ($('tunnelPasteRoomBtn')) {
      $('tunnelPasteRoomBtn').addEventListener('click', async function () {
        try {
          let text = '';
          if (navigator.clipboard && navigator.clipboard.readText) text = await navigator.clipboard.readText();
          const clean = sanitizeRoom(text);
          if (!clean) { showToast('В буфере нет кода комнаты.', 'warn'); return; }
          $('tunnelRoom').value = clean;
          showToast('Код вставлен: ' + clean, 'success');
          $('tunnelRoom').focus();
        } catch (err) {
          showToast('Не удалось прочитать буфер обмена — вставь код вручную (Ctrl+V).', 'warn');
          $('tunnelRoom').focus();
        }
      });
    }
    $('tunnelCopyBtn').addEventListener('click', function () {
      const value = ($('tunnelAddress').value || '').trim();
      if (!value) {
        showToast(state.tunnelRole === 'host' ? 'Сначала создай сеть — код появится здесь.' : 'Сначала подключись — адрес появится здесь.', 'warn');
        return;
      }
      copyText(value, state.tunnelRole === 'host' ? 'Код комнаты скопирован.' : 'Адрес для Minecraft скопирован.');
    });

    // mods catalog
    if ($('modSearchBtn')) $('modSearchBtn').addEventListener('click', function () { searchMods(true); });
    if ($('modSearchInput')) $('modSearchInput').addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); searchMods(true); }
    });
    if ($('modVersionSelect')) $('modVersionSelect').addEventListener('change', function () { this.dataset.userSet = '1'; searchMods(true); });
    if ($('modLoaderSelect')) $('modLoaderSelect').addEventListener('change', function () { this.dataset.userSet = '1'; searchMods(true); });
    if ($('modsPrevBtn')) $('modsPrevBtn').addEventListener('click', function () {
      state.modsCatalog.offset = Math.max(0, (state.modsCatalog.offset || 0) - (state.modsCatalog.limit || 24));
      searchMods(false);
    });
    if ($('modsNextBtn')) $('modsNextBtn').addEventListener('click', function () {
      const m = state.modsCatalog;
      const next = (m.offset || 0) + (m.limit || 24);
      if (next < (m.total || 0)) { m.offset = next; searchMods(false); }
    });
    if ($('modsCatalog')) $('modsCatalog').addEventListener('click', function (e) {
      const btn = e.target.closest('[data-mod-action]');
      if (!btn) return;
      const action = btn.dataset.modAction;
      if (action === 'open') {
        const url = btn.dataset.url || '';
        if (url) rawApi('open_url', url).catch(function (err) { showToast(err.message, 'error'); });
        return;
      }
      if (action === 'install') {
        installModFromCatalog(btn.dataset.slug || '', btn.dataset.title || btn.dataset.slug || 'Мод');
      }
    });
    if ($('openModsFolderBtn')) $('openModsFolderBtn').addEventListener('click', function () { openFolder('mods'); });
    if ($('refreshInstalledModsBtn')) $('refreshInstalledModsBtn').addEventListener('click', function () { loadInstalledMods(false); });
    if ($('installedModsList')) $('installedModsList').addEventListener('click', function (e) {
      const btn = e.target.closest('[data-del-mod]');
      if (!btn) return;
      deleteInstalledMod(btn.getAttribute('data-del-mod'));
    });

    // support
    if ($('supportMethods')) $('supportMethods').addEventListener('click', onSupportClick);

    // modal
    $('modalOk').addEventListener('click', function () { closeModal(true); });
    $('modalCancel').addEventListener('click', function () { closeModal(false); });
    $('modalBackdrop').addEventListener('click', function () { closeModal(false); });
    window.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !$('modal').hidden) closeModal(false);
    });
  }

  // ------------------------------------------------------------------ boot
  function waitForApi(timeoutMs) {
    if (window.pywebview && window.pywebview.api) return Promise.resolve();
    return new Promise(function (resolve, reject) {
      let settled = false;
      const timer = setTimeout(function () {
        if (settled) return;
        settled = true;
        reject(new Error('Лаунчер не ответил за ' + Math.round(timeoutMs / 1000) + ' с. Перезапусти приложение.'));
      }, timeoutMs);
      function done() {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        resolve();
      }
      window.addEventListener('pywebviewready', done, { once: true });
    });
  }

  async function boot() {
    const splashSub = $('splashSub');
    if (splashSub) splashSub.textContent = 'Загрузка настроек...';
    const res = await rawApi('get_init');
    if (!res || res.ok === false) throw new Error((res && res.error) || 'Не удалось загрузить настройки лаунчера.');
    state.config = res.config || {};
    state.builds = res.builds || [];
    state.activeId = res.activeId || null;
    state.backgrounds = Array.isArray(res.backgrounds) && res.backgrounds.length ? res.backgrounds : BG_FALLBACK;
    state.loaders = Array.isArray(res.loaders) ? res.loaders : [];
    state.appVersion = res.appVersion || '1.0.0';
    state.defaultMcDir = res.minecraftDir || '';

    if (splashSub) splashSub.textContent = 'Подготовка интерфейса...';
    fillLoaderSelect();
    renderBackgrounds();
    applyAccent(state.config.accent || 'green', false);
    setBackground(state.config.background || 'bg_forest.jpg', true);
    renderAll();
    renderSupport();
    if (splashSub) splashSub.textContent = 'Готово!';

    $('appRoot').hidden = false;
    const splash = $('splash');
    splash.classList.add('hide');
    setTimeout(function () { splash.hidden = true; }, 380);

    // Background data loading — failures are shown in their own sections.
    detectJava();
    loadSpecs(true);
    refreshMods(true);
    loadServers();
    loadFriends();
    loadHistory();
    refreshTunnel();
  }

  async function init() {
    bindStaticEvents();
    try {
      await waitForApi(20000);
      await boot();
    } catch (err) {
      const message = (err && err.message) ? err.message : String(err);
      window.__jsErrors.push('init: ' + message);
      const sub = $('splashSub');
      if (sub) {
        sub.textContent = 'Ошибка запуска: ' + message;
        sub.style.color = '#ff9a9a';
      }
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

})();
