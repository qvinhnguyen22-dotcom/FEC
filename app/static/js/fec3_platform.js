/**
 * FEC 3.0 Platform Integration Module
 * Powers:
 * 1. Multi-Enterprise Federated Data Hub on /datacenter
 * 2. Shopee/Zendesk-Style Multi-Enterprise CRM Inbox on /dashboard:
 *    - Per-Enterprise isolated threads with Unread Count badge
 *    - Priority Sorting: Open Exception -> ULTRA -> PRO -> PLUS -> Unread
 *    - Live SLA Response Countdown Timer per tier (ULTRA 5m / PRO 15m / PLUS 30m)
 *    - Conversation Lifecycle Status (OPEN / IN_PROGRESS / RESOLVED)
 *    - Enterprise Operational Context Card + Linked Exception Tickets
 */
(function () {
  const fmtVnd = (n) => Number(n || 0).toLocaleString('vi-VN') + 'đ';

  function _getAnyPortalToken() {
    return (
      sessionStorage.getItem('fec_access_token') ||
      localStorage.getItem('fec_ent_token') ||
      sessionStorage.getItem('fec_ent_token') ||
      localStorage.getItem('fec_rescue_token') ||
      ''
    );
  }

  function cmdFetch(url, opts = {}) {
    const tok = _getAnyPortalToken();
    const headers = Object.assign({}, opts.headers || {});
    if (tok) headers['Authorization'] = `Bearer ${tok}`;
    return fetch(url, Object.assign({}, opts, { headers }));
  }

  let crmState = {
    tenants: [],
    messages: [],
    exceptions: [],
    activeThreadKey: null, // 'ENT:<tenant_id>' or 'SOS:<incident_code>'
    filter: 'ALL',         // 'ALL' | 'EXCEPTION' | 'OPEN' | 'RESOLVED' | 'SOS'
    showSystemLogs: false, // Hide noisy subscription logs by default for clean 1-on-1 chat
  };

  let crmSyncChannel = null;
  try {
    crmSyncChannel = new BroadcastChannel('fec_crm_sync');
    crmSyncChannel.onmessage = (ev) => {
      if (!ev.data) return;
      if (ev.data.type === 'ENTERPRISE_MESSAGE' || ev.data.type === 'ENTERPRISE_EXCEPTION' || ev.data.type === 'SOS_DISPATCHED') {
        refreshDashboardRevenueAndInbox();
      }
    };
  } catch (_) {}

  function notifyCrmSync(payload) {
    try { if (crmSyncChannel) crmSyncChannel.postMessage(payload); } catch (_) {}
  }

  let drawerToastTimer = null;
  function showDrawerToast(msg, kind = 'success') {
    const drawer = document.getElementById('fec3-command-drawer');
    if (drawer && !drawer.classList.contains('hidden')) {
      let toast = document.getElementById('fec3-drawer-inline-toast');
      if (!toast) {
        toast = document.createElement('div');
        toast.id = 'fec3-drawer-inline-toast';
        toast.className = 'fixed top-4 right-6 z-[10050] max-w-md px-4 py-2.5 rounded-xl text-xs font-extrabold shadow-2xl border transition-all';
        drawer.appendChild(toast);
      }
      toast.className = 'fixed top-4 right-6 z-[10050] max-w-md px-4 py-2.5 rounded-xl text-xs font-extrabold shadow-2xl border transition-all ' + (
        kind === 'error'
          ? 'bg-rose-950 border-rose-400 text-rose-100 fec-keep-white'
          : 'bg-emerald-950 border-emerald-400 text-emerald-100 fec-keep-white'
      );
      toast.textContent = msg;
      toast.classList.remove('hidden');
      if (drawerToastTimer) clearTimeout(drawerToastTimer);
      drawerToastTimer = setTimeout(() => toast.classList.add('hidden'), 4800);
    }
    if (typeof window.showStatusBanner === 'function') {
      window.showStatusBanner(msg, kind === 'error' ? 'error' : 'success');
    }
  }

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function formatSlaCountdown(createdIso, slaMinutes) {
    if (!createdIso) return { text: `SLA ≤ ${slaMinutes}p`, overdue: false };
    let normIso = String(createdIso).trim().replace(' ', 'T');
    if (!normIso.endsWith('Z') && !/[+-]\d{2}:?\d{2}$/.test(normIso)) {
      normIso += 'Z';
    }
    const createdMs = Date.parse(normIso);
    if (Number.isNaN(createdMs)) return { text: `SLA ≤ ${slaMinutes}p`, overdue: false };
    const targetMs = createdMs + (Number(slaMinutes || 15) * 60 * 1000);
    const diffSec = Math.floor((targetMs - Date.now()) / 1000);
    const absSec = Math.abs(diffSec);
    const mins = Math.floor(absSec / 60);
    const secs = absSec % 60;
    const mmss = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    if (diffSec >= 0) {
      return { text: `⏱️ Còn ${mmss} / SLA ${slaMinutes}p`, overdue: false, urgent: diffSec <= 120 };
    }
    return { text: `⚠️ Quá hạn SLA +${mmss} (Cam kết ${slaMinutes}p)`, overdue: true, urgent: true };
  }

  function updateAllSlaClocks() {
    document.querySelectorAll('[data-sla-created]').forEach((el) => {
      const iso = el.getAttribute('data-sla-created');
      const mins = Number(el.getAttribute('data-sla-min') || 15);
      const st = formatSlaCountdown(iso, mins);
      el.textContent = st.text;
      el.className = st.overdue
        ? 'px-2 py-0.5 rounded bg-rose-600 text-white font-mono font-black text-[10px] animate-pulse fec-keep-white'
        : (st.urgent
            ? 'px-2 py-0.5 rounded bg-amber-500 text-slate-950 font-mono font-black text-[10px]'
            : 'px-2 py-0.5 rounded bg-emerald-900/80 border border-emerald-500/60 text-emerald-300 font-mono font-bold text-[10px]');
    });
  }

  // =========================================================================
  // A. MULTI-ENTERPRISE AGGREGATED DATA HUB (/datacenter) — PAGINATED 50+ DN
  // =========================================================================
  let dcAllEnterprises = [];
  let dcEntPage = 1;
  const DC_ENT_PAGE_SIZE = 10;
  let dcUsrPage = 1;
  let dcUsrTotalPages = 1;
  let dcUsrDebounceTimer = null;

  window.switchDcHubTab = function (tab) {
    const isUsers = tab === 'users';
    document.getElementById('dc-panel-enterprises')?.classList.toggle('hidden', isUsers);
    document.getElementById('dc-panel-users')?.classList.toggle('hidden', !isUsers);
    const bEnt = document.getElementById('dc-tab-btn-ents');
    const bUsr = document.getElementById('dc-tab-btn-users');
    if (bEnt) bEnt.className = !isUsers ? 'px-3.5 py-1.5 rounded-lg bg-indigo-600 text-white font-extrabold text-xs' : 'px-3.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold text-xs';
    if (bUsr) bUsr.className = isUsers ? 'px-3.5 py-1.5 rounded-lg bg-emerald-600 text-white font-extrabold text-xs' : 'px-3.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold text-xs';
    if (isUsers) {
      loadDcUsersDirectory(dcUsrPage);
    }
  };

  window.debouncedLoadDcUsers = function () {
    if (dcUsrDebounceTimer) clearTimeout(dcUsrDebounceTimer);
    dcUsrDebounceTimer = setTimeout(() => loadDcUsersDirectory(1), 200);
  };

  window.stepDcUsrPage = function (delta) {
    const next = Math.max(1, Math.min(dcUsrTotalPages, dcUsrPage + delta));
    if (next !== dcUsrPage) loadDcUsersDirectory(next);
  };

  async function loadDcUsersDirectory(page = 1) {
    const tbody = document.getElementById('dc-users-tbody');
    if (!tbody) return;
    if (!_getAnyPortalToken()) {
      tbody.innerHTML = '<tr><td colspan="5" class="py-6 text-center text-amber-300 font-semibold">🔒 Vui lòng bấm "Đăng nhập" (Admin / Chỉ huy) ở góc trên phải để xem Danh bạ Users thực.</td></tr>';
      return;
    }
    dcUsrPage = Math.max(1, Number(page || 1));
    const qs = new URLSearchParams({
      page: '1',
      page_size: '5',
      user_page: String(dcUsrPage),
      user_page_size: '15',
      user_search: (document.getElementById('dc-usr-search')?.value || '').trim(),
      role: (document.getElementById('dc-usr-role')?.value || '').trim(),
    });
    try {
      const res = await cmdFetch(`/api/v1/enterprise/scale-demo/overview?${qs.toString()}`);
      if (!res.ok) {
        tbody.innerHTML = '<tr><td colspan="5" class="py-6 text-center text-rose-300 font-semibold">Không đủ quyền truy cập danh bạ Users (cần Admin / Chỉ huy).</td></tr>';
        return;
      }
      const d = await res.json();
      const uDir = d.users_directory || {};
      const sum = d.summary || {};
      dcUsrPage = uDir.page || 1;
      dcUsrTotalPages = uDir.total_pages || 1;

      const sqlPill = document.getElementById('dc-scale-sql-pill');
      if (sqlPill) sqlPill.textContent = `⚡ SQL Query: ${d.query_latency_ms ?? '--'} ms • ${Number(sum.total_users || 0).toLocaleString('vi-VN')} Users`;
      const info = document.getElementById('dc-usr-page-info');
      if (info) info.textContent = `Hiển thị ${(uDir.items || []).length} / ${Number(uDir.total || 0).toLocaleString('vi-VN')} Users • Trang ${dcUsrPage} / ${dcUsrTotalPages}`;

      tbody.innerHTML = (uDir.items || []).map((u) => {
        const rCls = u.role === 'ROLE_ENTERPRISE'
          ? 'bg-indigo-950 text-indigo-300 border-indigo-700'
          : (u.role === 'ROLE_RESCUE'
              ? 'bg-amber-950 text-amber-300 border-amber-700'
              : (u.role === 'ROLE_CITIZEN' ? 'bg-emerald-950 text-emerald-300 border-emerald-700' : 'bg-blue-950 text-blue-300 border-blue-700'));
        return `<tr class="hover:bg-slate-800/50 transition">
          <td class="py-2 px-3 font-semibold text-white">${esc(u.full_name)}</td>
          <td class="py-2 px-3 font-mono text-cyan-300">${esc(u.username)}</td>
          <td class="py-2 px-3 font-mono text-slate-300">${esc(u.email)}</td>
          <td class="py-2 px-3"><span class="px-2 py-0.5 rounded border text-[10px] font-bold ${rCls}">${esc(u.role)}</span></td>
          <td class="py-2 px-3 text-emerald-400 font-bold text-[11px]">● Active</td>
        </tr>`;
      }).join('') || '<tr><td colspan="5" class="py-6 text-center text-slate-400">Không tìm thấy người dùng phù hợp.</td></tr>';
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="5" class="py-6 text-center text-rose-300">Lỗi tải danh bạ Users: ${esc(err.message)}</td></tr>`;
    }
  }
  window.loadDcUsersDirectory = loadDcUsersDirectory;

  function renderDcEnterpriseTablePage() {
    const tbody = document.getElementById('dc-enterprise-tbody');
    if (!tbody) return;
    const kw = (document.getElementById('dc-ent-search')?.value || '').trim().toLowerCase();
    const filtered = kw
      ? dcAllEnterprises.filter((t) =>
          String(t.company_name || '').toLowerCase().includes(kw) ||
          String(t.tenant_code || '').toLowerCase().includes(kw) ||
          String(t.login_email || '').toLowerCase().includes(kw)
        )
      : dcAllEnterprises;
    const totalPages = Math.max(1, Math.ceil(filtered.length / DC_ENT_PAGE_SIZE));
    dcEntPage = Math.max(1, Math.min(dcEntPage, totalPages));
    const slice = filtered.slice((dcEntPage - 1) * DC_ENT_PAGE_SIZE, dcEntPage * DC_ENT_PAGE_SIZE);

    const infoEl = document.getElementById('dc-ent-page-info');
    if (infoEl) {
      infoEl.textContent = `Hiển thị ${slice.length} / ${filtered.length} DN (Trang ${dcEntPage}/${totalPages})`;
    }

    tbody.innerHTML = slice.map((t) => {
      const tierColor = t.subscription_tier === 'ENT_ULTRA'
        ? 'bg-amber-500/20 text-amber-300 border-amber-500/50'
        : (t.subscription_tier === 'ENT_PRO'
            ? 'bg-indigo-500/20 text-indigo-300 border-indigo-500/50'
            : 'bg-slate-700/60 text-slate-300 border-slate-600');
      return `<tr class="hover:bg-slate-800/50 transition">
        <td class="py-2.5 px-3">
          <div class="font-bold text-white">${esc(t.company_name)}</div>
          <div class="text-[10.5px] text-slate-400 font-mono">${esc(t.tenant_code)} • ${esc(t.login_email || ('MST: ' + t.tax_code))}</div>
        </td>
        <td class="py-2.5 px-3">
          <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-800 border border-slate-700 text-cyan-300">${esc(t.business_type)}</span>
        </td>
        <td class="py-2.5 px-3 whitespace-nowrap">
          <span class="px-2 py-0.5 rounded border text-[10px] font-extrabold whitespace-nowrap ${tierColor}">${esc(t.tier_label)}</span>
        </td>
        <td class="py-2.5 px-3 font-mono font-bold text-white whitespace-nowrap">${t.total_facilities_count} cơ sở <span class="text-[10px] text-slate-400 font-normal">(${t.factories_count} NM, ${t.warehouses_count} Kho)</span></td>
        <td class="py-2.5 px-3 font-mono font-bold text-cyan-300 whitespace-nowrap">${t.vehicles_count} xe tải</td>
        <td class="py-2.5 px-3 font-mono text-emerald-400 font-semibold whitespace-nowrap">${fmtVnd(t.total_inventory_value_vnd)}</td>
        <td class="py-2.5 px-3 font-mono text-xs whitespace-nowrap ${t.mutual_aid_enabled ? 'text-amber-300 font-bold' : 'text-slate-500'}">
          ${t.mutual_aid_enabled ? `⚡ Chia sẻ ${t.shared_pumps_count} bơm` : 'Nội bộ'}
        </td>
        <td class="py-2.5 px-3 font-mono text-[10.5px] text-slate-400 whitespace-nowrap">${esc(t.checksum_sha256 || 'SHA-256')}</td>
        <td class="py-2.5 px-3 text-right whitespace-nowrap">
          <a href="/enterprise?tenant_id=${encodeURIComponent(t.id)}" class="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-[11px] font-bold inline-block whitespace-nowrap fec-keep-white">Mở Cổng DN →</a>
        </td>
      </tr>`;
    }).join('');
  }

  window.filterDcEnterpriseTable = function () {
    dcEntPage = 1;
    renderDcEnterpriseTablePage();
  };

  window.stepDcEntPage = function (delta) {
    dcEntPage += delta;
    renderDcEnterpriseTablePage();
  };

  async function refreshDatacenterEnterpriseHub() {
    const hubRoot = document.getElementById('fec3-dc-enterprise-hub');
    if (!hubRoot) return;
    if (!_getAnyPortalToken()) return;
    try {
      const [res, scRes] = await Promise.all([
        cmdFetch('/api/v1/enterprise/tenants'),
        cmdFetch('/api/v1/enterprise/scale-demo/overview?page_size=5&user_page_size=5'),
      ]);
      if (!res.ok) return;
      const data = await res.json();
      const k = data.aggregated_kpis || {};
      dcAllEnterprises = data.enterprises || [];

      const setTxt = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
      };

      if (scRes && scRes.ok) {
        const scData = await scRes.json();
        const uTot = (scData.summary && scData.summary.total_users) || 0;
        const uFmt = Number(uTot).toLocaleString('vi-VN');
        setTxt('dc-kpi-users', uFmt + ' Users');
        setTxt('dc-btn-users-cnt', uFmt);
        setTxt('dc-tab-cnt-users', uFmt);
        const sqlPill = document.getElementById('dc-scale-sql-pill');
        if (sqlPill) sqlPill.textContent = `⚡ SQL Query: ${scData.query_latency_ms ?? '--'} ms • ${uFmt} Users`;
      }
      setTxt('dc-kpi-tenants', `${k.total_enterprises || 0} DN`);
      setTxt('dc-tab-cnt-ents', `${k.total_enterprises || 0}`);
      setTxt('dc-kpi-facilities', `${k.enterprise_facilities_total || 0} (${k.enterprise_factories || 0} NM • ${k.enterprise_warehouses || 0} Kho)`);
      setTxt('dc-kpi-vehicles', `${k.datacenter_all_vehicles || 0} xe`);
      setTxt('dc-kpi-inventory', fmtVnd(k.total_protected_inventory_vnd || 0));
      setTxt('dc-kpi-pumps', `${k.mutual_aid_shared_pumps_pool || 0} máy bơm`);
      renderDcEnterpriseTablePage();
      const usrPanel = document.getElementById('dc-panel-users');
      if (usrPanel && !usrPanel.classList.contains('hidden')) {
        loadDcUsersDirectory(dcUsrPage);
      }
    } catch (err) {
      console.warn('FEC3 DataCenter Hub sync warning:', err);
    }
  }

  // =========================================================================
  // B. COMMAND CENTER RESCUE PARTNER REGISTRATION TAB (/dashboard)
  // =========================================================================
  window.switchCmdAuthTab = function (tab) {
    const isLogin = tab === 'login';
    const lf = document.getElementById('cmd-login-form');
    const rf = document.getElementById('cmd-register-form');
    const tl = document.getElementById('cmd-auth-tab-login');
    const tr = document.getElementById('cmd-auth-tab-register');
    if (lf) lf.classList.toggle('hidden', !isLogin);
    if (rf) rf.classList.toggle('hidden', isLogin);
    if (tl) tl.className = isLogin ? 'py-1.5 rounded bg-blue-600 text-white font-bold fec-keep-white' : 'py-1.5 rounded text-slate-400 hover:text-white font-semibold';
    if (tr) tr.className = !isLogin ? 'py-1.5 rounded bg-emerald-600 text-white font-bold fec-keep-white' : 'py-1.5 rounded text-slate-400 hover:text-white font-semibold';
  };

  window.submitCmdRescueRegister = async function (ev) {
    ev.preventDefault();
    const errBox = document.getElementById('cmd-reg-error-msg');
    if (errBox) errBox.classList.add('hidden');
    try {
      const res = await fetch('/api/v1/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          account_type: 'RESCUE',
          email: document.getElementById('cmd-reg-email').value.trim(),
          password: document.getElementById('cmd-reg-pw').value,
          full_name: document.getElementById('cmd-reg-name').value.trim(),
          phone_number: document.getElementById('cmd-reg-phone').value.trim(),
          station_name: document.getElementById('cmd-reg-station').value.trim(),
        }),
      });
      const json = await res.json();
      if (!res.ok || !json.data) {
        if (errBox) {
          errBox.textContent = (json.error && json.error.message) || json.detail || 'Đăng ký không thành công.';
          errBox.classList.remove('hidden');
        }
        return;
      }
      sessionStorage.setItem('fec_access_token', json.data.access_token);
      sessionStorage.setItem('fec_user_json', JSON.stringify(json.data.user));
      if (typeof window.closeLoginModal === 'function') window.closeLoginModal();
      if (typeof window.renderAuthHeader === 'function') window.renderAuthHeader();
      if (typeof window.loadSosDashboardFeed === 'function') window.loadSosDashboardFeed(true);
      if (typeof window.showStatusBanner === 'function') {
        window.showStatusBanner(`🎉 Đã đăng ký & đăng nhập tài khoản Cứu hộ: ${json.data.user.email} (${json.data.user.full_name})`, 'success');
      }
    } catch (e) {
      if (errBox) {
        errBox.textContent = 'Lỗi kết nối: ' + e.message;
        errBox.classList.remove('hidden');
      }
    }
  };

  // =========================================================================
  // C. SHOPEE / ZENDESK CRM MULTI-ENTERPRISE SPLIT INBOX (/dashboard)
  // =========================================================================
  window.openCommandExceptionDrawer = function () {
    const d = document.getElementById('fec3-command-drawer');
    if (d) d.classList.remove('hidden');
    refreshDashboardRevenueAndInbox();
  };

  window.closeCommandExceptionDrawer = function () {
    const d = document.getElementById('fec3-command-drawer');
    if (d) d.classList.add('hidden');
  };

  window.setCrmInboxFilter = function (flt) {
    crmState.filter = flt;
    const mapIds = {
      ALL: 'crm-flt-all',
      EXCEPTION: 'crm-flt-exc',
      OPEN: 'crm-flt-open',
      RESOLVED: 'crm-flt-done',
      SOS: 'crm-flt-sos',
    };
    Object.entries(mapIds).forEach(([k, id]) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.className = k === flt
        ? 'py-1 rounded bg-blue-600 text-white fec-keep-white'
        : 'py-1 rounded text-slate-300 hover:text-white';
    });
    renderCrmInboxUI();
  };

  window.selectCrmThread = async function (threadKey) {
    crmState.activeThreadKey = threadKey;
    renderCrmInboxUI();
    if (threadKey && threadKey.startsWith('ENT:')) {
      const tid = threadKey.slice(4);
      const tObj = crmState.tenants.find((x) => x.id === tid);
      if (tObj && tObj.unread_count > 0) {
        tObj.unread_count = 0;
        renderCrmInboxUI();
        try {
          await cmdFetch(`/api/v1/marketplace/threads/${encodeURIComponent(tid)}/mark-read`, { method: 'POST' });
        } catch (_) {}
      }
    }
  };

  window.updateCrmConversationStatus = async function (tenantId, newStatus) {
    try {
      const res = await cmdFetch(`/api/v1/marketplace/threads/${encodeURIComponent(tenantId)}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: newStatus }),
      });
      if (res.status === 403) {
        showDrawerToast('🔒 Chỉ tài khoản Trung tâm Chỉ huy mới được thay đổi trạng thái hội thoại CRM!', 'error');
        return;
      }
      if (res.ok) {
        const tObj = crmState.tenants.find((x) => x.id === tenantId);
        if (tObj) {
          tObj.conversation_status = newStatus;
          if (newStatus !== 'OPEN') tObj.unread_count = 0;
        }
        renderCrmInboxUI();
      }
    } catch (_) {}
  };

  window.focusLinkedExceptionCard = function (excId) {
    const el = document.getElementById(`crm-exc-card-${excId}`);
    if (!el) return;
    el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    el.classList.add('ring-2', 'ring-amber-400');
    setTimeout(() => el.classList.remove('ring-2', 'ring-amber-400'), 1800);
  };

  window.fillQuickCommandReply = function (txt) {
    const inp = document.getElementById('fec3-drawer-reply-inp');
    if (inp) {
      inp.value = txt;
      inp.focus();
    }
  };

  window.toggleCrmSystemLogs = function () {
    crmState.showSystemLogs = !crmState.showSystemLogs;
    renderCrmInboxUI();
  };

  window.askAiProposeException = async function (excId) {
    const btn = document.getElementById(`btn-ai-propose-${excId}`);
    if (btn) {
      btn.disabled = true;
      btn.textContent = '⏳ Trợ lý AI FEC đang cập nhật hiện trường & giải lại OR-Tools + MILP...';
    }
    try {
      const res = await cmdFetch(`/api/v1/marketplace/exceptions/${encodeURIComponent(excId)}/ai-propose`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ commander_instruction: 'Cập nhật mực nước thực đo hiện trường và lập phương án điều phối tối ưu mới.' }),
      });
      if (res.status === 403) {
        showDrawerToast('🔒 Cần quyền Trung tâm Chỉ huy (chihuy@fec-command.vn) để yêu cầu AI FEC lập điều phối!', 'error');
        return;
      }
      if (res.ok) {
        await refreshDashboardRevenueAndInbox();
        notifyCrmSync({ type: 'AI_PROPOSAL_READY', exception_id: excId });
        showDrawerToast('🤖 Trợ lý AI FEC đã cập nhật hiện trường & lập xong Bản đề xuất điều phối mới! Bấm Phê duyệt để gửi về Doanh nghiệp.');
      } else {
        showDrawerToast('Không thể tạo đề xuất AI cho phiếu ngoại lệ này.', 'error');
      }
    } catch (e) {
      showDrawerToast('Lỗi kết nối tới Trợ lý AI FEC: ' + e.message, 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  };

  window.approveAiExceptionProposal = async function (excId) {
    const btn = document.getElementById(`btn-ai-approve-${excId}`);
    if (btn) {
      btn.disabled = true;
      btn.textContent = '⏳ Đang đẩy lệnh điều phối mới về trang Doanh nghiệp...';
    }
    try {
      const res = await cmdFetch(`/api/v1/marketplace/exceptions/${encodeURIComponent(excId)}/resolve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          use_ai_proposal: true,
          command_resolution_note: 'Chỉ huy trưởng đã phê duyệt Bản đề xuất điều phối mới của Trợ lý AI FEC và phát lệnh đồng bộ xuống bản đồ của đơn vị.',
          resolved_by: 'Chỉ huy trưởng Trung tâm FEC (Duyệt AI)',
        }),
      });
      if (res.status === 403) {
        showDrawerToast('🔒 Cần quyền Trung tâm Chỉ huy để phê duyệt và đẩy điều phối về Doanh nghiệp!', 'error');
        return;
      }
      if (res.ok) {
        const data = await res.json();
        await refreshDashboardRevenueAndInbox();
        notifyCrmSync({ type: 'EXCEPTION_RESOLVED', exception_id: excId, tenant_id: data.resolved_exception?.tenant_id });
        if (typeof window.loadDashboardData === 'function') await window.loadDashboardData();
        if (typeof window.loadDatasetsList === 'function') await window.loadDatasetsList();
        showDrawerToast('✅ Đã phê duyệt phương án AI FEC và đẩy lệnh điều phối mới đồng bộ ngay sang trang Doanh nghiệp!');
      } else {
        showDrawerToast('Không thể phê duyệt phương án AI.', 'error');
      }
    } catch (e) {
      showDrawerToast('Lỗi kết nối khi phê duyệt: ' + e.message, 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  };

  const resolvingExcIds = new Set();
  window.resolveEnterpriseExceptionAction = async function (excId, mode, pumps = 2, btnEl = null) {
    if (resolvingExcIds.has(excId)) return;
    resolvingExcIds.add(excId);
    const card = document.getElementById(`crm-exc-card-${excId}`);
    const origText = btnEl ? btnEl.textContent : '';
    if (card) {
      card.querySelectorAll('button').forEach((b) => { b.disabled = true; b.classList.add('opacity-60', 'cursor-wait'); });
    }
    if (btnEl) btnEl.textContent = '⏳ Đang phát lệnh & đồng bộ...';

    const noteMap = {
      GRANT_EXTRA_PUMPS: `Trung tâm Chỉ huy phê duyệt chi viện khẩn cấp +${pumps} máy bơm lưu động và cập nhật lại phương án phân bổ trên bản đồ của đơn vị.`,
      DYNAMIC_SAFE_REROUTE: 'Trung tâm Chỉ huy đã khóa nhánh ngập sâu và đẩy lộ trình đường vòng an toàn mới xuống bản đồ đội xe của đơn vị.',
      HOLD_AND_PROTECT: 'Trung tâm Chỉ huy kích hoạt giao thức Hold & Protect tạm dừng xuất bến để bảo vệ 100% phương tiện.',
    };
    try {
      const res = await cmdFetch(`/api/v1/marketplace/exceptions/${encodeURIComponent(excId)}/resolve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dispatch_override_mode: mode,
          extra_pumps_granted: pumps,
          command_resolution_note: noteMap[mode] || 'Đã xử lý ngoại lệ và tái điều phối.',
          resolved_by: 'Chỉ huy trưởng Trung tâm FEC',
        }),
      });
      if (res.status === 403) {
        showDrawerToast('🔒 Cần quyền Trung tâm Chỉ huy để xử lý ngoại lệ!', 'error');
        return;
      }
      if (res.ok) {
        const data = await res.json();
        await refreshDashboardRevenueAndInbox();
        notifyCrmSync({ type: 'EXCEPTION_RESOLVED', exception_id: excId, tenant_id: data.resolved_exception?.tenant_id });
        showDrawerToast(
          data.already_resolved
            ? 'ℹ️ Phiếu ngoại lệ này đã được xử lý và gửi điều phối trước đó.'
            : '✅ Đã phát lệnh xử lý ngoại lệ và đồng bộ bản đồ điều phối mới về trang Doanh nghiệp!'
        );
        if (typeof window.loadDashboardData === 'function') await window.loadDashboardData();
        if (typeof window.loadDatasetsList === 'function') await window.loadDatasetsList();
      } else {
        showDrawerToast('Không thể xử lý phiếu ngoại lệ, vui lòng thử lại.', 'error');
      }
    } catch (e) {
      showDrawerToast('Lỗi kết nối khi phát lệnh: ' + e.message, 'error');
    } finally {
      resolvingExcIds.delete(excId);
      if (btnEl && origText) btnEl.textContent = origText;
    }
  };

  function getStatusPillHtml(statusVal) {
    if (statusVal === 'RESOLVED') {
      return '<span class="px-1.5 py-0.2 rounded bg-emerald-950 border border-emerald-600/70 text-emerald-300 text-[9px] font-bold">✅ Đã xong</span>';
    }
    if (statusVal === 'IN_PROGRESS') {
      return '<span class="px-1.5 py-0.2 rounded bg-sky-950 border border-sky-500/70 text-sky-300 text-[9px] font-bold">🔄 Đang xử lý</span>';
    }
    return '<span class="px-1.5 py-0.2 rounded bg-amber-950 border border-amber-500/70 text-amber-300 text-[9px] font-bold">📥 Mở</span>';
  }

  function buildCategorizedThreads() {
    const threads = [];
    const msgsByKey = {};
    crmState.messages.forEach((m) => {
      const k = m.incident_code ? `SOS:${m.incident_code}` : (m.tenant_id ? `ENT:${m.tenant_id}` : null);
      if (!k) return;
      if (!msgsByKey[k]) msgsByKey[k] = [];
      msgsByKey[k].push(m);
    });

    const excByTenant = {};
    crmState.exceptions.forEach((e) => {
      if (!excByTenant[e.tenant_id]) excByTenant[e.tenant_id] = [];
      excByTenant[e.tenant_id].push(e);
    });

    crmState.tenants.forEach((t) => {
      const key = `ENT:${t.id}`;
      const tMsgs = msgsByKey[key] || [];
      const tExcs = excByTenant[t.id] || [];
      const openExcs = tExcs.filter((e) => e.status === 'OPEN' || e.status === 'AI_PROPOSED');
      const humanMsgs = tMsgs.filter((m) => m.sender_role !== 'AI_SYSTEM');
      const lastMsg = humanMsgs[humanMsgs.length - 1] || tMsgs[tMsgs.length - 1] || null;
      const tierScore = t.subscription_tier === 'ENT_ULTRA' ? 300 : (t.subscription_tier === 'ENT_PRO' ? 150 : 40);
      const unread = Number(t.unread_count || 0);
      const priorityScore = (openExcs.length * 1000) + tierScore + (unread * 25) + (humanMsgs.length * 2);

      threads.push({
        key,
        kind: 'ENT',
        tenant: t,
        title: t.company_name,
        subtitle: `${(t.cluster_name || '').split('(')[0].trim()} • ${t.total_facilities_count} kho/nm • ${t.vehicles_count} xe`,
        tier: t.subscription_tier,
        tierShort: t.subscription_tier === 'ENT_ULTRA' ? 'ULTRA' : (t.subscription_tier === 'ENT_PRO' ? 'PRO' : 'PLUS'),
        convStatus: t.conversation_status || 'OPEN',
        unreadCount: unread,
        openExcCount: openExcs.length,
        exceptions: tExcs,
        messages: tMsgs,
        lastSnippet: lastMsg ? lastMsg.message_text : 'Chưa có tin nhắn mới',
        lastSenderRole: lastMsg ? lastMsg.sender_role : '',
        priorityScore,
      });
    });

    Object.keys(msgsByKey).forEach((k) => {
      if (!k.startsWith('SOS:')) return;
      const code = k.slice(4);
      const sMsgs = msgsByKey[k] || [];
      const lastM = sMsgs[sMsgs.length - 1];
      threads.push({
        key: k,
        kind: 'SOS',
        incidentCode: code,
        title: `Ca Cứu Hộ #${code}`,
        subtitle: lastM ? `Người gửi: ${lastM.sender_name}` : 'Kênh cứu hộ hiện trường',
        tier: 'SOS',
        tierShort: 'SOS',
        convStatus: 'OPEN',
        unreadCount: 0,
        openExcCount: 0,
        exceptions: [],
        messages: sMsgs,
        lastSnippet: lastM ? lastM.message_text : '',
        lastSenderRole: lastM ? lastM.sender_role : '',
        priorityScore: 500 + sMsgs.length,
      });
    });

    threads.sort((a, b) => b.priorityScore - a.priorityScore);
    return threads;
  }

  window.renderCrmInboxUI = function () {
    const allThreads = buildCategorizedThreads();
    if (!allThreads.length) return;

    if (!crmState.activeThreadKey || !allThreads.some((th) => th.key === crmState.activeThreadKey)) {
      crmState.activeThreadKey = allThreads[0].key;
    }

    const q = ((document.getElementById('crm-thread-search') && document.getElementById('crm-thread-search').value) || '').trim().toLowerCase();
    const filtered = allThreads.filter((th) => {
      if (crmState.filter === 'EXCEPTION' && th.openExcCount === 0) return false;
      if (crmState.filter === 'OPEN' && th.convStatus === 'RESOLVED') return false;
      if (crmState.filter === 'RESOLVED' && th.convStatus !== 'RESOLVED') return false;
      if (crmState.filter === 'SOS' && th.kind !== 'SOS') return false;
      if (q) {
        const hay = `${th.title} ${th.subtitle} ${th.tenant ? th.tenant.tax_code + ' ' + th.tenant.login_email : ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const sel1 = document.getElementById('fec3-cmd-target-select');
    if (sel1) sel1.value = crmState.activeThreadKey;
    const sel2 = document.getElementById('fec3-drawer-target-select');
    if (sel2) sel2.value = crmState.activeThreadKey;

    // 1. Left Thread List (Shopee/Zendesk style: Tier + Unread + Status + Open Exception)
    const listBox = document.getElementById('fec3-crm-thread-list');
    if (listBox) {
      listBox.innerHTML = filtered.length ? filtered.map((th) => {
        const active = th.key === crmState.activeThreadKey;
        const tierCls = th.tier === 'ENT_ULTRA'
          ? 'bg-amber-400 text-slate-950'
          : (th.tier === 'ENT_PRO'
              ? 'bg-indigo-500 text-white fec-keep-white'
              : (th.tier === 'SOS' ? 'bg-rose-600 text-white fec-keep-white' : 'bg-slate-700 text-slate-200'));
        const waitingReply = th.unreadCount > 0 || th.lastSenderRole === 'ENTERPRISE' || th.lastSenderRole === 'CITIZEN';
        return `<button type="button" onclick="selectCrmThread('${th.key}')" class="w-full text-left px-3.5 py-3 transition flex items-start gap-2.5 ${active ? 'bg-blue-950/75 border-l-4 border-l-cyan-400' : 'hover:bg-slate-900/70'}">
          <div class="relative w-9 h-9 rounded-xl shrink-0 flex items-center justify-center font-black text-xs ${th.openExcCount > 0 ? 'bg-rose-600 text-white fec-keep-white' : 'bg-slate-800 text-cyan-300 border border-slate-700'}">
            ${th.kind === 'SOS' ? '🆘' : '🏭'}
            ${th.unreadCount > 0 ? `<span class="absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] px-1 rounded-full bg-rose-600 text-white text-[9.5px] font-black flex items-center justify-center shadow fec-keep-white">${th.unreadCount}</span>` : ''}
          </div>
          <div class="min-w-0 flex-1">
            <div class="flex items-center justify-between gap-1.5">
              <span class="font-extrabold text-xs text-white truncate">${esc(th.title)}</span>
              <span class="px-1.5 py-0.2 rounded text-[9px] font-black shrink-0 ${tierCls}">${th.tierShort}</span>
            </div>
            <div class="flex items-center justify-between gap-1 mt-0.5">
              <span class="text-[10px] text-slate-400 truncate">${esc(th.subtitle)}</span>
              ${th.kind === 'ENT' ? getStatusPillHtml(th.convStatus) : ''}
            </div>
            <div class="flex items-center justify-between gap-1.5 mt-1">
              <span class="text-[10.5px] truncate ${waitingReply ? 'text-amber-200 font-bold' : 'text-slate-400'}">
                ${esc(th.lastSnippet)}
              </span>
              ${th.openExcCount > 0 ? `<span class="px-1.5 py-0.5 rounded-full bg-rose-600 text-white text-[9px] font-black shrink-0 fec-keep-white">🚨 ${th.openExcCount} Ngoại lệ</span>` : ''}
            </div>
          </div>
        </button>`;
      }).join('') : '<div class="p-6 text-center text-xs text-slate-400">Không có hội thoại khớp bộ lọc.</div>';
    }

    // 2. Inline Thread Pills on Bottom Dashboard Panel
    const pillsBox = document.getElementById('fec3-inline-thread-pills');
    if (pillsBox) {
      pillsBox.innerHTML = allThreads.map((th) => {
        const active = th.key === crmState.activeThreadKey;
        const shortName = th.title.length > 20 ? th.title.slice(0, 18) + '…' : th.title;
        return `<button type="button" onclick="selectCrmThread('${th.key}')" class="px-2.5 py-1 rounded-lg text-[10.5px] font-bold shrink-0 border flex items-center gap-1 transition ${active ? 'bg-blue-600 border-blue-400 text-white fec-keep-white' : 'bg-slate-900 border-slate-700 text-slate-300 hover:text-white'}">
          ${th.openExcCount > 0 ? '<span class="w-2 h-2 rounded-full bg-rose-500 animate-ping"></span>' : ''}
          <span>${esc(shortName)}</span>
          ${th.unreadCount > 0 ? `<span class="px-1 rounded-full bg-rose-600 text-white text-[9px] font-black fec-keep-white">${th.unreadCount}</span>` : `<span class="text-[9px] opacity-80">(${th.tierShort})</span>`}
        </button>`;
      }).join('');
    }

    // 3. Active Enterprise Context Header + Conversation Status Switcher + Linked Exception Tickets
    const activeThread = allThreads.find((th) => th.key === crmState.activeThreadKey) || allThreads[0];
    const hdrBox = document.getElementById('fec3-crm-active-header');
    const inlineBar = document.getElementById('fec3-inline-company-bar');
    const excList = document.getElementById('fec3-drawer-exceptions-list');

    if (activeThread.kind === 'ENT') {
      const t = activeThread.tenant;
      const st = activeThread.convStatus;
      const btnSt = (code, label, activeCls) =>
        `<button type="button" onclick="updateCrmConversationStatus('${t.id}','${code}')" class="px-2 py-0.5 rounded text-[10px] font-bold border transition ${st === code ? activeCls : 'bg-slate-900 border-slate-700 text-slate-400 hover:text-white'}">${label}</button>`;

      if (hdrBox) {
        hdrBox.innerHTML = `
          <div class="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div class="flex items-center gap-2 flex-wrap">
                <span class="text-sm font-black text-white">🏭 ${esc(t.company_name)}</span>
                <span class="px-2 py-0.5 rounded bg-amber-500/20 border border-amber-400/50 text-amber-300 text-[10px] font-black">${esc(t.tier_label)}</span>
              </div>
              <div class="text-[11px] text-slate-300 mt-1">
                📧 <span class="font-mono text-cyan-300">${esc(t.login_email || '--')}</span> •
                📍 ${esc((t.cluster_name || '').split('(')[0].trim())} •
                Kho/NM: <strong>${t.total_facilities_count}</strong> •
                Xe tải: <strong>${t.vehicles_count}</strong> •
                Tồn kho: <strong class="text-emerald-400">${fmtVnd(t.total_inventory_value_vnd)}</strong>
              </div>
              <div class="flex items-center gap-1.5 mt-1.5 flex-wrap">
                <span class="text-[10px] text-slate-400 font-semibold">Trạng thái hội thoại:</span>
                ${btnSt('OPEN', '📥 Mở', 'bg-amber-600 border-amber-400 text-white fec-keep-white')}
                ${btnSt('IN_PROGRESS', '🔄 Đang xử lý', 'bg-sky-600 border-sky-400 text-white fec-keep-white')}
                ${btnSt('RESOLVED', '✅ Đã xong', 'bg-emerald-600 border-emerald-400 text-white fec-keep-white')}
              </div>
            </div>
            <div class="flex items-center gap-1.5 shrink-0">
              <a href="/api/v1/enterprise/tenants/${encodeURIComponent(t.id)}/report?format=html" target="_blank" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[10.5px] font-bold text-emerald-300">📄 Báo cáo DN</a>
              <a href="/enterprise?tenant_id=${encodeURIComponent(t.id)}" target="_blank" class="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-[10.5px] font-bold fec-keep-white">Mở Cổng DN ↗</a>
            </div>
          </div>
        `;
      }
      if (inlineBar) {
        inlineBar.innerHTML = `🏭 <strong class="text-white">${esc(t.company_name)}</strong> (${esc(t.tier_label)}) • ${t.total_facilities_count} kho/nm • ${t.vehicles_count} xe • ${getStatusPillHtml(st)} ${activeThread.openExcCount > 0 ? `<strong class="text-rose-400 ml-1">🚨 ${activeThread.openExcCount} Ngoại lệ mở</strong>` : ''}`;
      }
      if (excList) {
        excList.innerHTML = activeThread.exceptions.length
          ? `<div class="text-[10.5px] font-extrabold text-rose-300 uppercase tracking-wide mb-1">📋 Phiếu Ngoại Lệ Riêng Của ${esc(t.company_name)} (Tách biệt với tin nhắn thường):</div>` +
            activeThread.exceptions.map((e) => {
              const isOpen = e.status === 'OPEN';
              const isAiProposed = e.status === 'AI_PROPOSED';
              const isPending = isOpen || isAiProposed;
              const slaMin = Number(e.sla_target_minutes || t.exception_sla_minutes || 15);
              const feeChip = e.exception_fee_vnd > 0
                ? `<span class="px-1.5 py-0.5 rounded bg-amber-500/20 border border-amber-400 text-amber-300 font-mono text-[9.5px] font-bold">💳 Theo lượt: ${fmtVnd(e.exception_fee_vnd)}</span>`
                : `<span class="px-1.5 py-0.5 rounded bg-teal-950 border border-teal-500/60 text-teal-300 text-[9.5px] font-bold">Miễn phí gói ${esc(activeThread.tierShort)}</span>`;

              const prop = e.ai_proposal || null;
              const aiProposalBox = (prop && isPending) ? `
                <div class="p-2.5 rounded-lg bg-sky-950/85 border border-cyan-400/70 space-y-1.5 text-[11px]">
                  <div class="font-extrabold text-cyan-300 flex items-center justify-between gap-2">
                    <span>🤖 BẢN ĐỀ XUẤT ĐIỀU PHỐI MỚI TỪ TRỢ LÝ AI FEC</span>
                    <span class="px-1.5 py-0.2 rounded bg-cyan-500/20 text-cyan-200 font-mono text-[9.5px]">ROI ${esc(prop.simulated_kpis?.roi_multiplier || '--')}</span>
                  </div>
                  <div class="text-slate-200">
                    • Đã cập nhật hiện trường: <strong>Ngập ${prop.field_telemetry_updated?.reported_depth_cm}cm</strong> (Mưa ${prop.field_telemetry_updated?.effective_rainfall_mm}mm • Triều +${prop.field_telemetry_updated?.effective_tide_m}m)<br/>
                    • Đề xuất AI: <strong class="text-amber-300">${esc(prop.recommended_mode_label)}</strong><br/>
                    • Tái giải OR-Tools + MILP: <strong>${prop.simulated_kpis?.vehicles_assigned || 0} xe</strong> / <strong>${prop.simulated_kpis?.orders_serviced || 0} đơn</strong> • <strong>${prop.simulated_kpis?.pumps_deployed || 0} máy bơm</strong> • NEB: <strong class="text-emerald-300">+${fmtVnd(prop.simulated_kpis?.net_economic_benefit_vnd || 0)}</strong>
                  </div>
                  <button type="button" id="btn-ai-approve-${esc(e.id)}" onclick="approveAiExceptionProposal('${esc(e.id)}')" class="w-full py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-black text-[11px] shadow">
                    ✅ Phê Duyệt &amp; Gửi Điều Phối Mới Về Trang Doanh Nghiệp
                  </button>
                </div>
              ` : '';

              return `<div id="crm-exc-card-${esc(e.id)}" class="p-3 rounded-xl border transition ${isPending ? 'bg-rose-950/65 border-rose-500/85' : 'bg-emerald-950/40 border-emerald-700/60'} space-y-1.5 text-xs">
                <div class="flex items-center justify-between gap-2 flex-wrap">
                  <span class="font-extrabold text-white">🚨 #${esc(e.exception_code)} • ${esc(e.location_label)} (${e.reported_depth_cm}cm)</span>
                  <div class="flex items-center gap-1.5 flex-wrap">
                    ${feeChip}
                    ${isPending ? `<span data-sla-created="${esc(e.created_at)}" data-sla-min="${slaMin}">⏱️ SLA ≤ ${slaMin}p</span>` : '<span class="px-2 py-0.5 rounded bg-emerald-700 text-white text-[9.5px] font-black fec-keep-white">✅ ĐÃ GỬI ĐIỀU PHỐI MỚI</span>'}
                  </div>
                </div>
                <div class="text-[11px] text-slate-200">${esc(e.description)}</div>
                ${aiProposalBox}
                ${isPending ? `
                  <div class="flex flex-wrap gap-1.5 pt-1">
                    ${!prop ? `<button type="button" id="btn-ai-propose-${esc(e.id)}" onclick="askAiProposeException('${esc(e.id)}')" class="w-full py-1.5 px-2.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-black text-[11px] shadow">🤖 Nhờ Trợ Lý AI FEC Cập Nhật Hiện Trường &amp; Lập Điều Phối Mới</button>` : ''}
                    <button type="button" onclick="resolveEnterpriseExceptionAction('${e.id}','GRANT_EXTRA_PUMPS',2,this)" class="px-2 py-1 rounded-lg bg-emerald-700 hover:bg-emerald-600 text-white font-bold text-[10px] fec-keep-white">⚡ Chi viện nhanh +2 Bơm</button>
                    <button type="button" onclick="resolveEnterpriseExceptionAction('${e.id}','DYNAMIC_SAFE_REROUTE',0,this)" class="px-2 py-1 rounded-lg bg-blue-700 hover:bg-blue-600 text-white font-bold text-[10px] fec-keep-white">🔀 Đổi tuyến an toàn</button>
                    <button type="button" onclick="resolveEnterpriseExceptionAction('${e.id}','HOLD_AND_PROTECT',1,this)" class="px-2 py-1 rounded-lg bg-rose-700 hover:bg-rose-600 text-white font-bold text-[10px] fec-keep-white">🛑 Hold &amp; Protect</button>
                  </div>
                ` : `<div class="text-[10.5px] text-emerald-300 font-semibold">✓ Đã chỉ đạo: ${esc(e.command_resolution_note || '')}</div>`}
              </div>`;
            }).join('')
          : '';
      }
    } else {
      if (hdrBox) {
        hdrBox.innerHTML = `<div class="text-sm font-black text-rose-300">🆘 ${esc(activeThread.title)} — ${esc(activeThread.subtitle)}</div>`;
      }
      if (inlineBar) {
        inlineBar.innerHTML = `🆘 <strong class="text-rose-300">${esc(activeThread.title)}</strong> — Kênh liên lạc trực tiếp người gửi SOS`;
      }
      if (excList) excList.innerHTML = '';
    }

    // 4. Isolated 1-on-1 Messages (hide noisy AI_SYSTEM subscription logs by default with 1-click toggle)
    const sysLogCount = activeThread.messages.filter((m) => m.sender_role === 'AI_SYSTEM').length;
    const visibleMsgs = crmState.showSystemLogs
      ? activeThread.messages
      : activeThread.messages.filter((m) => m.sender_role !== 'AI_SYSTEM');
    const sysToggleHtml = sysLogCount > 0
      ? `<div class="flex justify-center mb-1"><button type="button" onclick="toggleCrmSystemLogs()" class="px-2.5 py-0.5 rounded-full bg-slate-900/90 hover:bg-slate-800 border border-slate-700 text-[10px] text-slate-300 font-semibold">${crmState.showSystemLogs ? `🔽 Ẩn ${sysLogCount} thông báo hệ thống` : `🤖 Đang ẩn ${sysLogCount} thông báo hệ thống tự động (Bấm để xem)`}</button></div>`
      : '';

    const msgsHtml = sysToggleHtml + (visibleMsgs.length ? visibleMsgs.map((m) => {
      const isCmd = m.sender_role === 'COMMAND_CENTER';
      const isAi = m.sender_role === 'AI_SYSTEM';
      const cls = isCmd
        ? 'bg-blue-600 text-white ml-10 fec-keep-white'
        : (isAi ? 'bg-slate-800/75 border border-slate-700 text-slate-300 mr-8 text-[10.5px]' : 'bg-amber-950/75 border border-amber-500/70 text-amber-100 mr-8');
      const roleIcon = isCmd ? '🛡️ Bàn trực Chỉ huy' : (isAi ? '🤖 Hệ thống tự động' : '🏭 Doanh nghiệp gửi');
      const linkedExcId = m.metadata && m.metadata.linked_exception_id;
      const linkedExcCode = m.metadata && m.metadata.exception_code;
      const linkBtn = linkedExcId
        ? `<button type="button" onclick="focusLinkedExceptionCard('${esc(linkedExcId)}')" class="mt-1.5 inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-600/80 hover:bg-rose-500 text-white text-[10px] font-bold fec-keep-white">🔗 Xem Phiếu Ngoại Lệ #${esc(linkedExcCode || '')} ↑</button>`
        : '';
      return `<div class="p-2.5 rounded-xl text-xs ${cls}">
        <div class="text-[9.5px] font-bold opacity-85 mb-0.5">${roleIcon} • ${esc(m.sender_name)}</div>
        <div class="whitespace-pre-line leading-relaxed">${esc(m.message_text)}</div>
        ${linkBtn}
      </div>`;
    }).join('') : '<div class="text-xs text-slate-400 text-center py-6">Chưa có tin nhắn trao đổi trực tiếp với đơn vị này. Hãy gửi chỉ đạo đầu tiên bên dưới!</div>');

    const box1 = document.getElementById('fec3-cmd-chat-stream');
    if (box1) { box1.innerHTML = msgsHtml; box1.scrollTop = box1.scrollHeight; }
    const box2 = document.getElementById('fec3-drawer-chat-stream');
    if (box2) { box2.innerHTML = msgsHtml; box2.scrollTop = box2.scrollHeight; }

    updateAllSlaClocks();
  };

  async function refreshDashboardRevenueAndInbox() {
    const hasDashboard = document.getElementById('fec3-dashboard-revenue-zone') || document.getElementById('fec3-command-drawer');
    if (!hasDashboard) return;
    if (!sessionStorage.getItem('fec_access_token')) return;
    try {
      const [revRes, tenRes, msgRes, excRes] = await Promise.all([
        cmdFetch('/api/v1/marketplace/revenue-ledger'),
        cmdFetch('/api/v1/enterprise/tenants'),
        cmdFetch('/api/v1/marketplace/messages?limit=250'),
        cmdFetch('/api/v1/marketplace/exceptions'),
      ]);

      if (excRes.ok) {
        const ed = await excRes.json();
        crmState.exceptions = ed.exceptions || [];
        const openCnt = ed.open_count || 0;
        const badge = document.getElementById('hdr-exc-badge');
        if (badge) {
          badge.textContent = openCnt;
          badge.className = openCnt > 0
            ? 'px-1.5 py-0.2 rounded-full bg-rose-600 text-white text-[10px] font-black animate-pulse fec-keep-white'
            : 'px-1.5 py-0.2 rounded-full bg-slate-700 text-slate-300 text-[10px] font-bold';
        }
      }

      if (revRes.ok) {
        const rev = await revRes.json();
        const k = rev.kpis || {};
        const setEl = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
        const totalMrr = (k.b2b_mrr_vnd || 0) + (k.b2c_mrr_vnd || 0);
        const mrrCompact = totalMrr >= 1000000 ? `${(totalMrr / 1000000).toFixed(1)} Tr/th` : fmtVnd(totalMrr) + '/th';
        setEl('fec3-rev-gmv', fmtVnd(k.rescue_gmv_vnd));
        setEl('fec3-rev-commission', fmtVnd(k.platform_commission_revenue_vnd));
        setEl('fec3-rev-takerate', `Take-rate TB: ${k.blended_take_rate_pct}% (8%–15%)`);
        setEl('fec3-rev-payout', fmtVnd(k.rescuer_partner_payout_vnd));
        setEl('fec3-rev-mrr', mrrCompact);
        setEl('fec3-rev-mrr-sub', `${k.b2b_active_tenants} DN + ${k.b2c_paid_subscribers} VIP`);

        const tb = document.getElementById('fec3-ledger-tbody');
        if (tb) {
          tb.innerHTML = (rev.transactions || []).slice(0, 12).map((tx) => {
            const isLife = tx.category === 'CITIZEN_RESCUE';
            const rateBadge = isLife
              ? '<span class="px-1.5 py-0.5 rounded bg-emerald-950 border border-emerald-700 text-emerald-300 font-bold text-[10px] whitespace-nowrap">0% • CSR</span>'
              : (tx.platform_take_rate_pct <= 8.5
                  ? `<span class="px-1.5 py-0.5 rounded bg-rose-950 border border-rose-600 text-rose-300 font-bold text-[10px] whitespace-nowrap">${tx.platform_take_rate_pct}% • Lũ Đỏ</span>`
                  : `<span class="px-1.5 py-0.5 rounded bg-blue-950 border border-blue-700 text-blue-300 font-bold text-[10px] whitespace-nowrap">${tx.platform_take_rate_pct}%</span>`);
            return `<tr class="border-b border-slate-800/70 text-[11px]">
              <td class="py-2 px-1.5 font-mono font-bold text-white whitespace-nowrap">${esc(tx.incident_code)}</td>
              <td class="py-2 px-1.5">
                <div class="font-semibold text-slate-200 truncate max-w-[130px]">${esc(tx.requester_name)}</div>
                <span class="text-[9.5px] font-bold text-amber-300">${esc(tx.requester_tier)}</span>
              </td>
              <td class="py-2 px-1.5 text-slate-300 truncate max-w-[125px]">${esc(tx.station_name)}</td>
              <td class="py-2 px-1.5 font-mono text-slate-200 whitespace-nowrap">${isLife ? '0đ (CSR)' : fmtVnd(tx.gross_reference_fare_vnd)}</td>
              <td class="py-2 px-1.5 whitespace-nowrap">${rateBadge}</td>
              <td class="py-2 px-1.5 font-mono font-bold text-amber-400 whitespace-nowrap">+${fmtVnd(tx.platform_commission_vnd)}</td>
              <td class="py-2 px-1.5 font-mono font-bold text-emerald-400 whitespace-nowrap">${fmtVnd(tx.rescuer_payout_vnd)}</td>
            </tr>`;
          }).join('');
        }
      }

      if (tenRes.ok) crmState.tenants = (await tenRes.json()).enterprises || [];
      if (msgRes.ok) crmState.messages = (await msgRes.json()).messages || [];

      renderCrmInboxUI();
    } catch (err) {
      console.warn('FEC3 Dashboard sync warning:', err);
    }
  }

  async function sendCommandReplyFromInputs(selectId, inputId) {
    const sel = document.getElementById(selectId);
    const inp = document.getElementById(inputId);
    const txt = (inp && inp.value || '').trim();
    const targetKey = (sel && sel.value) || crmState.activeThreadKey;
    if (!txt || !targetKey) return;
    inp.value = '';
    const [kind, targetVal] = targetKey.split(':');

    // Optimistic UI: render immediately so commander sees message at 0ms
    crmState.messages.push({
      id: 'tmp-' + Date.now(),
      channel_type: kind === 'SOS' ? 'SOS_RESCUE_CHAT' : 'ENTERPRISE_SUPPORT',
      tenant_id: kind === 'ENT' ? targetVal : null,
      incident_code: kind === 'SOS' ? targetVal : null,
      sender_role: 'COMMAND_CENTER',
      sender_name: 'Chỉ huy trưởng Trung tâm FEC',
      message_text: txt,
      created_at: new Date().toISOString(),
    });
    renderCrmInboxUI();

    const res = await cmdFetch('/api/v1/marketplace/messages', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        channel_type: kind === 'SOS' ? 'SOS_RESCUE_CHAT' : 'ENTERPRISE_SUPPORT',
        tenant_id: kind === 'ENT' ? targetVal : null,
        incident_code: kind === 'SOS' ? targetVal : null,
        sender_role: 'COMMAND_CENTER',
        sender_name: 'Chỉ huy trưởng Trung tâm FEC',
        message_text: txt,
        trigger_ai_copilot: false,
      }),
    });
    if (res.ok) {
      notifyCrmSync({ type: 'COMMAND_MESSAGE', kind, target: targetVal });
      showDrawerToast('✓ Đã gửi chỉ đạo tới đơn vị.');
    }
    await refreshDashboardRevenueAndInbox();
  }

  window.submitCommandCenterReply = async function (ev) {
    ev.preventDefault();
    await sendCommandReplyFromInputs('fec3-cmd-target-select', 'fec3-cmd-reply-inp');
  };

  window.submitDrawerCommandReply = async function (ev) {
    ev.preventDefault();
    await sendCommandReplyFromInputs('fec3-drawer-target-select', 'fec3-drawer-reply-inp');
  };

  // =========================================================================
  // D. ECOSYSTEM SCALE MONITOR (1,000 USERS / 50 ENTERPRISES REAL DB DEMO)
  // =========================================================================
  let scaleState = {
    page: 1,
    totalEntPages: 1,
    userPage: 1,
    totalUsrPages: 1,
    clustersPopulated: false,
  };
  let scaleDebounceTimer = null;

  function showScaleBanner(msg, kind = 'success') {
    const el = document.getElementById('scale-banner-msg');
    if (el) {
      el.className = 'p-2.5 rounded-xl border text-xs font-bold ' + (
        kind === 'error'
          ? 'bg-rose-950/70 border-rose-500/70 text-rose-200'
          : 'bg-emerald-950/70 border-emerald-500/70 text-emerald-200'
      );
      el.textContent = msg;
      el.classList.remove('hidden');
    }
    if (typeof window.showStatusBanner === 'function') {
      window.showStatusBanner(msg, kind === 'error' ? 'error' : 'success');
    } else if (typeof window.showAlert === 'function') {
      window.showAlert(msg, kind === 'error' ? 'error' : 'success');
    }
  }

  async function refreshScaleHeaderBadge() {
    const lbl = document.getElementById('hdr-scale-label');
    if (!lbl || !_getAnyPortalToken()) return;
    try {
      const res = await cmdFetch('/api/v1/enterprise/scale-demo/overview?page_size=5&user_page_size=5');
      if (!res.ok) return;
      const d = await res.json();
      const s = d.summary || {};
      lbl.textContent = `Quy Mô: ${s.total_enterprises || 0} DN / ${Number(s.total_users || 0).toLocaleString('vi-VN')} Users`;
    } catch (_) {}
  }

  window.openScaleDemoModal = function () {
    const runOpen = async () => {
      const m = document.getElementById('scale-demo-modal');
      if (!m) return;
      m.classList.remove('hidden');
      m.classList.add('flex');
      await loadScaleOverview();
    };
    if (typeof window.ensureAuthenticated === 'function') {
      return window.ensureAuthenticated('Vui lòng đăng nhập tài khoản Chỉ huy / Admin để xem & kích hoạt Scale 1.000 Users / 50 Doanh nghiệp.', runOpen);
    }
    runOpen();
  };

  window.closeScaleDemoModal = function () {
    const m = document.getElementById('scale-demo-modal');
    if (!m) return;
    m.classList.add('hidden');
    m.classList.remove('flex');
  };

  window.switchScaleTab = function (tab) {
    const isEnt = tab === 'enterprises';
    document.getElementById('sc-panel-enterprises')?.classList.toggle('hidden', !isEnt);
    document.getElementById('sc-panel-users')?.classList.toggle('hidden', isEnt);
    const bEnt = document.getElementById('sc-tab-btn-ents');
    const bUsr = document.getElementById('sc-tab-btn-users');
    if (bEnt) bEnt.className = isEnt ? 'px-3 py-1.5 rounded-lg bg-indigo-600 text-white font-extrabold text-xs fec-keep-white' : 'px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 font-bold text-xs';
    if (bUsr) bUsr.className = !isEnt ? 'px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-extrabold text-xs fec-keep-white' : 'px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 font-bold text-xs';
  };

  window.debouncedLoadScaleOverview = function () {
    if (scaleDebounceTimer) clearTimeout(scaleDebounceTimer);
    scaleDebounceTimer = setTimeout(() => loadScaleOverview({ page: 1, user_page: 1 }), 220);
  };

  window.stepScaleEntPage = function (delta) {
    const next = Math.max(1, Math.min(scaleState.totalEntPages, scaleState.page + delta));
    if (next !== scaleState.page) loadScaleOverview({ page: next });
  };

  window.stepScaleUsrPage = function (delta) {
    const next = Math.max(1, Math.min(scaleState.totalUsrPages, scaleState.userPage + delta));
    if (next !== scaleState.userPage) loadScaleOverview({ user_page: next });
  };

  async function loadScaleOverview(overrides = {}) {
    if (overrides.page != null) scaleState.page = overrides.page;
    if (overrides.user_page != null) scaleState.userPage = overrides.user_page;

    const qs = new URLSearchParams({
      page: String(scaleState.page),
      page_size: '10',
      search: (document.getElementById('sc-ent-search')?.value || '').trim(),
      tier: (document.getElementById('sc-ent-tier')?.value || '').trim(),
      cluster_version_id: (document.getElementById('sc-ent-cluster')?.value || '').trim(),
      user_page: String(scaleState.userPage),
      user_page_size: '15',
      user_search: (document.getElementById('sc-usr-search')?.value || '').trim(),
      role: (document.getElementById('sc-usr-role')?.value || '').trim(),
    });

    try {
      const res = await cmdFetch(`/api/v1/enterprise/scale-demo/overview?${qs.toString()}`);
      if (!res.ok) {
        showScaleBanner('Cần đăng nhập tài khoản Chỉ huy / Admin để xem quy mô toàn hệ thống.', 'error');
        return;
      }
      const d = await res.json();
      renderScaleOverviewData(d);
    } catch (err) {
      showScaleBanner('Lỗi tải dữ liệu Scale Monitor: ' + err.message, 'error');
    }
  }
  window.loadScaleOverview = loadScaleOverview;

  function renderScaleOverviewData(d) {
    const s = d.summary || {};
    const rb = d.role_breakdown || {};
    const tb = d.tier_breakdown || {};
    const clusters = d.cluster_breakdown || [];
    const entDir = d.enterprises_directory || {};
    const usrDir = d.users_directory || {};

    scaleState.page = entDir.page || 1;
    scaleState.totalEntPages = entDir.total_pages || 1;
    scaleState.userPage = usrDir.page || 1;
    scaleState.totalUsrPages = usrDir.total_pages || 1;

    const setT = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
    setT('hdr-scale-label', `Quy Mô: ${s.total_enterprises || 0} DN / ${Number(s.total_users || 0).toLocaleString('vi-VN')} Users`);
    setT('scale-latency-pill', `⚡ SQL: ${d.query_latency_ms ?? '--'} ms`);
    setT('sc-kpi-users', Number(s.total_users || 0).toLocaleString('vi-VN'));
    setT('sc-kpi-users-sub', `${Number(s.total_memberships || 0).toLocaleString('vi-VN')} hội viên Rescue Pass`);
    setT('sc-kpi-ents', `${s.total_enterprises || 0} DN`);
    setT('sc-kpi-tiers-sub', `ULTRA ${tb.ENT_ULTRA || 0} • PRO ${tb.ENT_PRO || 0} • PLUS ${tb.ENT_PLUS || 0}`);
    setT('sc-kpi-assets', `${s.total_facilities || 0} kho • ${s.total_vehicles || 0} xe • ${s.total_orders || 0} đơn`);
    setT('sc-kpi-inv', (Number(s.total_inventory_vnd || 0) / 1e9).toFixed(2) + ' Tỷ đ');
    setT('sc-kpi-mrr', (Number(s.total_mrr_vnd || 0) / 1e6).toFixed(1) + ' Tr/tháng');
    setT('sc-kpi-mrr-sub', `B2B ${(Number(s.total_b2b_mrr_vnd || 0) / 1e6).toFixed(1)}tr + B2C ${(Number(s.total_b2c_mrr_vnd || 0) / 1e6).toFixed(1)}tr`);
    setT('sc-tab-cnt-ents', s.total_enterprises || 0);
    setT('sc-tab-cnt-users', Number(s.total_users || 0).toLocaleString('vi-VN'));

    const roleBox = document.getElementById('sc-role-bars');
    if (roleBox) {
      roleBox.innerHTML = [
        { lbl: 'Ban Chỉ Huy', val: rb.COMMAND_STAFF || 0, cls: 'border-blue-600/60 text-blue-300' },
        { lbl: 'Đội Cứu Hộ', val: rb.ROLE_RESCUE || 0, cls: 'border-amber-600/60 text-amber-300' },
        { lbl: 'Doanh Nghiệp', val: rb.ROLE_ENTERPRISE || 0, cls: 'border-indigo-500/60 text-indigo-300' },
        { lbl: 'Người Dân / Tài Xế', val: rb.ROLE_CITIZEN || 0, cls: 'border-emerald-500/60 text-emerald-300' },
      ].map((r) => `<div class="p-2 rounded-lg bg-[#070d1e] border ${r.cls}"><div class="text-lg font-black font-mono">${Number(r.val).toLocaleString('vi-VN')}</div><div class="text-[10px] text-slate-400">${r.lbl}</div></div>`).join('');
    }

    const clBox = document.getElementById('sc-cluster-bars');
    if (clBox) {
      clBox.innerHTML = clusters.map((c) => {
        const shortName = String(c.cluster_name || '').split('(')[0].replace(/^Cụm \d+:\s*/, '').trim();
        return `<div class="p-2 rounded-lg bg-[#070d1e] border border-slate-700/80"><div class="text-sm font-black text-cyan-300 font-mono">${c.enterprises_count} DN</div><div class="text-[9.5px] font-bold text-white truncate" title="${esc(c.cluster_name)}">${esc(shortName)}</div><div class="text-[9px] text-slate-400">${c.facilities_count} kho • ${c.vehicles_count} xe</div></div>`;
      }).join('');
    }

    const clSel = document.getElementById('sc-ent-cluster');
    if (clSel && !scaleState.clustersPopulated && clusters.length > 0) {
      scaleState.clustersPopulated = true;
      clusters.forEach((c) => {
        const opt = document.createElement('option');
        opt.value = c.dataset_version_id;
        opt.textContent = `${c.cluster_name.split('(')[0].trim()} (${c.enterprises_count} DN)`;
        clSel.appendChild(opt);
      });
    }

    const entTbody = document.getElementById('sc-ent-tbody');
    if (entTbody) {
      entTbody.innerHTML = (entDir.items || []).map((t) => {
        const tierCls = t.subscription_tier === 'ENT_ULTRA'
          ? 'bg-amber-500/20 text-amber-300 border-amber-500/50'
          : (t.subscription_tier === 'ENT_PRO' ? 'bg-indigo-500/20 text-indigo-300 border-indigo-500/50' : 'bg-slate-800 text-slate-300 border-slate-600');
        return `<tr class="hover:bg-slate-800/50">
          <td class="py-2 px-2"><div class="font-bold text-white">${esc(t.company_name)}</div><div class="text-[10px] font-mono text-slate-400">${esc(t.tenant_code)} • ${esc(t.login_email || '--')}</div></td>
          <td class="py-2 px-2 text-slate-300 text-[11px]">${esc(String(t.cluster_name || '').split('(')[0].trim())}</td>
          <td class="py-2 px-2"><span class="px-1.5 py-0.5 rounded border text-[10px] font-extrabold ${tierCls}">${esc(t.tier_label)}</span></td>
          <td class="py-2 px-2 font-mono text-cyan-300">${t.facilities_count} kho • ${t.vehicles_count} xe • ${t.orders_count} đơn</td>
          <td class="py-2 px-2 text-right font-mono text-emerald-400">${fmtVnd(t.inventory_value_vnd)}</td>
          <td class="py-2 px-2 text-right font-mono text-slate-200">${fmtVnd(t.monthly_fee_vnd)}</td>
          <td class="py-2 px-2 text-right"><a href="/enterprise?tenant_id=${encodeURIComponent(t.id)}" target="_blank" class="px-2 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-[10.5px] font-bold fec-keep-white">Mở DN ↗</a></td>
        </tr>`;
      }).join('');
    }
    setT('sc-ent-page-info', `Hiển thị ${(entDir.items || []).length} / ${entDir.total || 0} Doanh nghiệp • Trang ${scaleState.page} / ${scaleState.totalEntPages}`);

    const usrTbody = document.getElementById('sc-usr-tbody');
    if (usrTbody) {
      usrTbody.innerHTML = (usrDir.items || []).map((u) => {
        const rCls = u.role === 'ROLE_ENTERPRISE'
          ? 'bg-indigo-950 text-indigo-300 border-indigo-700'
          : (u.role === 'ROLE_RESCUE'
              ? 'bg-amber-950 text-amber-300 border-amber-700'
              : (u.role === 'ROLE_CITIZEN' ? 'bg-emerald-950 text-emerald-300 border-emerald-700' : 'bg-blue-950 text-blue-300 border-blue-700'));
        return `<tr class="hover:bg-slate-800/50">
          <td class="py-1.5 px-2 font-semibold text-white">${esc(u.full_name)}</td>
          <td class="py-1.5 px-2 font-mono text-cyan-300">${esc(u.username)}</td>
          <td class="py-1.5 px-2 font-mono text-slate-300">${esc(u.email)}</td>
          <td class="py-1.5 px-2"><span class="px-1.5 py-0.5 rounded border text-[10px] font-bold ${rCls}">${esc(u.role)}</span></td>
          <td class="py-1.5 px-2 text-emerald-400 font-bold text-[10.5px]">● Active</td>
        </tr>`;
      }).join('');
    }
    setT('sc-usr-page-info', `Hiển thị ${(usrDir.items || []).length} / ${Number(usrDir.total || 0).toLocaleString('vi-VN')} Users • Trang ${scaleState.userPage} / ${scaleState.totalUsrPages}`);
  }

  window.triggerActivateScaleDemo = async function () {
    if (!_getAnyPortalToken()) {
      if (typeof window.openLoginModal === 'function') window.openLoginModal();
      else if (typeof window.openDcLoginModal === 'function') window.openDcLoginModal();
      return;
    }
    const btns = [document.getElementById('btn-scale-activate'), document.getElementById('dc-btn-scale-activate')].filter(Boolean);
    btns.forEach((b) => { b.disabled = true; b.textContent = '⏳ Đang nạp 1.000 Users & 50 DN...'; });
    try {
      const res = await cmdFetch('/api/v1/enterprise/scale-demo/activate?target_enterprises=50&target_users=1000', { method: 'POST' });
      const data = await res.json();
      if (!res.ok) {
        showScaleBanner(data.detail || 'Không đủ quyền (cần tài khoản Admin / Chỉ huy).', 'error');
        return;
      }
      const tel = data.activation_telemetry || {};
      renderScaleOverviewData(data);
      showScaleBanner(`⚡ Scale thành công! Hệ thống đang vận hành ${data.summary.total_enterprises} Doanh nghiệp & ${Number(data.summary.total_users).toLocaleString('vi-VN')} Users thực trong DB (Thời gian xử lý: ${tel.elapsed_ms ?? '--'} ms • Truy vấn SQL: ${data.query_latency_ms} ms).`, 'success');
      await refreshDatacenterEnterpriseHub();
      if (typeof window.loadDatasetsList === 'function') await window.loadDatasetsList();
    } catch (err) {
      showScaleBanner('Lỗi kích hoạt Scale Demo: ' + err.message, 'error');
    } finally {
      btns.forEach((b) => { b.disabled = false; b.textContent = '⚡ Kích Hoạt 1.000 Users / 50 DN'; });
    }
  };

  window.triggerResetScaleDemo = async function () {
    if (!_getAnyPortalToken()) return;
    try {
      const res = await cmdFetch('/api/v1/enterprise/scale-demo/reset', { method: 'POST' });
      const data = await res.json();
      if (!res.ok) {
        showScaleBanner(data.detail || 'Không thể thu gọn dữ liệu.', 'error');
        return;
      }
      renderScaleOverviewData(data);
      showScaleBanner(`↺ Đã thu gọn an toàn về ${data.summary.total_enterprises} Doanh nghiệp gốc & ${data.summary.total_users} tài khoản chuẩn (${data.reset_elapsed_ms ?? '--'} ms).`, 'success');
      await refreshDatacenterEnterpriseHub();
      if (typeof window.loadDatasetsList === 'function') await window.loadDatasetsList();
    } catch (err) {
      showScaleBanner('Lỗi thu gọn Scale Demo: ' + err.message, 'error');
    }
  };

  window.refreshDashboardRevenueAndInbox = async function () {
    await refreshDashboardRevenueAndInbox();
    await refreshScaleHeaderBadge();
  };
  window.refreshCommandCrmInbox = window.refreshDashboardRevenueAndInbox;

  let isSyncingFec3Dashboard = false;
  document.addEventListener('DOMContentLoaded', () => {
    refreshDatacenterEnterpriseHub();
    refreshDashboardRevenueAndInbox();
    refreshScaleHeaderBadge();
    setInterval(updateAllSlaClocks, 1000);
    setInterval(async () => {
      if (document.hidden || isSyncingFec3Dashboard) return;
      isSyncingFec3Dashboard = true;
      try {
        await refreshDashboardRevenueAndInbox();
        await refreshScaleHeaderBadge();
        if (document.getElementById('dc-enterprise-tbody')) {
          await refreshDatacenterEnterpriseHub();
        }
      } finally {
        isSyncingFec3Dashboard = false;
      }
    }, 15000);
  });
})();
