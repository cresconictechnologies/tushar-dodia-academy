/**
 * Tushar Dodia Academy - Visual Website CMS & Drag-Drop Layout Controller
 * Powers the Executive Admin Panel CMS: Section reordering, live announcement
 * preview, programs & pricing management, and instant live publication.
 */

document.addEventListener('DOMContentLoaded', () => {
  // Tab Switching between Student Reports, Business Reports, Inquiries, Directory, and CMS
  const tabSubmissionsBtn = document.getElementById('tabSubmissionsBtn');
  const tabBizReportsBtn = document.getElementById('tabBizReportsBtn');
  const tabInquiriesBtn = document.getElementById('tabInquiriesBtn');
  const tabStudentsBtn = document.getElementById('tabStudentsBtn');
  const tabCmsBtn = document.getElementById('tabCmsBtn');

  const submissionsView = document.getElementById('submissionsViewSection');
  const bizReportsView = document.getElementById('bizReportsViewSection');
  const inquiriesView = document.getElementById('inquiriesViewSection');
  const studentsView = document.getElementById('studentsViewSection');
  const cmsView = document.getElementById('cmsViewSection');

  let lastStudentsLoadTs = 0;
  let lastCmsLoadTs = 0;
  const TAB_CACHE_TTL_MS = 30000;

  function switchMainTab(activeTab) {
    [tabSubmissionsBtn, tabBizReportsBtn, tabInquiriesBtn, tabStudentsBtn, tabCmsBtn].forEach(btn => {
      if (!btn) return;
      btn.style.background = '#ffffff';
      btn.style.color = 'var(--text-secondary)';
      btn.style.border = '1px solid var(--border-light)';
      btn.style.boxShadow = 'none';
    });

    [submissionsView, bizReportsView, inquiriesView, studentsView, cmsView].forEach(view => {
      if (view) view.style.display = 'none';
    });

    if (activeTab === 'submissions' && submissionsView && tabSubmissionsBtn) {
      submissionsView.style.display = 'block';
      tabSubmissionsBtn.style.background = 'var(--royal-blue)';
      tabSubmissionsBtn.style.color = '#ffffff';
      tabSubmissionsBtn.style.border = 'none';
      tabSubmissionsBtn.style.boxShadow = '0 4px 10px rgba(37,99,235,0.2)';
    } else if (activeTab === 'biz-reports' && bizReportsView && tabBizReportsBtn) {
      bizReportsView.style.display = 'block';
      tabBizReportsBtn.style.background = '#065f46';
      tabBizReportsBtn.style.color = '#ffffff';
      tabBizReportsBtn.style.border = 'none';
      tabBizReportsBtn.style.boxShadow = '0 4px 10px rgba(6,95,70,0.25)';
    } else if (activeTab === 'inquiries' && inquiriesView && tabInquiriesBtn) {
      inquiriesView.style.display = 'block';
      tabInquiriesBtn.style.background = 'var(--royal-blue)';
      tabInquiriesBtn.style.color = '#ffffff';
      tabInquiriesBtn.style.border = 'none';
      tabInquiriesBtn.style.boxShadow = '0 4px 10px rgba(37,99,235,0.2)';
    } else if (activeTab === 'students' && studentsView && tabStudentsBtn) {
      studentsView.style.display = 'block';
      tabStudentsBtn.style.background = 'var(--royal-blue)';
      tabStudentsBtn.style.color = '#ffffff';
      tabStudentsBtn.style.border = 'none';
      tabStudentsBtn.style.boxShadow = '0 4px 10px rgba(37,99,235,0.2)';
      const nowTs = Date.now();
      if (nowTs - lastStudentsLoadTs > TAB_CACHE_TTL_MS) {
        lastStudentsLoadTs = nowTs;
        Promise.all([
          loadAdminStudents(),
          loadAdminPortalItems(),
          loadAdminOAuthStatus(),
          loadCohortCodes(),
          loadMasterKeyStatus(),
        ]);
      }
    } else if (activeTab === 'cms' && cmsView && tabCmsBtn) {
      cmsView.style.display = 'block';
      tabCmsBtn.style.background = 'linear-gradient(135deg, #1e3a8a, #d97706)';
      tabCmsBtn.style.color = '#ffffff';
      tabCmsBtn.style.border = 'none';
      tabCmsBtn.style.boxShadow = '0 4px 12px rgba(217,119,6,0.25)';
      const nowTs = Date.now();
      if (nowTs - lastCmsLoadTs > TAB_CACHE_TTL_MS) {
        lastCmsLoadTs = nowTs;
        loadCmsData();
      }
    }
  }

  tabSubmissionsBtn?.addEventListener('click', () => switchMainTab('submissions'));
  tabBizReportsBtn?.addEventListener('click', () => switchMainTab('biz-reports'));
  tabInquiriesBtn?.addEventListener('click', () => switchMainTab('inquiries'));
  tabStudentsBtn?.addEventListener('click', () => switchMainTab('students'));
  tabCmsBtn?.addEventListener('click', () => switchMainTab('cms'));

  // Per-Report PDF Unlock Toggle
  document.querySelectorAll('.toggle-pdf-unlock-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const reportId = btn.getAttribute('data-id');
      const currentlyUnlocked = btn.getAttribute('data-unlocked') === '1';
      const nextState = !currentlyUnlocked;
      try {
        const res = await fetch(`/api/admin/reports/${reportId}/unlock`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ unlocked: nextState })
        });
        if (!res.ok) throw new Error('Update failed');
        btn.setAttribute('data-unlocked', nextState ? '1' : '0');
        btn.style.background = nextState ? '#dcfce7' : '#fef3c7';
        btn.style.color = nextState ? '#166534' : '#92400e';
        btn.style.borderColor = nextState ? '#86efac' : '#fde68a';
        btn.innerHTML = `<i class="fa-solid ${nextState ? 'fa-lock-open' : 'fa-lock'}"></i> ${nextState ? 'PRO Unlocked' : 'Unlock PDF'}`;
        showCmsToast(`Report ${reportId} ${nextState ? 'unlocked for student PDF download' : 'set to Free Preview lock'}!`, 'success');
      } catch (err) {
        showCmsToast('Failed to toggle report unlock state', 'error');
      }
    });
  });

  let cachedAllAccounts = [];

  function renderDirectoryRows(tbody, list, isBizTable) {
    if (!tbody) return;
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="padding:26px; text-align:center; color:#64748b;">No ${isBizTable ? 'business' : 'student'} accounts match your search.</td></tr>`;
      return;
    }
    tbody.innerHTML = '';
    const targetUserSel = document.getElementById('portalItemTargetUser');
    list.forEach(u => {
      const isPro = u.plan_tier === 'pro';
      const col3 = isBizTable
        ? escapeHtml(u.designation || '-')
        : `${escapeHtml(u.student_class || '-')} &middot; <span style="color:#64748b;">${escapeHtml(u.school_name || '-')}</span>`;
      const col4 = isBizTable
        ? `<strong>${escapeHtml(u.company_name || '-')}</strong>`
        : escapeHtml(u.designation || '-');
      const tr = document.createElement('tr');
      tr.style.borderBottom = '1px solid #f1f5f9';
      tr.innerHTML = `
        <td style="padding:11px 16px;">
          <div style="font-weight:800; color:var(--royal-navy);">${escapeHtml(u.name)}</div>
          <div style="font-size:0.77rem; color:#64748b;">${escapeHtml(u.email)}</div>
        </td>
        <td style="padding:11px 16px; font-weight:600; color:#334155;">${escapeHtml(u.phone || '-')}</td>
        <td style="padding:11px 16px; color:#334155;">${col3}</td>
        <td style="padding:11px 16px; color:#334155;">${col4}</td>
        <td style="padding:11px 16px;">
          <div style="font-size:0.8rem; font-weight:600; color:#334155;">${escapeHtml(u.city || '-')}</div>
          ${u.address ? `<div style="font-size:0.74rem; color:#475569; max-width:210px; line-height:1.35;">${escapeHtml(u.address)}</div>` : ''}
          <div style="font-size:0.72rem; color:#64748b;">${escapeHtml(u.auth_provider || 'Email')}</div>
        </td>
        <td style="padding:11px 16px;">
          <span style="font-weight:800; margin-right:6px;">${u.assessments_count || 0}</span>
          <span style="background:${isPro ? '#dcfce7' : '#fef3c7'}; color:${isPro ? '#166534' : '#92400e'}; font-size:0.72rem; font-weight:800; padding:2px 8px; border-radius:999px; text-transform:uppercase;">${isPro ? 'PRO' : 'FREE'}</span>
        </td>
        <td style="padding:11px 16px; text-align:right; white-space:nowrap;">
          <button type="button" class="btn btn-secondary acc-edit-btn" style="padding:5px 9px; font-size:0.74rem; border:1px solid #cbd5e1; color:#334155; margin-right:4px;">
            Edit
          </button>
          <button type="button" class="btn btn-secondary acc-assign-btn" style="padding:5px 9px; font-size:0.74rem; border:1px solid #cbd5e1; color:#334155; margin-right:4px;">
            + Offer
          </button>
          <button type="button" class="btn btn-secondary acc-plan-btn" style="padding:5px 10px; font-size:0.75rem; border:1px solid var(--royal-blue); color:var(--royal-blue);">
            ${isPro ? 'Set FREE' : 'PRO'}
          </button>
        </td>
      `;

      tr.querySelector('.acc-edit-btn').addEventListener('click', async () => {
        const phone = prompt(`Phone / WhatsApp for ${u.name}:`, u.phone || '');
        if (phone === null) return;
        const designation = prompt(`Profession / Role for ${u.name}:`, u.designation || '');
        if (designation === null) return;
        const company = isBizTable ? prompt(`Business / Organization Name for ${u.name}:`, u.company_name || '') : (u.company_name || '');
        if (company === null) return;
        const city = prompt(`City for ${u.name}:`, u.city || '');
        if (city === null) return;
        const address = prompt(`Address for ${u.name}:`, u.address || '');
        if (address === null) return;
        const rUp = await fetch(`/api/admin/students/${u.id}/profile`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ phone, designation, company_name: company, city, address })
        });
        if (rUp.ok) {
          showCmsToast(`Updated details for ${u.name}`, 'success');
          loadAdminStudents();
        }
      });

      tr.querySelector('.acc-assign-btn').addEventListener('click', () => {
        if (document.getElementById('portalItemTargetType')) {
          document.getElementById('portalItemTargetType').value = isBizTable ? 'business' : 'student';
        }
        if (targetUserSel) targetUserSel.value = u.id;
        document.getElementById('portalItemTitle')?.focus();
        showCmsToast(`Selected ${u.name} for custom offer / test / upskill.`, 'success');
      });

      tr.querySelector('.acc-plan-btn').addEventListener('click', async () => {
        const nextPlan = isPro ? 'free' : 'pro';
        const upRes = await fetch(`/api/admin/students/${u.id}/plan`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ plan_tier: nextPlan })
        });
        if (upRes.ok) {
          showCmsToast(`${u.name} updated to ${nextPlan.toUpperCase()} plan!`, 'success');
          loadAdminStudents();
        }
      });

      tbody.appendChild(tr);
    });
  }

  function filterAndRenderDirectories() {
    const stuQuery = (document.getElementById('adminStudentSearchInput')?.value || '').toLowerCase().trim();
    const bizQuery = (document.getElementById('adminBusinessSearchInput')?.value || '').toLowerCase().trim();

    const studentsList = cachedAllAccounts.filter(u => {
      if ((u.account_type || 'student') === 'business') return false;
      if (!stuQuery) return true;
      const hay = `${u.name} ${u.email} ${u.phone} ${u.student_class} ${u.school_name} ${u.designation} ${u.city} ${u.address}`.toLowerCase();
      return hay.includes(stuQuery);
    });

    const businessList = cachedAllAccounts.filter(u => {
      if ((u.account_type || 'student') !== 'business') return false;
      if (!bizQuery) return true;
      const hay = `${u.name} ${u.email} ${u.phone} ${u.designation} ${u.company_name} ${u.city} ${u.address}`.toLowerCase();
      return hay.includes(bizQuery);
    });

    renderDirectoryRows(document.getElementById('adminStudentsOnlyTbody'), studentsList, false);
    renderDirectoryRows(document.getElementById('adminBusinessOnlyTbody'), businessList, true);
  }

  async function loadAdminStudents() {
    const stuTbody = document.getElementById('adminStudentsOnlyTbody');
    const bizTbody = document.getElementById('adminBusinessOnlyTbody');
    const targetUserSel = document.getElementById('portalItemTargetUser');
    if (!stuTbody && !bizTbody) return;
    try {
      const res = await fetch('/api/admin/students');
      if (!res.ok) throw new Error('Failed');
      const data = await res.json();
      cachedAllAccounts = data.students || [];
      const stuCount = cachedAllAccounts.filter(u => (u.account_type || 'student') !== 'business').length;
      const bizCount = cachedAllAccounts.filter(u => (u.account_type || 'student') === 'business').length;

      const sb = document.getElementById('adminStudentsCountBadge');
      const bb = document.getElementById('adminBusinessCountBadge');
      if (sb) sb.textContent = `Students: ${stuCount}`;
      if (bb) bb.textContent = `Business: ${bizCount}`;

      if (targetUserSel) {
        const prev = targetUserSel.value;
        targetUserSel.innerHTML = '<option value="">All Users in Selected Portal</option>';
        cachedAllAccounts.forEach(u => {
          const opt = document.createElement('option');
          opt.value = u.id;
          opt.textContent = `[${(u.account_type || 'student').toUpperCase()}] ${u.name} (${u.email})`;
          targetUserSel.appendChild(opt);
        });
        if (prev) targetUserSel.value = prev;
      }

      filterAndRenderDirectories();
    } catch (_) {
      if (stuTbody) stuTbody.innerHTML = '<tr><td colspan="7" style="padding:24px; text-align:center; color:#b91c1c;">Could not load student accounts.</td></tr>';
      if (bizTbody) bizTbody.innerHTML = '<tr><td colspan="7" style="padding:24px; text-align:center; color:#b91c1c;">Could not load business accounts.</td></tr>';
    }
  }

  document.getElementById('adminStudentSearchInput')?.addEventListener('input', filterAndRenderDirectories);
  document.getElementById('adminBusinessSearchInput')?.addEventListener('input', filterAndRenderDirectories);
  document.getElementById('refreshStudentsListBtn')?.addEventListener('click', () => {
    loadAdminStudents();
    loadAdminPortalItems();
    loadAdminOAuthStatus();
    loadCohortCodes();
    loadMasterKeyStatus();
  });

  async function loadAdminPortalItems() {
    const listEl = document.getElementById('adminPortalItemsList');
    if (!listEl) return;
    try {
      const res = await fetch('/api/admin/portal-items');
      const data = await res.json();
      const items = data.items || [];
      if (!items.length) {
        listEl.innerHTML = '<div style="font-size:0.82rem; color:#64748b;">No custom offers, extra tests, or upskill modules published yet.</div>';
        return;
      }
      listEl.innerHTML = '';
      items.forEach(item => {
        const row = document.createElement('div');
        row.style.cssText = 'display:flex; justify-content:space-between; align-items:center; gap:10px; padding:10px 12px; border:1px solid #e2e8f0; border-radius:8px; background:#f8fafc; flex-wrap:wrap;';
        const targetLabel = item.target_user_id ? `User: ${item.target_user_id}` : `All ${item.target_type}`;
        row.innerHTML = `
          <div>
            <span style="font-size:0.72rem; font-weight:800; background:#dbeafe; color:#1e40af; padding:2px 8px; border-radius:999px; text-transform:uppercase; margin-right:6px;">${escapeHtml(item.item_kind)}</span>
            <strong style="color:var(--royal-navy);">${escapeHtml(item.title)}</strong>
            <span style="font-size:0.78rem; color:#64748b; margin-left:6px;">(${escapeHtml(targetLabel)})</span>
          </div>
          <button type="button" class="del-portal-item-btn" style="background:#fee2e2; color:#b91c1c; border:none; border-radius:6px; padding:5px 10px; font-size:0.76rem; font-weight:700; cursor:pointer;">Delete</button>
        `;
        row.querySelector('.del-portal-item-btn').addEventListener('click', async () => {
          const dRes = await fetch(`/api/admin/portal-items/${item.id}`, { method: 'DELETE' });
          if (dRes.ok) {
            showCmsToast('Portal item removed', 'success');
            loadAdminPortalItems();
          }
        });
        listEl.appendChild(row);
      });
    } catch (_) {}
  }

  document.getElementById('createPortalItemBtn')?.addEventListener('click', async () => {
    const title = (document.getElementById('portalItemTitle')?.value || '').trim();
    if (!title) {
      showCmsToast('Enter a title for the offer / test / upskill item.', 'error');
      return;
    }
    const payload = {
      target_type: document.getElementById('portalItemTargetType')?.value || 'student',
      target_user_id: document.getElementById('portalItemTargetUser')?.value || '',
      item_kind: document.getElementById('portalItemKind')?.value || 'offer',
      badge_text: document.getElementById('portalItemBadge')?.value || '',
      title,
      original_price: document.getElementById('portalItemOrigPrice')?.value || '',
      discounted_price: document.getElementById('portalItemDiscPrice')?.value || '',
      cta_url: document.getElementById('portalItemCtaUrl')?.value || '',
      cta_label: document.getElementById('portalItemCtaLabel')?.value || '',
      description: document.getElementById('portalItemDesc')?.value || '',
    };
    const res = await fetch('/api/admin/portal-items', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (res.ok) {
      showCmsToast(data.message || 'Published to portal!', 'success');
      ['portalItemTitle', 'portalItemBadge', 'portalItemOrigPrice', 'portalItemDiscPrice', 'portalItemCtaUrl', 'portalItemCtaLabel', 'portalItemDesc'].forEach(id => {
        if (document.getElementById(id)) document.getElementById(id).value = '';
      });
      loadAdminPortalItems();
    } else {
      showCmsToast(data.detail || 'Could not publish portal item', 'error');
    }
  });

  async function loadAdminOAuthStatus() {
    const pill = document.getElementById('oauthStatusPill');
    const cbEl = document.getElementById('oauthCallbackPreview');
    if (!pill) return;
    try {
      const res = await fetch('/api/admin/oauth-config');
      const data = await res.json();
      if (cbEl && data.callback_url) cbEl.textContent = data.callback_url;
      if (data.configured) {
        pill.style.background = '#dcfce7';
        pill.style.color = '#166534';
        pill.textContent = `ACTIVE (${data.client_id_preview})`;
      } else {
        pill.style.background = '#fef3c7';
        pill.style.color = '#92400e';
        pill.textContent = 'Not Configured';
      }
    } catch (_) {}
  }

  document.getElementById('saveOAuthConfigBtn')?.addEventListener('click', async () => {
    const cid = (document.getElementById('adminGoogleClientId')?.value || '').trim();
    const csec = (document.getElementById('adminGoogleClientSecret')?.value || '').trim();
    const res = await fetch('/api/admin/oauth-config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ client_id: cid, client_secret: csec }),
    });
    const data = await res.json();
    if (res.ok) {
      showCmsToast(data.message || 'Google OAuth saved!', 'success');
      loadAdminOAuthStatus();
    } else {
      showCmsToast(data.detail || 'Save failed', 'error');
    }
  });

  document.getElementById('adminRestoreBackupInput')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const json = JSON.parse(text);
      const res = await fetch('/api/admin/system/restore', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(json),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Restore failed');
      showCmsToast('Full portal backup restored! Reloading...', 'success');
      setTimeout(() => window.location.reload(), 900);
    } catch (err) {
      showCmsToast(err.message || 'Invalid backup JSON file', 'error');
    }
  });

  async function loadMasterKeyStatus() {
    const pill = document.getElementById('masterKeyStatusPill');
    if (!pill) return;
    try {
      const res = await fetch('/api/admin/master-key');
      if (!res.ok) throw new Error('Failed');
      const data = await res.json();
      if (data.configured) {
        pill.style.background = '#dcfce7';
        pill.style.color = '#166534';
        pill.textContent = `ACTIVE (${(data.source || 'admin').toUpperCase()})`;
      } else {
        pill.style.background = '#fef3c7';
        pill.style.color = '#92400e';
        pill.textContent = 'NOT SET';
      }
    } catch (_) {
      pill.textContent = 'Unavailable';
    }
  }

  document.getElementById('saveMasterKeyBtn')?.addEventListener('click', async () => {
    const inp = document.getElementById('newMasterKeyInput');
    const val = (inp?.value || '').trim();
    if (val.length < 8) {
      showCmsToast('Master Key must be at least 8 characters.', 'error');
      return;
    }
    const res = await fetch('/api/admin/master-key', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ master_key: val })
    });
    const data = await res.json();
    if (res.ok) {
      if (inp) inp.value = '';
      showCmsToast('Master Account Key saved cleanly!', 'success');
      loadMasterKeyStatus();
    } else {
      showCmsToast(data.detail || 'Could not save Master Key', 'error');
    }
  });

  document.getElementById('clearMasterKeyBtn')?.addEventListener('click', async () => {
    const res = await fetch('/api/admin/master-key', { method: 'DELETE' });
    if (res.ok) {
      showCmsToast('Admin-saved Master Key cleared.', 'success');
      loadMasterKeyStatus();
    }
  });

  async function loadCohortCodes() {
    const container = document.getElementById('adminCohortCodesList');
    if (!container) return;
    try {
      const res = await fetch('/api/admin/cohort-codes');
      if (!res.ok) throw new Error('Failed');
      const data = await res.json();
      const codes = data.codes || [];
      if (!codes.length) {
        container.innerHTML = '<div style="font-size:0.84rem; color:#64748b; padding:12px; background:#f8fafc; border-radius:8px;">No institutional access codes issued yet. Create one above for schools or workshops.</div>';
        return;
      }
      container.innerHTML = '';
      codes.forEach(item => {
        const row = document.createElement('div');
        row.style.cssText = 'display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:10px 14px;';
        row.innerHTML = `
          <div>
            <span style="font-family:monospace; font-weight:800; font-size:0.95rem; background:#eff6ff; color:#1d4ed8; padding:3px 9px; border-radius:6px; border:1px solid #bfdbfe;">${escapeHtml(item.code)}</span>
            <strong style="margin-left:10px; color:var(--royal-navy); font-size:0.88rem;">${escapeHtml(item.institution_name)}</strong>
          </div>
          <div style="display:flex; align-items:center; gap:12px;">
            <span style="font-size:0.8rem; font-weight:700; color:#475569;">Used: ${item.used_count || 0} / ${item.max_uses || 100}</span>
            <button type="button" class="btn btn-secondary delete-cohort-btn" style="padding:5px 10px; font-size:0.76rem; color:#b91c1c; border-color:#fecaca;">Delete</button>
          </div>
        `;
        row.querySelector('.delete-cohort-btn')?.addEventListener('click', async () => {
          const delRes = await fetch(`/api/admin/cohort-codes/${encodeURIComponent(item.code)}`, { method: 'DELETE' });
          if (delRes.ok) {
            showCmsToast(`Deleted cohort code ${item.code}`, 'success');
            loadCohortCodes();
          }
        });
        container.appendChild(row);
      });
    } catch (_) {
      container.innerHTML = '<div style="color:#b91c1c; font-size:0.82rem;">Failed to load cohort codes.</div>';
    }
  }

  document.getElementById('createCohortCodeBtn')?.addEventListener('click', async () => {
    const code = (document.getElementById('newCohortCodeInput')?.value || '').trim();
    const institution_name = (document.getElementById('newCohortInstitutionInput')?.value || '').trim();
    const max_uses = parseInt(document.getElementById('newCohortMaxUsesInput')?.value || '100', 10);
    if (!code || !institution_name) {
      showCmsToast('Enter both Cohort Code and School/Institution Name', 'error');
      return;
    }
    const res = await fetch('/api/admin/cohort-codes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code, institution_name, max_uses })
    });
    const data = await res.json();
    if (res.ok) {
      document.getElementById('newCohortCodeInput').value = '';
      document.getElementById('newCohortInstitutionInput').value = '';
      showCmsToast(`Created access code ${data.cohort?.code}`, 'success');
      loadCohortCodes();
    } else {
      showCmsToast(data.detail || 'Could not create cohort code', 'error');
    }
  });

  // CMS Sub-Tabs Navigation
  const subNavBtns = document.querySelectorAll('.cms-nav-btn');
  const subPanels = document.querySelectorAll('.cms-panel');

  subNavBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      subNavBtns.forEach(b => b.classList.remove('active'));
      subPanels.forEach(p => p.style.display = 'none');

      btn.classList.add('active');
      const targetId = btn.getAttribute('data-target');
      const targetPanel = document.getElementById(targetId);
      if (targetPanel) targetPanel.style.display = 'block';

      if (targetId === 'panelMedia') {
        loadAdminVideos();
        loadAdminPhotos();
      }
    });
  });

  // Upload Image Helper (for Photos, Leader Logos, Course Covers & Event Posters)
  async function uploadImageAsset(file) {
    if (!file) return null;
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch('/api/admin/upload-image', {
      method: 'POST',
      body: formData
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Image upload failed');
    return data.url;
  }

  // State Store
  let currentCms = null;
  let draggedItem = null;

  // Toast Notification Helper
  window.showCmsToast = function(message, type = 'success') {
    let container = document.getElementById('cmsToastContainer');
    if (!container) {
      container = document.createElement('div');
      container.id = 'cmsToastContainer';
      container.style.cssText = 'position:fixed; bottom:24px; right:24px; z-index:99999; display:flex; flex-direction:column; gap:10px;';
      document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    const isSuccess = type === 'success';
    toast.style.cssText = `
      background: ${isSuccess ? '#0f172a' : '#991b1b'};
      color: #ffffff;
      padding: 12px 20px;
      border-radius: 8px;
      box-shadow: 0 10px 25px rgba(0,0,0,0.2);
      font-size: 0.88rem;
      font-weight: 700;
      display: flex;
      align-items: center;
      gap: 10px;
      border-left: 4px solid ${isSuccess ? '#10b981' : '#f87171'};
      animation: fadeInSlide 0.3s cubic-bezier(0.16, 1, 0.3, 1);
    `;
    toast.innerHTML = `
      <i class="fa-solid ${isSuccess ? 'fa-circle-check' : 'fa-circle-exclamation'}" style="color:${isSuccess ? '#34d399' : '#fca5a5'}; font-size:1.1rem;"></i>
      <span>${message}</span>
    `;
    container.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(10px)';
      toast.style.transition = 'all 0.3s ease';
      setTimeout(() => toast.remove(), 300);
    }, 4000);
  };

  // 1. Fetch & Hydrate All CMS Data (in parallel for sub-second tab opens)
  async function loadCmsData() {
    try {
      const [res] = await Promise.all([
        fetch('/api/admin/cms'),
        loadAdminVideos(),
        loadAdminPhotos(),
        loadAdminQuestionBank(),
      ]);
      if (!res.ok) throw new Error('Failed to load CMS data');
      currentCms = await res.json();
      hydrateBrand(currentCms.brand || {});
      hydrateLayoutSections(currentCms.homepage_sections || []);
      hydrateAnnouncement(currentCms.announcement || {});
      hydrateHero(currentCms.hero || {});
      hydrateBio(currentCms.bio || {});
      hydrateHomePage(currentCms.home_page || {});
      hydratePrograms(currentCms.programs || []);
      hydratePhilosophy(currentCms.philosophy || {});
      hydrateAbout(currentCms.about_page || {});
      hydrateServices(currentCms.services_page || {});
      hydrateAssessment(currentCms.assessment_section || {});
      hydrateTestsConfig(currentCms.tests_config || {});
      hydrateMedia(currentCms.videos_page || {}, currentCms.gallery_page || {});
      hydrateContact(currentCms.contact || {});
      hydrateFooter(currentCms.footer || {});
      hydrateTrustedLeaders(currentCms.trusted_leaders || {});
      hydrateEventPopup(currentCms.event_popup || {});
    } catch (err) {
      lastCmsLoadTs = 0;
      console.error(err);
      showCmsToast('Could not load website CMS settings', 'error');
    }
  }

  // 0. Brand Identity (Logo, Name, Tagline & Single Qualification)
  function hydrateBrand(data) {
    setVal('brandLogoUrl', data.logo_url || '/static/img/logo.png');
    if (document.getElementById('brandLogoPreview') && (data.logo_url || '/static/img/logo.png')) {
      document.getElementById('brandLogoPreview').src = data.logo_url || '/static/img/logo.png';
    }
    setVal('brandInstitutionName', data.institution_name || 'Dodia Academy');
    setVal('brandDisplayName', data.display_name || 'Mr. Tushar Dodia');
    setVal('brandNavbarTitle', data.navbar_brand_title || 'TUSHAR DODIA');
    setVal('brandNavbarTagline', data.navbar_tagline || 'STRATEGIST · MENTOR · EDUCATIONIST');
    setVal('brandTagline', data.tagline || 'Modern Strategy. Ancient Wisdom.');
    setVal('brandSingleQual', data.single_qualification || 'CFA (USA)');
    if (document.getElementById('brandShowQual')) {
      document.getElementById('brandShowQual').checked = data.show_qualification !== false;
    }
  }

  wirePhotoInput('brandLogoUrl', 'brandLogoUpload', 'brandLogoPreview', 'Institution Logo');
  document.getElementById('saveBrandBtn')?.addEventListener('click', async () => {
    const payload = {
      logo_url: getVal('brandLogoUrl', '/static/img/logo.png'),
      institution_name: getVal('brandInstitutionName', 'Dodia Academy'),
      display_name: getVal('brandDisplayName', 'Mr. Tushar Dodia'),
      navbar_brand_title: getVal('brandNavbarTitle', 'TUSHAR DODIA'),
      navbar_tagline: getVal('brandNavbarTagline', 'STRATEGIST · MENTOR · EDUCATIONIST'),
      tagline: getVal('brandTagline', 'Modern Strategy. Ancient Wisdom.'),
      single_qualification: getVal('brandSingleQual'),
      show_qualification: document.getElementById('brandShowQual')?.checked ?? true,
    };
    try {
      const res = await fetch('/api/admin/cms/section/brand', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Save failed');
      currentCms.brand = payload;
      showCmsToast('Brand Logo, Tagline & Single Qualification saved live!', 'success');
    } catch (_) {
      showCmsToast('Failed to save Brand Identity settings', 'error');
    }
  });

  // 2. Drag & Drop Section Reordering
  function hydrateLayoutSections(sections) {
    const list = document.getElementById('cmsSectionsList');
    if (!list) return;
    list.innerHTML = '';

    // Sort by order_index
    const sorted = [...sections].sort((a, b) => (a.order_index || 0) - (b.order_index || 0));

    sorted.forEach((sec, idx) => {
      const card = document.createElement('div');
      card.className = 'cms-section-card';
      card.setAttribute('draggable', 'true');
      card.setAttribute('data-id', sec.id);
      card.setAttribute('data-index', idx);
      card.style.cssText = `
        background: #ffffff;
        border: 1px solid var(--border-light);
        border-radius: 10px;
        padding: 14px 18px;
        margin-bottom: 10px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 14px;
        cursor: grab;
        transition: transform 0.15s ease, box-shadow 0.15s ease;
      `;

      card.innerHTML = `
        <div style="display:flex; align-items:center; gap:14px; flex:1;">
          <div class="drag-handle" style="color:#94a3b8; font-size:1.1rem; cursor:grab;" title="Drag to reorder">
            <i class="fa-solid fa-grip-vertical"></i>
          </div>
          <div style="width:32px; height:32px; border-radius:6px; background:#f1f5f9; display:flex; align-items:center; justify-content:center; color:var(--royal-blue); font-weight:800; font-size:0.85rem;">
            ${idx + 1}
          </div>
          <div>
            <div style="font-weight:800; color:var(--royal-navy); font-size:0.95rem;">${sec.name}</div>
            <div style="font-size:0.78rem; color:#64748b;">${sec.desc || 'Homepage Block'}</div>
          </div>
        </div>

        <div style="display:flex; align-items:center; gap:12px;">
          <!-- Move Up / Down Buttons for quick accessible clicks -->
          <div style="display:flex; gap:4px;">
            <button type="button" class="btn-move-up" style="background:#f1f5f9; border:none; border-radius:4px; padding:4px 8px; cursor:pointer;" title="Move Up">
              <i class="fa-solid fa-arrow-up" style="font-size:0.75rem; color:#475569;"></i>
            </button>
            <button type="button" class="btn-move-down" style="background:#f1f5f9; border:none; border-radius:4px; padding:4px 8px; cursor:pointer;" title="Move Down">
              <i class="fa-solid fa-arrow-down" style="font-size:0.75rem; color:#475569;"></i>
            </button>
          </div>

          <!-- Visibility Toggle -->
          <label style="display:flex; align-items:center; gap:6px; cursor:pointer; font-size:0.82rem; font-weight:700; color:${sec.is_visible ? '#15803d' : '#94a3b8'};">
            <input type="checkbox" class="sec-vis-toggle" ${sec.is_visible ? 'checked' : ''} style="width:16px; height:16px; accent-color:var(--royal-blue); cursor:pointer;">
            <span>${sec.is_visible ? 'Visible' : 'Hidden'}</span>
          </label>
        </div>
      `;

      // Drag Events
      card.addEventListener('dragstart', (e) => {
        draggedItem = card;
        card.style.opacity = '0.4';
        card.style.transform = 'scale(0.98)';
        e.dataTransfer.effectAllowed = 'move';
      });

      card.addEventListener('dragend', () => {
        card.style.opacity = '1';
        card.style.transform = '';
        draggedItem = null;
        updateSectionOrderIndices();
      });

      card.addEventListener('dragover', (e) => {
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        const rect = card.getBoundingClientRect();
        const midY = rect.top + rect.height / 2;
        if (e.clientY < midY) {
          list.insertBefore(draggedItem, card);
        } else {
          list.insertBefore(draggedItem, card.nextSibling);
        }
      });

      // Up/Down button events
      card.querySelector('.btn-move-up').addEventListener('click', (e) => {
        e.stopPropagation();
        const prev = card.previousElementSibling;
        if (prev) {
          list.insertBefore(card, prev);
          updateSectionOrderIndices();
        }
      });

      card.querySelector('.btn-move-down').addEventListener('click', (e) => {
        e.stopPropagation();
        const next = card.nextElementSibling;
        if (next) {
          list.insertBefore(next, card);
          updateSectionOrderIndices();
        }
      });

      // Visibility toggle event
      const visToggle = card.querySelector('.sec-vis-toggle');
      visToggle.addEventListener('change', () => {
        const span = visToggle.nextElementSibling;
        span.textContent = visToggle.checked ? 'Visible' : 'Hidden';
        span.parentElement.style.color = visToggle.checked ? '#15803d' : '#94a3b8';
      });

      list.appendChild(card);
    });
  }

  function updateSectionOrderIndices() {
    const list = document.getElementById('cmsSectionsList');
    if (!list) return;
    const cards = list.querySelectorAll('.cms-section-card');
    cards.forEach((c, idx) => {
      const numBox = c.querySelector('div[style*="border-radius:6px"]');
      if (numBox) numBox.textContent = idx + 1;
      c.setAttribute('data-index', idx);
    });
  }

  // Save Layout Reorder Button
  document.getElementById('saveLayoutOrderBtn')?.addEventListener('click', async () => {
    const list = document.getElementById('cmsSectionsList');
    if (!list) return;
    const cards = list.querySelectorAll('.cms-section-card');

    const updatedSections = [];
    cards.forEach((c, idx) => {
      const id = c.getAttribute('data-id');
      const isVisible = c.querySelector('.sec-vis-toggle').checked;
      const original = (currentCms.homepage_sections || []).find(s => s.id === id) || {};
      updatedSections.push({
        id: id,
        name: original.name || id,
        desc: original.desc || '',
        is_visible: isVisible,
        order_index: idx + 1
      });
    });

    try {
      const res = await fetch('/api/admin/cms/sections/reorder', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updatedSections)
      });
      if (!res.ok) throw new Error('Save failed');
      currentCms.homepage_sections = updatedSections;
      showCmsToast('Homepage layout order saved & published live!', 'success');
    } catch (err) {
      showCmsToast('Failed to save layout order', 'error');
    }
  });

  // 3. Announcement Banner Editor & Live Preview
  function hydrateAnnouncement(data) {
    const toggle = document.getElementById('announcementEnabled');
    const badge = document.getElementById('announcementBadge');
    const msg = document.getElementById('announcementMessage');
    const linkText = document.getElementById('announcementLinkText');
    const linkUrl = document.getElementById('announcementLinkUrl');
    const theme = document.getElementById('announcementTheme');

    if (toggle) toggle.checked = !!data.enabled;
    if (badge) badge.value = data.badge || '';
    if (msg) msg.value = data.message || '';
    if (linkText) linkText.value = data.link_text || '';
    if (linkUrl) linkUrl.value = data.link_url || '';
    if (theme) theme.value = data.theme || 'saffron';

    updateAnnouncementLivePreview();
  }

  function updateAnnouncementLivePreview() {
    const preview = document.getElementById('announcementLivePreview');
    const toggle = document.getElementById('announcementEnabled');
    const badge = document.getElementById('announcementBadge');
    const msg = document.getElementById('announcementMessage');
    const linkText = document.getElementById('announcementLinkText');
    const theme = document.getElementById('announcementTheme');

    if (!preview) return;

    if (!toggle || !toggle.checked) {
      preview.style.display = 'none';
      return;
    }

    preview.style.display = 'block';

    const themeColors = {
      saffron: { bg: 'linear-gradient(90deg, #d97706 0%, #b45309 100%)', text: '#ffffff', badgeBg: 'rgba(255,255,255,0.25)' },
      royal: { bg: 'linear-gradient(90deg, #1e3a8a 0%, #1e40af 100%)', text: '#ffffff', badgeBg: 'rgba(255,255,255,0.2)' },
      gold: { bg: 'linear-gradient(90deg, #fef08a 0%, #fde047 100%)', text: '#854d0e', badgeBg: '#ca8a04' }
    };

    const cur = themeColors[theme?.value || 'saffron'] || themeColors.saffron;
    preview.style.background = cur.bg;
    preview.style.color = cur.text;

    preview.innerHTML = `
      <div style="display:flex; align-items:center; justify-content:center; gap:12px; flex-wrap:wrap; font-size:0.85rem; padding:8px 16px;">
        ${badge?.value ? `<span style="background:${cur.badgeBg}; padding:2px 8px; border-radius:999px; font-weight:800; font-size:0.75rem; text-transform:uppercase;">${badge.value}</span>` : ''}
        <span style="font-weight:600;">${msg?.value || 'Enter banner text...'}</span>
        ${linkText?.value ? `<span style="text-decoration:underline; font-weight:700;">${linkText.value} &rarr;</span>` : ''}
      </div>
    `;
  }

  ['announcementEnabled', 'announcementBadge', 'announcementMessage', 'announcementLinkText', 'announcementTheme'].forEach(id => {
    document.getElementById(id)?.addEventListener('input', updateAnnouncementLivePreview);
    document.getElementById(id)?.addEventListener('change', updateAnnouncementLivePreview);
  });

  document.getElementById('saveAnnouncementBtn')?.addEventListener('click', async () => {
    const payload = {
      enabled: document.getElementById('announcementEnabled')?.checked || false,
      badge: document.getElementById('announcementBadge')?.value || '',
      message: document.getElementById('announcementMessage')?.value || '',
      link_text: document.getElementById('announcementLinkText')?.value || '',
      link_url: document.getElementById('announcementLinkUrl')?.value || '',
      theme: document.getElementById('announcementTheme')?.value || 'saffron'
    };

    try {
      const res = await fetch('/api/admin/cms/section/announcement', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error('Save failed');
      showCmsToast('Top Announcement Banner updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to update announcement banner', 'error');
    }
  });

  // 4. Complete Home Page Editor (Hero, Quote Strip, Bio Spotlight, Mosaic & Bottom CTA)
  function setVal(id, val) {
    const el = document.getElementById(id);
    if (el) el.value = val ?? '';
  }

  function getVal(id, fallback = '') {
    return document.getElementById(id)?.value ?? fallback;
  }

  function hydrateHero(data) {
    setVal('heroTitle', data.title);
    setVal('heroSubtitle', data.subtitle);
    setVal('heroPrimaryCtaLabel', data.primary_cta_label);
    setVal('heroPrimaryCtaLink', data.primary_cta_link);
    setVal('heroSecondaryCtaLabel', data.secondary_cta_label);
    setVal('heroSecondaryCtaLink', data.secondary_cta_link);
    setVal('heroTagline', data.tagline_credentials);
    setVal('heroCred1', data.cred_1);
    setVal('heroCred2', data.cred_2);
    setVal('heroCred3', data.cred_3);
    setVal('heroStatLearners', data.stat_learners);
    setVal('heroStatLearnersLabel', data.stat_learners_label);
    setVal('heroStatDirectorBadge', data.stat_director_badge);
    setVal('heroStatDin', data.stat_director_din);
    const photoUrl = data.photo_url || '/static/img/tushar_dodia/hero_portrait.jpg';
    setVal('heroPhotoUrl', photoUrl);
    const preview = document.getElementById('heroPhotoPreview');
    if (preview) preview.src = photoUrl;
  }

  function hydrateBio(data) {
    setVal('bioHeading', data.heading);
    setVal('bioQuote', data.quote);
    setVal('bioP1', data.summary_p1);
    setVal('bioP2', data.summary_p2);
    const photoUrl = data.photo_url || '/static/img/tushar_dodia/profile_slide2.jpg';
    setVal('bioPhotoUrl', photoUrl);
    const preview = document.getElementById('bioPhotoPreview');
    if (preview) preview.src = photoUrl;
    setVal('bioBadge', data.badge);
    setVal('bioOverlayTitle', data.overlay_title);
    setVal('bioOverlaySub', data.overlay_sub);
    setVal('bioCard1Title', data.card1_title);
    setVal('bioCard1Desc', data.card1_desc);
    setVal('bioCard2Title', data.card2_title);
    setVal('bioCard2Desc', data.card2_desc);
    setVal('bioCtaPrimaryLabel', data.cta_primary_label);
    setVal('bioCtaSecondaryLabel', data.cta_secondary_label);
  }

  let mosaicCardsState = [];

  function renderMosaicEditor(cards) {
    const container = document.getElementById('homeMosaicEditorList');
    if (!container) return;
    container.innerHTML = '';
    mosaicCardsState = (cards || []).map(c => ({ ...c }));

    mosaicCardsState.forEach((card, idx) => {
      const box = document.createElement('div');
      box.className = 'mosaic-edit-card';
      box.style.cssText = 'background:#ffffff; border:1px solid #cbd5e1; border-radius:8px; padding:12px;';

      const header = document.createElement('div');
      header.style.cssText = 'display:flex; align-items:center; gap:10px; margin-bottom:8px;';
      const thumb = document.createElement('img');
      thumb.src = card.image_url || '/static/img/tushar_dodia/profile_slide1.jpg';
      thumb.alt = `Card ${idx + 1}`;
      thumb.style.cssText = 'width:46px; height:46px; border-radius:6px; object-fit:cover; border:1px solid #cbd5e1;';
      const title = document.createElement('div');
      title.style.cssText = 'font-weight:800; font-size:0.8rem; color:var(--royal-navy);';
      title.textContent = `Showcase Card #${idx + 1}`;
      header.append(thumb, title);

      const tagInput = document.createElement('input');
      tagInput.type = 'text';
      tagInput.className = 'form-input mosaic-tag-in';
      tagInput.placeholder = 'Tag (e.g. Corporate Banking)';
      tagInput.value = card.tag || '';
      tagInput.style.cssText = 'font-size:0.8rem; margin-bottom:6px;';

      const capInput = document.createElement('input');
      capInput.type = 'text';
      capInput.className = 'form-input mosaic-cap-in';
      capInput.placeholder = 'Caption';
      capInput.value = card.caption || '';
      capInput.style.cssText = 'font-size:0.8rem; margin-bottom:6px;';

      const imgInput = document.createElement('input');
      imgInput.type = 'text';
      imgInput.className = 'form-input mosaic-img-in';
      imgInput.placeholder = 'Photo URL';
      imgInput.value = card.image_url || '';
      imgInput.style.cssText = 'font-size:0.78rem; margin-bottom:6px;';
      imgInput.addEventListener('input', () => { thumb.src = imgInput.value || '/static/img/tushar_dodia/profile_slide1.jpg'; });

      const fileIn = document.createElement('input');
      fileIn.type = 'file';
      fileIn.accept = 'image/*';
      fileIn.style.cssText = 'font-size:0.74rem;';
      fileIn.addEventListener('change', async () => {
        const f = fileIn.files?.[0];
        if (!f) return;
        try {
          const url = await uploadImageAsset(f);
          if (url) {
            imgInput.value = url;
            thumb.src = url;
            showCmsToast(`Card #${idx + 1} photo uploaded!`, 'success');
          }
        } catch (err) {
          showCmsToast(err.message || 'Upload failed', 'error');
        }
      });

      box.append(header, tagInput, capInput, imgInput, fileIn);
      container.appendChild(box);
    });
  }

  function hydrateHomePage(data) {
    setVal('homeQuoteText', data.quote_strip_text);
    setVal('homeQuoteAuthor', data.quote_strip_author);
    setVal('homeQuoteAvatar', data.quote_strip_avatar);
    setVal('homeWisdomHeading', data.wisdom_heading);
    setVal('homeWisdomSubtitle', data.wisdom_subtitle);
    setVal('homeDiagBadge', data.diagnosis_badge);
    setVal('homeDiagHeading', data.diagnosis_heading);
    setVal('homeDiagDesc', data.diagnosis_desc);
    setVal('homeDiagCtaLabel', data.diagnosis_cta_label);
    setVal('homeProgramsHeading', data.programs_heading);
    setVal('homeProgramsSubtitle', data.programs_subtitle);
    setVal('homeVideoCtaLabel', data.video_cta_label);
    setVal('homeFinalCtaHeading', data.final_cta_heading);
    setVal('homeFinalCtaDesc', data.final_cta_desc);
    setVal('homeFinalCtaPrimaryLabel', data.final_cta_primary_label);
    setVal('homeFinalCtaPrimaryLink', data.final_cta_primary_link);
    setVal('homeFinalCtaSecondaryLabel', data.final_cta_secondary_label);
    setVal('homeFinalCtaSecondaryLink', data.final_cta_secondary_link);
    renderMosaicEditor(data.mosaic_cards || []);
  }

  function wirePhotoInput(urlId, fileId, previewId, label) {
    const urlEl = document.getElementById(urlId);
    const fileEl = document.getElementById(fileId);
    const prevEl = document.getElementById(previewId);
    urlEl?.addEventListener('input', () => {
      if (prevEl && urlEl.value) prevEl.src = urlEl.value;
    });
    fileEl?.addEventListener('change', async () => {
      const f = fileEl.files?.[0];
      if (!f) return;
      try {
        const url = await uploadImageAsset(f);
        if (url && urlEl) {
          urlEl.value = url;
          if (prevEl) prevEl.src = url;
          showCmsToast(`${label} uploaded! Click Save & Publish to apply.`, 'success');
        }
      } catch (err) {
        showCmsToast(err.message || 'Image upload failed', 'error');
      }
    });
  }

  wirePhotoInput('heroPhotoUrl', 'heroPhotoUpload', 'heroPhotoPreview', 'Hero portrait');
  wirePhotoInput('bioPhotoUrl', 'bioPhotoUpload', 'bioPhotoPreview', 'Spotlight photo');

  document.getElementById('saveHeroBtn')?.addEventListener('click', async () => {
    const heroPayload = {
      title: getVal('heroTitle'),
      subtitle: getVal('heroSubtitle'),
      primary_cta_label: getVal('heroPrimaryCtaLabel'),
      primary_cta_link: getVal('heroPrimaryCtaLink'),
      secondary_cta_label: getVal('heroSecondaryCtaLabel'),
      secondary_cta_link: getVal('heroSecondaryCtaLink'),
      tagline_credentials: getVal('heroTagline'),
      cred_1: getVal('heroCred1'),
      cred_2: getVal('heroCred2'),
      cred_3: getVal('heroCred3'),
      stat_learners: getVal('heroStatLearners'),
      stat_learners_label: getVal('heroStatLearnersLabel', 'Learners & Video Viewers'),
      stat_director_badge: getVal('heroStatDirectorBadge', 'MCA Registered'),
      stat_director_din: getVal('heroStatDin'),
      photo_url: getVal('heroPhotoUrl', '/static/img/tushar_dodia/hero_portrait.jpg')
    };

    const bioPayload = {
      heading: getVal('bioHeading'),
      quote: getVal('bioQuote'),
      summary_p1: getVal('bioP1'),
      summary_p2: getVal('bioP2'),
      photo_url: getVal('bioPhotoUrl', '/static/img/tushar_dodia/profile_slide2.jpg'),
      badge: getVal('bioBadge'),
      overlay_title: getVal('bioOverlayTitle'),
      overlay_sub: getVal('bioOverlaySub'),
      card1_title: getVal('bioCard1Title'),
      card1_desc: getVal('bioCard1Desc'),
      card2_title: getVal('bioCard2Title'),
      card2_desc: getVal('bioCard2Desc'),
      cta_primary_label: getVal('bioCtaPrimaryLabel'),
      cta_primary_link: currentCms?.bio?.cta_primary_link || '/about',
      cta_secondary_label: getVal('bioCtaSecondaryLabel')
    };

    const mosaicCards = [];
    document.querySelectorAll('#homeMosaicEditorList .mosaic-edit-card').forEach(box => {
      mosaicCards.push({
        tag: box.querySelector('.mosaic-tag-in')?.value || '',
        caption: box.querySelector('.mosaic-cap-in')?.value || '',
        image_url: box.querySelector('.mosaic-img-in')?.value || ''
      });
    });

    const homePagePayload = {
      quote_strip_text: getVal('homeQuoteText'),
      quote_strip_author: getVal('homeQuoteAuthor'),
      quote_strip_avatar: getVal('homeQuoteAvatar'),
      wisdom_heading: getVal('homeWisdomHeading'),
      wisdom_subtitle: getVal('homeWisdomSubtitle'),
      diagnosis_badge: getVal('homeDiagBadge'),
      diagnosis_heading: getVal('homeDiagHeading'),
      diagnosis_desc: getVal('homeDiagDesc'),
      diagnosis_cta_label: getVal('homeDiagCtaLabel'),
      programs_heading: getVal('homeProgramsHeading'),
      programs_subtitle: getVal('homeProgramsSubtitle'),
      video_cta_label: getVal('homeVideoCtaLabel'),
      final_cta_heading: getVal('homeFinalCtaHeading'),
      final_cta_desc: getVal('homeFinalCtaDesc'),
      final_cta_primary_label: getVal('homeFinalCtaPrimaryLabel'),
      final_cta_primary_link: getVal('homeFinalCtaPrimaryLink'),
      final_cta_secondary_label: getVal('homeFinalCtaSecondaryLabel'),
      final_cta_secondary_link: getVal('homeFinalCtaSecondaryLink'),
      mosaic_cards: mosaicCards
    };

    try {
      const postJson = (sec, body) =>
        fetch(`/api/admin/cms/section/${sec}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body)
        });
      const responses = await Promise.all([
        postJson('hero', heroPayload),
        postJson('bio', bioPayload),
        postJson('home_page', homePagePayload)
      ]);
      if (responses.some(r => !r.ok)) throw new Error('Save failed');
      currentCms.hero = heroPayload;
      currentCms.bio = bioPayload;
      currentCms.home_page = homePagePayload;
      showCmsToast('Complete Home Page saved & published live!', 'success');
    } catch (err) {
      showCmsToast('Failed to save Home Page edits', 'error');
    }
  });

  // 6. Courses, Programs & Optional Pricing Editor
  let programsState = [];

  function hydratePrograms(programs) {
    programsState = JSON.parse(JSON.stringify(programs || []));
    renderProgramsList();
  }

  function syncProgramsFromDOM() {
    const container = document.getElementById('programsListContainer');
    if (!container) return;
    const cards = container.querySelectorAll('.program-edit-card');
    if (!cards.length) return;
    const updated = [];
    cards.forEach((c, idx) => {
      const orig = programsState[idx] || {};
      const featuresRaw = c.querySelector('.prog-features')?.value || '';
      const features = featuresRaw.split('\n').map(s => s.trim()).filter(Boolean);
      updated.push({
        id: orig.id || ('prog_' + idx),
        title: c.querySelector('.prog-title')?.value || 'Untitled Course',
        category: c.querySelector('.prog-category')?.value || '',
        original_fee: c.querySelector('.prog-orig-fee')?.value || '',
        fee: c.querySelector('.prog-fee')?.value || '',
        discount_badge: c.querySelector('.prog-discount-badge')?.value || '',
        show_price: c.querySelector('.prog-show-price')?.checked ?? true,
        duration: c.querySelector('.prog-duration')?.value || '',
        audience: c.querySelector('.prog-audience')?.value || '',
        description: c.querySelector('.prog-desc')?.value || '',
        image_url: c.querySelector('.prog-image')?.value || '',
        features: features,
        cta_label: c.querySelector('.prog-cta-label')?.value || 'Inquire with Tushar Sir',
        cta_link: c.querySelector('.prog-cta-link')?.value || '',
        is_active: c.querySelector('.prog-active')?.checked ?? true,
        order_index: idx + 1
      });
    });
    programsState = updated;
  }

  function renderProgramsList() {
    const container = document.getElementById('programsListContainer');
    if (!container) return;
    container.innerHTML = '';

    programsState.forEach((p, idx) => {
      const showPrice = p.show_price !== false;
      const defaultImg = p.image_url || '/static/img/tushar_dodia/profile_slide1.jpg';
      const card = document.createElement('div');
      card.className = 'program-edit-card';
      card.style.cssText = `
        background: #ffffff;
        border: 1px solid var(--border-light);
        border-radius: 10px;
        padding: 20px;
        margin-bottom: 16px;
        position: relative;
        box-shadow: var(--shadow-sm);
      `;

      card.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px; flex-wrap:wrap; gap:10px;">
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <span style="background:var(--royal-navy); color:#ffffff; font-weight:800; font-size:0.75rem; padding:3px 10px; border-radius:4px;">#${idx + 1}</span>
            <button type="button" class="btn-prog-up" title="Move Up" style="background:#f1f5f9; border:1px solid var(--border-light); border-radius:4px; padding:4px 8px; cursor:pointer;" ${idx === 0 ? 'disabled' : ''}>
              <i class="fa-solid fa-arrow-up" style="font-size:0.72rem; color:#475569;"></i>
            </button>
            <button type="button" class="btn-prog-down" title="Move Down" style="background:#f1f5f9; border:1px solid var(--border-light); border-radius:4px; padding:4px 8px; cursor:pointer;" ${idx === programsState.length - 1 ? 'disabled' : ''}>
              <i class="fa-solid fa-arrow-down" style="font-size:0.72rem; color:#475569;"></i>
            </button>
            <input type="text" class="prog-title form-input" value="${escapeHtml(p.title || '')}" placeholder="Course / Program Title" style="font-weight:800; font-size:1rem; width:310px; max-width:100%;">
          </div>
          <div style="display:flex; gap:12px; align-items:center; flex-wrap:wrap;">
            <label style="display:flex; align-items:center; gap:6px; font-size:0.82rem; font-weight:700; cursor:pointer; color:#1e3a8a; background:#eff6ff; padding:4px 10px; border-radius:6px; border:1px solid #bfdbfe;">
              <input type="checkbox" class="prog-show-price" ${showPrice ? 'checked' : ''} style="width:15px; height:15px; accent-color:var(--royal-blue); cursor:pointer;">
              <span>Show Price</span>
            </label>
            <label style="display:flex; align-items:center; gap:6px; font-size:0.82rem; font-weight:700; cursor:pointer;">
              <input type="checkbox" class="prog-active" ${p.is_active !== false ? 'checked' : ''} style="width:16px; height:16px; accent-color:var(--royal-blue); cursor:pointer;">
              <span>Active</span>
            </label>
            <button type="button" class="btn-del-prog" data-idx="${idx}" style="background:#fee2e2; color:#b91c1c; border:none; border-radius:6px; padding:6px 12px; font-size:0.8rem; font-weight:700; cursor:pointer;">
              <i class="fa-solid fa-trash"></i> Delete
            </button>
          </div>
        </div>

        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap:12px; margin-bottom:12px;">
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Category Badge</label>
            <input type="text" class="prog-category form-input" value="${escapeHtml(p.category || '')}" placeholder="e.g. FLAGSHIP MODULE">
          </div>
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Actual / Original Price (₹)</label>
            <input type="text" class="prog-orig-fee form-input" value="${escapeHtml(p.original_fee || '')}" placeholder="e.g. ₹50,000" style="opacity:${showPrice ? '1' : '0.55'};">
          </div>
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#15803d; display:block; margin-bottom:4px;">Discounted Offer Price (₹)</label>
            <input type="text" class="prog-fee form-input" value="${escapeHtml(p.fee || '')}" placeholder="e.g. ₹35,000" style="opacity:${showPrice ? '1' : '0.55'};">
          </div>
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Discount Tag</label>
            <input type="text" class="prog-discount-badge form-input" value="${escapeHtml(p.discount_badge || '')}" placeholder="e.g. 30% OFF">
          </div>
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Duration</label>
            <input type="text" class="prog-duration form-input" value="${escapeHtml(p.duration || '')}" placeholder="e.g. Full Day (6 Hours)">
          </div>
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Target Audience</label>
            <input type="text" class="prog-audience form-input" value="${escapeHtml(p.audience || '')}" placeholder="e.g. Students, Parents, Leaders">
          </div>
        </div>

        <div style="display:grid; grid-template-columns: 1fr 220px; gap:14px; margin-bottom:12px; align-items:start;">
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Course Description</label>
            <textarea class="prog-desc form-textarea" rows="2" placeholder="Brief overview shown on Home &amp; Services pages...">${escapeHtml(p.description || '')}</textarea>
          </div>
          <div style="background:#f8fafc; border:1px solid var(--border-light); border-radius:8px; padding:10px;">
            <label style="font-size:0.72rem; font-weight:700; color:#64748b; display:block; margin-bottom:6px;">Course Cover Photo</label>
            <div style="display:flex; gap:8px; align-items:center; margin-bottom:6px;">
              <img class="prog-img-preview" src="${escapeHtml(defaultImg)}" alt="Cover" style="width:46px; height:36px; object-fit:cover; border-radius:4px; border:1px solid var(--border-light);">
              <label style="background:var(--royal-blue); color:#ffffff; padding:4px 10px; border-radius:4px; font-size:0.72rem; font-weight:700; cursor:pointer;">
                <i class="fa-solid fa-upload"></i> Upload
                <input type="file" class="prog-img-file" accept="image/*" style="display:none;">
              </label>
            </div>
            <input type="text" class="prog-image form-input" value="${escapeHtml(p.image_url || '')}" placeholder="Image URL (Optional)" style="font-size:0.75rem; padding:5px 8px;">
          </div>
        </div>

        <div style="display:grid; grid-template-columns: 1fr 1fr; gap:12px; margin-bottom:12px;">
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Button Label</label>
            <input type="text" class="prog-cta-label form-input" value="${escapeHtml(p.cta_label || 'Inquire with Tushar Sir')}" placeholder="e.g. Enroll / Inquire">
          </div>
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Button Link / WhatsApp URL</label>
            <input type="text" class="prog-cta-link form-input" value="${escapeHtml(p.cta_link || 'https://wa.me/917741823212')}" placeholder="https://wa.me/917741823212 or /contact">
          </div>
        </div>

        <div>
          <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Features / Curriculum Highlights (1 per line)</label>
          <textarea class="prog-features form-textarea" rows="3" placeholder="Enter feature highlights, each on a new line">${escapeHtml((p.features || []).join('\n'))}</textarea>
        </div>
      `;

      // Toggle price visual opacity
      const showPriceChk = card.querySelector('.prog-show-price');
      const feeInp = card.querySelector('.prog-fee');
      showPriceChk?.addEventListener('change', () => {
        if (feeInp) feeInp.style.opacity = showPriceChk.checked ? '1' : '0.55';
      });

      // Upload image for course
      const fileInp = card.querySelector('.prog-img-file');
      const imgUrlInp = card.querySelector('.prog-image');
      const imgPrev = card.querySelector('.prog-img-preview');
      fileInp?.addEventListener('change', async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        try {
          showCmsToast('Uploading course cover image...', 'success');
          const url = await uploadImageAsset(f);
          if (imgUrlInp) imgUrlInp.value = url;
          if (imgPrev) imgPrev.src = url;
          showCmsToast('Course image uploaded! Remember to click Save & Publish Courses.', 'success');
        } catch (err) {
          showCmsToast(err.message || 'Upload failed', 'error');
        }
      });
      imgUrlInp?.addEventListener('input', () => {
        if (imgPrev && imgUrlInp.value.trim()) imgPrev.src = imgUrlInp.value.trim();
      });

      // Move Up / Down / Delete
      card.querySelector('.btn-prog-up')?.addEventListener('click', () => {
        if (idx === 0) return;
        syncProgramsFromDOM();
        const tmp = programsState[idx - 1];
        programsState[idx - 1] = programsState[idx];
        programsState[idx] = tmp;
        renderProgramsList();
      });

      card.querySelector('.btn-prog-down')?.addEventListener('click', () => {
        if (idx >= programsState.length - 1) return;
        syncProgramsFromDOM();
        const tmp = programsState[idx + 1];
        programsState[idx + 1] = programsState[idx];
        programsState[idx] = tmp;
        renderProgramsList();
      });

      card.querySelector('.btn-del-prog').addEventListener('click', () => {
        syncProgramsFromDOM();
        if (confirm(`Delete course/program "${programsState[idx]?.title || p.title}"?`)) {
          programsState.splice(idx, 1);
          renderProgramsList();
        }
      });

      container.appendChild(card);
    });
  }

  // Add New Program Button
  document.getElementById('addNewProgramBtn')?.addEventListener('click', () => {
    syncProgramsFromDOM();
    programsState.push({
      id: 'course_' + Date.now(),
      title: 'New Custom Course / Workshop',
      category: 'FEATURED COURSE',
      fee: '',
      show_price: false,
      duration: 'Flexible / Custom Schedule',
      audience: 'Students, Professionals & Institutions',
      description: 'Customized leadership, communication, and strategy training delivered personally by Mr. Tushar Dodia.',
      image_url: '/static/img/tushar_dodia/profile_slide1.jpg',
      features: ['Interactive Practical Drills', 'Personalized Guidance', 'Execution Framework'],
      cta_label: 'Inquire with Tushar Sir',
      cta_link: 'https://wa.me/917741823212?text=Hello%20Tushar%20Sir%2C%20I%20would%20like%20to%20inquire%20about%20this%20course',
      is_active: true,
      order_index: programsState.length + 1
    });
    renderProgramsList();
  });

  // Save All Programs Button
  document.getElementById('saveProgramsBtn')?.addEventListener('click', async () => {
    syncProgramsFromDOM();

    try {
      const res = await fetch('/api/admin/cms/section/programs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(programsState)
      });
      if (!res.ok) throw new Error('Save failed');
      currentCms.programs = programsState;
      showCmsToast('Courses & Pricing updated & live across site!', 'success');
    } catch (err) {
      showCmsToast('Failed to save courses', 'error');
    }
  });

  // 4. Philosophy & Ancient Wisdom Editor
  function hydratePhilosophy(data) {
    if (document.getElementById('philQuote')) document.getElementById('philQuote').value = data.signature_quote || '';
    if (document.getElementById('philAuthor')) document.getElementById('philAuthor').value = data.signature_author || '';
    if (document.getElementById('philTripillarHeading')) document.getElementById('philTripillarHeading').value = data.tripillar_heading || '';
    if (document.getElementById('philTripillarSub')) document.getElementById('philTripillarSub').value = data.tripillar_sub || '';
    if (document.getElementById('philIqTitle')) document.getElementById('philIqTitle').value = data.iq_title || '';
    if (document.getElementById('philIqDesc')) document.getElementById('philIqDesc').value = data.iq_desc || '';
    if (document.getElementById('philEqTitle')) document.getElementById('philEqTitle').value = data.eq_title || '';
    if (document.getElementById('philEqDesc')) document.getElementById('philEqDesc').value = data.eq_desc || '';
    if (document.getElementById('philSqTitle')) document.getElementById('philSqTitle').value = data.sq_title || '';
    if (document.getElementById('philSqDesc')) document.getElementById('philSqDesc').value = data.sq_desc || '';
    if (document.getElementById('philRamTitle')) document.getElementById('philRamTitle').value = data.ram_title || '';
    if (document.getElementById('philRamDesc')) document.getElementById('philRamDesc').value = data.ram_desc || '';
    if (document.getElementById('philKrishnaTitle')) document.getElementById('philKrishnaTitle').value = data.krishna_title || '';
    if (document.getElementById('philKrishnaDesc')) document.getElementById('philKrishnaDesc').value = data.krishna_desc || '';
    if (document.getElementById('philShivajiTitle')) document.getElementById('philShivajiTitle').value = data.shivaji_title || '';
    if (document.getElementById('philShivajiDesc')) document.getElementById('philShivajiDesc').value = data.shivaji_desc || '';
  }

  document.getElementById('savePhilosophyBtn')?.addEventListener('click', async () => {
    const payload = {
      signature_quote: document.getElementById('philQuote')?.value || '',
      signature_author: document.getElementById('philAuthor')?.value || '',
      tripillar_heading: document.getElementById('philTripillarHeading')?.value || '',
      tripillar_sub: document.getElementById('philTripillarSub')?.value || '',
      iq_title: document.getElementById('philIqTitle')?.value || '',
      iq_desc: document.getElementById('philIqDesc')?.value || '',
      eq_title: document.getElementById('philEqTitle')?.value || '',
      eq_desc: document.getElementById('philEqDesc')?.value || '',
      sq_title: document.getElementById('philSqTitle')?.value || '',
      sq_desc: document.getElementById('philSqDesc')?.value || '',
      ram_title: document.getElementById('philRamTitle')?.value || '',
      ram_desc: document.getElementById('philRamDesc')?.value || '',
      krishna_title: document.getElementById('philKrishnaTitle')?.value || '',
      krishna_desc: document.getElementById('philKrishnaDesc')?.value || '',
      shivaji_title: document.getElementById('philShivajiTitle')?.value || '',
      shivaji_desc: document.getElementById('philShivajiDesc')?.value || ''
    };

    try {
      const res = await fetch('/api/admin/cms/section/philosophy', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error('Save failed');
      showCmsToast('Philosophy & Ancient Wisdom updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to save philosophy settings', 'error');
    }
  });

  // 5. About Page Editor
  function hydrateAbout(data) {
    if (document.getElementById('aboutHeroTitle')) document.getElementById('aboutHeroTitle').value = data.hero_title || '';
    if (document.getElementById('aboutHeroBadge')) document.getElementById('aboutHeroBadge').value = data.hero_badge || '';
    if (document.getElementById('aboutHeroSubtitle')) document.getElementById('aboutHeroSubtitle').value = data.hero_subtitle || '';
    if (document.getElementById('aboutStoryHeading')) document.getElementById('aboutStoryHeading').value = data.story_heading || '';
    if (document.getElementById('aboutStoryP1')) document.getElementById('aboutStoryP1').value = data.story_p1 || '';
    if (document.getElementById('aboutStoryP2')) document.getElementById('aboutStoryP2').value = data.story_p2 || '';
    if (document.getElementById('aboutDirectorTitle')) document.getElementById('aboutDirectorTitle').value = data.director_title || '';
    if (document.getElementById('aboutDirectorCin')) document.getElementById('aboutDirectorCin').value = data.director_cin || '';
    if (document.getElementById('aboutDirectorDin')) document.getElementById('aboutDirectorDin').value = data.director_din || '';
    if (document.getElementById('aboutDirectorMandate')) document.getElementById('aboutDirectorMandate').value = data.director_mandate || '';
    if (document.getElementById('aboutTimelineHeading')) document.getElementById('aboutTimelineHeading').value = data.timeline_heading || '';
    if (document.getElementById('aboutTimelineSubtitle')) document.getElementById('aboutTimelineSubtitle').value = data.timeline_subtitle || '';
    if (document.getElementById('aboutAwardsHeading')) document.getElementById('aboutAwardsHeading').value = data.awards_heading || '';
    if (document.getElementById('aboutAwardsSubtitle')) document.getElementById('aboutAwardsSubtitle').value = data.awards_subtitle || '';
    if (document.getElementById('aboutCtaHeading')) document.getElementById('aboutCtaHeading').value = data.cta_heading || '';
    if (document.getElementById('aboutCtaDesc')) document.getElementById('aboutCtaDesc').value = data.cta_desc || '';
  }

  document.getElementById('saveAboutBtn')?.addEventListener('click', async () => {
    const payload = {
      hero_title: document.getElementById('aboutHeroTitle')?.value || '',
      hero_badge: document.getElementById('aboutHeroBadge')?.value || '',
      hero_subtitle: document.getElementById('aboutHeroSubtitle')?.value || '',
      story_heading: document.getElementById('aboutStoryHeading')?.value || '',
      story_p1: document.getElementById('aboutStoryP1')?.value || '',
      story_p2: document.getElementById('aboutStoryP2')?.value || '',
      director_title: document.getElementById('aboutDirectorTitle')?.value || '',
      director_cin: document.getElementById('aboutDirectorCin')?.value || '',
      director_din: document.getElementById('aboutDirectorDin')?.value || '',
      director_mandate: document.getElementById('aboutDirectorMandate')?.value || '',
      timeline_heading: document.getElementById('aboutTimelineHeading')?.value || '',
      timeline_subtitle: document.getElementById('aboutTimelineSubtitle')?.value || '',
      awards_heading: document.getElementById('aboutAwardsHeading')?.value || '',
      awards_subtitle: document.getElementById('aboutAwardsSubtitle')?.value || '',
      cta_heading: document.getElementById('aboutCtaHeading')?.value || '',
      cta_desc: document.getElementById('aboutCtaDesc')?.value || ''
    };

    try {
      const res = await fetch('/api/admin/cms/section/about_page', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error('Save failed');
      showCmsToast('About Tushar Sir Page updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to save about page', 'error');
    }
  });

  // 6. Services & Trekking Page Editor
  function hydrateServices(data) {
    if (document.getElementById('servHeroTitle')) document.getElementById('servHeroTitle').value = data.hero_title || '';
    if (document.getElementById('servHeroBadge')) document.getElementById('servHeroBadge').value = data.hero_badge || '';
    if (document.getElementById('servHeroSubtitle')) document.getElementById('servHeroSubtitle').value = data.hero_subtitle || '';
    if (document.getElementById('servCounsellingTitle')) document.getElementById('servCounsellingTitle').value = data.counselling_title || '';
    if (document.getElementById('servCounsellingDesc')) document.getElementById('servCounsellingDesc').value = data.counselling_desc || '';
    if (document.getElementById('servTrekkingTitle')) document.getElementById('servTrekkingTitle').value = data.trekking_title || '';
    if (document.getElementById('servTrekkingDesc')) document.getElementById('servTrekkingDesc').value = data.trekking_desc || '';
    if (document.getElementById('servTrekkingQuote')) document.getElementById('servTrekkingQuote').value = data.trekking_quote || '';
    if (document.getElementById('servCurriculumHeading')) document.getElementById('servCurriculumHeading').value = data.curriculum_heading || '';
    if (document.getElementById('servCurriculumSub')) document.getElementById('servCurriculumSub').value = data.curriculum_sub || '';
  }

  document.getElementById('saveServicesBtn')?.addEventListener('click', async () => {
    const payload = {
      hero_title: document.getElementById('servHeroTitle')?.value || '',
      hero_badge: document.getElementById('servHeroBadge')?.value || '',
      hero_subtitle: document.getElementById('servHeroSubtitle')?.value || '',
      counselling_title: document.getElementById('servCounsellingTitle')?.value || '',
      counselling_desc: document.getElementById('servCounsellingDesc')?.value || '',
      trekking_title: document.getElementById('servTrekkingTitle')?.value || '',
      trekking_desc: document.getElementById('servTrekkingDesc')?.value || '',
      trekking_quote: document.getElementById('servTrekkingQuote')?.value || '',
      curriculum_heading: document.getElementById('servCurriculumHeading')?.value || '',
      curriculum_sub: document.getElementById('servCurriculumSub')?.value || ''
    };

    try {
      const res = await fetch('/api/admin/cms/section/services_page', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error('Save failed');
      showCmsToast('Services & Trekking page updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to save services page', 'error');
    }
  });

  // 7. Assessment Section Editor
  function hydrateAssessment(data) {
    if (document.getElementById('assessBadge')) document.getElementById('assessBadge').value = data.badge || '';
    if (document.getElementById('assessHeading')) document.getElementById('assessHeading').value = data.heading || '';
    if (document.getElementById('assessQuote')) document.getElementById('assessQuote').value = data.quote || '';
    if (document.getElementById('assessF1Title')) document.getElementById('assessF1Title').value = data.feature1_title || '';
    if (document.getElementById('assessF1Desc')) document.getElementById('assessF1Desc').value = data.feature1_desc || '';
    if (document.getElementById('assessF2Title')) document.getElementById('assessF2Title').value = data.feature2_title || '';
    if (document.getElementById('assessF2Desc')) document.getElementById('assessF2Desc').value = data.feature2_desc || '';
    if (document.getElementById('assessF3Title')) document.getElementById('assessF3Title').value = data.feature3_title || '';
    if (document.getElementById('assessF3Desc')) document.getElementById('assessF3Desc').value = data.feature3_desc || '';
  }

  document.getElementById('saveAssessmentBtn')?.addEventListener('click', async () => {
    const payload = {
      badge: document.getElementById('assessBadge')?.value || '',
      heading: document.getElementById('assessHeading')?.value || '',
      quote: document.getElementById('assessQuote')?.value || '',
      feature1_title: document.getElementById('assessF1Title')?.value || '',
      feature1_desc: document.getElementById('assessF1Desc')?.value || '',
      feature2_title: document.getElementById('assessF2Title')?.value || '',
      feature2_desc: document.getElementById('assessF2Desc')?.value || '',
      feature3_title: document.getElementById('assessF3Title')?.value || '',
      feature3_desc: document.getElementById('assessF3Desc')?.value || ''
    };

    try {
      const res = await fetch('/api/admin/cms/section/assessment_section', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error('Save failed');
      showCmsToast('Assessment spotlight section updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to save assessment section', 'error');
    }
  });

  // 8. Media Vault & Gallery Editor
  function hydrateMedia(videosData, galleryData) {
    if (document.getElementById('vidHeroTitle')) document.getElementById('vidHeroTitle').value = videosData.hero_title || '';
    if (document.getElementById('vidHeroBadge')) document.getElementById('vidHeroBadge').value = videosData.hero_badge || '';
    if (document.getElementById('vidHeroSubtitle')) document.getElementById('vidHeroSubtitle').value = videosData.hero_subtitle || '';
    if (document.getElementById('vidSectionTitle')) document.getElementById('vidSectionTitle').value = videosData.section_title || '';
    if (document.getElementById('vidSectionSubtitle')) document.getElementById('vidSectionSubtitle').value = videosData.section_subtitle || '';

    if (document.getElementById('galHeroTitle')) document.getElementById('galHeroTitle').value = galleryData.hero_title || '';
    if (document.getElementById('galHeroBadge')) document.getElementById('galHeroBadge').value = galleryData.hero_badge || '';
    if (document.getElementById('galHeroSubtitle')) document.getElementById('galHeroSubtitle').value = galleryData.hero_subtitle || '';
    if (document.getElementById('galMosaicHeading')) document.getElementById('galMosaicHeading').value = galleryData.mosaic_heading || '';
    if (document.getElementById('galMosaicSubtitle')) document.getElementById('galMosaicSubtitle').value = galleryData.mosaic_subtitle || '';
  }

  document.getElementById('saveMediaBtn')?.addEventListener('click', async () => {
    const vidPayload = {
      hero_title: document.getElementById('vidHeroTitle')?.value || '',
      hero_badge: document.getElementById('vidHeroBadge')?.value || '',
      hero_subtitle: document.getElementById('vidHeroSubtitle')?.value || '',
      section_title: document.getElementById('vidSectionTitle')?.value || '',
      section_subtitle: document.getElementById('vidSectionSubtitle')?.value || ''
    };

    const galPayload = {
      hero_title: document.getElementById('galHeroTitle')?.value || '',
      hero_badge: document.getElementById('galHeroBadge')?.value || '',
      hero_subtitle: document.getElementById('galHeroSubtitle')?.value || '',
      mosaic_heading: document.getElementById('galMosaicHeading')?.value || '',
      mosaic_subtitle: document.getElementById('galMosaicSubtitle')?.value || ''
    };

    try {
      const [res1, res2] = await Promise.all([
        fetch('/api/admin/cms/section/videos_page', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(vidPayload)
        }),
        fetch('/api/admin/cms/section/gallery_page', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(galPayload)
        })
      ]);
      if (!res1.ok || !res2.ok) throw new Error('Save failed');
      showCmsToast('Video & Photo media texts updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to save media texts', 'error');
    }
  });

  // 9. Contact Coordinates Editor
  function hydrateContact(data) {
    if (document.getElementById('contactHeroTitle')) document.getElementById('contactHeroTitle').value = data.hero_title || '';
    if (document.getElementById('contactHeroBadge')) document.getElementById('contactHeroBadge').value = data.hero_badge || '';
    if (document.getElementById('contactHeroSubtitle')) document.getElementById('contactHeroSubtitle').value = data.hero_subtitle || '';
    if (document.getElementById('contactFormHeading')) document.getElementById('contactFormHeading').value = data.form_heading || '';
    if (document.getElementById('contactFormDesc')) document.getElementById('contactFormDesc').value = data.form_desc || '';

    if (document.getElementById('contactPhone')) document.getElementById('contactPhone').value = data.phone || '';
    if (document.getElementById('contactWhatsapp')) document.getElementById('contactWhatsapp').value = data.whatsapp || '';
    if (document.getElementById('contactEmail')) document.getElementById('contactEmail').value = data.email || '';
    if (document.getElementById('contactAddress')) document.getElementById('contactAddress').value = data.address || '';
    if (document.getElementById('contactDin')) document.getElementById('contactDin').value = data.director_din || '';
    if (document.getElementById('contactYoutube')) document.getElementById('contactYoutube').value = data.youtube_channel || '';
    if (document.getElementById('contactInstagram')) document.getElementById('contactInstagram').value = data.instagram_handle || '';
    if (document.getElementById('contactLinkedin')) document.getElementById('contactLinkedin').value = data.linkedin_profile || '';
    if (document.getElementById('contactMapTitle')) document.getElementById('contactMapTitle').value = data.head_office_map_title || '';
    if (document.getElementById('contactMapUrl')) document.getElementById('contactMapUrl').value = data.head_office_map_url || '';
    if (document.getElementById('contactWebhookKey')) document.getElementById('contactWebhookKey').value = data.google_form_webhook_key || 'dodia-gform-sync-2026';
  }

  document.getElementById('saveContactBtn')?.addEventListener('click', async () => {
    const payload = {
      hero_title: document.getElementById('contactHeroTitle')?.value || '',
      hero_badge: document.getElementById('contactHeroBadge')?.value || '',
      hero_subtitle: document.getElementById('contactHeroSubtitle')?.value || '',
      form_heading: document.getElementById('contactFormHeading')?.value || '',
      form_desc: document.getElementById('contactFormDesc')?.value || '',
      phone: document.getElementById('contactPhone')?.value || '',
      whatsapp: document.getElementById('contactWhatsapp')?.value || '',
      email: document.getElementById('contactEmail')?.value || '',
      address: document.getElementById('contactAddress')?.value || '',
      director_din: document.getElementById('contactDin')?.value || '',
      youtube_channel: document.getElementById('contactYoutube')?.value || '',
      instagram_handle: document.getElementById('contactInstagram')?.value || '',
      linkedin_profile: document.getElementById('contactLinkedin')?.value || '',
      head_office_map_title: document.getElementById('contactMapTitle')?.value || '',
      head_office_map_url: document.getElementById('contactMapUrl')?.value || '',
      google_form_webhook_key: document.getElementById('contactWebhookKey')?.value || 'dodia-gform-sync-2026',
      facebook_profile: currentCms?.contact?.facebook_profile || 'https://www.facebook.com/share/17kx2XH1wQ/'
    };

    try {
      const res = await fetch('/api/admin/cms/section/contact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error('Save failed');
      showCmsToast('Contact coordinates & links updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to update contact details', 'error');
    }
  });

  // 10. Global Footer & Legal Editor
  function hydrateFooter(data) {
    if (document.getElementById('footerBrandName')) document.getElementById('footerBrandName').value = data.brand_name || '';
    if (document.getElementById('footerBrandTitle')) document.getElementById('footerBrandTitle').value = data.brand_title || '';
    if (document.getElementById('footerQuote')) document.getElementById('footerQuote').value = data.quote || '';
    if (document.getElementById('footerTagline')) document.getElementById('footerTagline').value = data.tagline || '';
    if (document.getElementById('footerCopyright')) document.getElementById('footerCopyright').value = data.copyright || '';
  }

  document.getElementById('saveFooterBtn')?.addEventListener('click', async () => {
    const payload = {
      brand_name: document.getElementById('footerBrandName')?.value || '',
      brand_title: document.getElementById('footerBrandTitle')?.value || '',
      quote: document.getElementById('footerQuote')?.value || '',
      tagline: document.getElementById('footerTagline')?.value || '',
      copyright: document.getElementById('footerCopyright')?.value || '',
      disclaimer: currentCms?.footer?.disclaimer || 'Confidential Diagnostic Frameworks. Evaluated Personally by Mr. Tushar Dodia.'
    };

    try {
      const res = await fetch('/api/admin/cms/section/footer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error('Save failed');
      showCmsToast('Universal footer and branding updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to save footer settings', 'error');
    }
  });

  // 8. Reset Section Buttons
  document.querySelectorAll('.btn-reset-section').forEach(btn => {
    btn.addEventListener('click', async () => {
      const secKey = btn.getAttribute('data-section');
      if (!secKey) return;
      if (confirm(`Reset "${secKey}" to official baseline defaults? All custom changes for this section will be overwritten.`)) {
        try {
          const res = await fetch(`/api/admin/cms/reset/${secKey}`, { method: 'POST' });
          if (!res.ok) throw new Error('Reset failed');
          showCmsToast(`Section "${secKey}" reset to official defaults!`, 'success');
          loadCmsData();
        } catch (err) {
          showCmsToast(`Failed to reset section`, 'error');
        }
      }
    });
  });

  // ==============================================================================
  // 11. Video Vault & YouTube Links Catalog Manager (Add, Edit, Delete)
  // ==============================================================================
  function escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  let adminVideosState = [];
  let filteredAdminVideos = [];

  async function loadAdminVideos() {
    const container = document.getElementById('adminVideosListContainer');
    const badge = document.getElementById('adminVideoCounterBadge');
    if (!container) return;

    try {
      const res = await fetch('/api/admin/videos');
      if (!res.ok) throw new Error('Failed to fetch videos');
      const data = await res.json();
      adminVideosState = data.videos || [];
      applyAdminVideoFilters();
    } catch (err) {
      console.error('loadAdminVideos error:', err);
      if (container) {
        container.innerHTML = '<div style="text-align: center; padding: 30px; color: #dc2626; font-weight: 700;">Could not load video catalog. Please refresh.</div>';
      }
      if (badge) badge.textContent = 'Error Loading';
    }
  }

  function applyAdminVideoFilters() {
    const searchInput = document.getElementById('adminVideoFilterSearch');
    const catSelect = document.getElementById('adminVideoFilterCategory');
    const query = (searchInput ? searchInput.value : '').toLowerCase().trim();
    const cat = catSelect ? catSelect.value : 'all';

    filteredAdminVideos = adminVideosState.filter(v => {
      const matchQuery = !query || (v.title && v.title.toLowerCase().includes(query)) || (v.id && v.id.toLowerCase().includes(query));
      const matchCat = cat === 'all' || v.category === cat;
      return matchQuery && matchCat;
    });

    renderAdminVideos();
  }

  function renderAdminVideos() {
    const container = document.getElementById('adminVideosListContainer');
    const badge = document.getElementById('adminVideoCounterBadge');
    if (!container) return;

    if (badge) {
      badge.innerHTML = `<i class="fa-solid fa-film"></i> ${filteredAdminVideos.length} of ${adminVideosState.length} Videos`;
    }

    if (filteredAdminVideos.length === 0) {
      container.innerHTML = `
        <div style="text-align: center; padding: 40px; color: #64748b;">
          <i class="fa-solid fa-video-slash" style="font-size: 2rem; color: #cbd5e1; margin-bottom: 10px; display: block;"></i>
          No video episodes found matching your query.
        </div>
      `;
      return;
    }

    container.innerHTML = `
      <div style="display: flex; flex-direction: column;">
        ${filteredAdminVideos.map((v, idx) => {
          const thumb = (v.thumbnails && v.thumbnails.length > 0)
            ? v.thumbnails[v.thumbnails.length - 1].url
            : `https://i.ytimg.com/vi/${v.id}/hqdefault.jpg`;
          
          const durMin = v.duration ? Math.floor(v.duration / 60) : 2;
          const durSec = v.duration ? (v.duration % 60).toString().padStart(2, '0') : '00';
          const durStr = `${durMin}:${durSec}`;

          const catLabels = {
            '2mins': '2 Mins Thought',
            'student': 'Student Focus',
            'finance': 'Banking & Finance',
            'parenting': 'Parenting',
            'leadership': 'Leadership'
          };
          const catLabel = catLabels[v.category] || v.category || 'General';

          return `
            <div class="admin-video-row" data-id="${v.id}" style="display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--border-light); gap: 14px; background: ${idx % 2 === 0 ? '#ffffff' : '#f8fafc'}; transition: background 0.15s ease;">
              <div style="display: flex; align-items: center; gap: 14px; flex: 1; min-width: 0;">
                <div style="position: relative; width: 84px; height: 50px; border-radius: 6px; overflow: hidden; flex-shrink: 0; background: #0f172a; border: 1px solid var(--border-light);">
                  <img src="${thumb}" alt="${escapeHtml(v.title)}" style="width: 100%; height: 100%; object-fit: cover;" loading="lazy">
                  <span style="position: absolute; bottom: 2px; right: 2px; background: rgba(0,0,0,0.8); color: #fff; font-size: 0.65rem; font-weight: 700; padding: 1px 4px; border-radius: 3px;">
                    ${durStr}
                  </span>
                </div>
                <div style="min-width: 0; flex: 1;">
                  <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 4px; flex-wrap: wrap;">
                    <span style="font-size: 0.68rem; font-weight: 800; background: #fee2e2; color: #dc2626; padding: 2px 8px; border-radius: 12px; text-transform: uppercase;">
                      ${catLabel}
                    </span>
                    <span style="font-size: 0.72rem; color: #94a3b8; font-family: monospace;">
                      ID: ${v.id}
                    </span>
                  </div>
                  <div style="font-weight: 700; color: var(--royal-navy); font-size: 0.88rem; line-height: 1.3; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${escapeHtml(v.title)}">
                    ${escapeHtml(v.title)}
                  </div>
                </div>
              </div>

              <div style="display: flex; align-items: center; gap: 8px; flex-shrink: 0;">
                <a href="${v.url || `https://www.youtube.com/watch?v=${v.id}`}" target="_blank" title="Watch on YouTube" style="background: #f1f5f9; color: #475569; width: 32px; height: 32px; border-radius: 6px; display: flex; align-items: center; justify-content: center; text-decoration: none; border: 1px solid var(--border-light);">
                  <i class="fa-solid fa-arrow-up-right-from-square" style="font-size: 0.78rem;"></i>
                </a>
                <button type="button" class="btn-edit-video" data-id="${v.id}" title="Edit Video" style="background: #eff6ff; color: var(--royal-blue); border: 1px solid #bfdbfe; width: 32px; height: 32px; border-radius: 6px; cursor: pointer; display: flex; align-items: center; justify-content: center;">
                  <i class="fa-solid fa-pen-to-square" style="font-size: 0.78rem;"></i>
                </button>
                <button type="button" class="btn-delete-video" data-id="${v.id}" data-title="${escapeHtml(v.title)}" title="Delete Video" style="background: #fef2f2; color: #dc2626; border: 1px solid #fecaca; width: 32px; height: 32px; border-radius: 6px; cursor: pointer; display: flex; align-items: center; justify-content: center;">
                  <i class="fa-solid fa-trash-can" style="font-size: 0.78rem;"></i>
                </button>
              </div>
            </div>
          `;
        }).join('')}
      </div>
    `;

    // Attach row events
    container.querySelectorAll('.btn-delete-video').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const title = btn.getAttribute('data-title') || id;
        if (!confirm(`Are you sure you want to permanently delete this video episode from the vault?\n\n"${title}"`)) {
          return;
        }

        try {
          const res = await fetch(`/api/admin/videos/${encodeURIComponent(id)}`, { method: 'DELETE' });
          if (!res.ok) throw new Error('Delete failed');
          showCmsToast('Video successfully deleted from vault!', 'success');
          loadAdminVideos();
        } catch (err) {
          showCmsToast('Failed to delete video', 'error');
        }
      });
    });

    container.querySelectorAll('.btn-edit-video').forEach(btn => {
      btn.addEventListener('click', () => {
        const id = btn.getAttribute('data-id');
        const vid = adminVideosState.find(v => v.id === id);
        if (!vid) return;

        const modal = document.getElementById('editVideoModal');
        const idInput = document.getElementById('editVideoId');
        const titleInput = document.getElementById('editVideoTitle');
        const catSelect = document.getElementById('editVideoCategory');
        const durInput = document.getElementById('editVideoDuration');
        const urlInput = document.getElementById('editVideoUrl');

        if (idInput) idInput.value = vid.id;
        if (titleInput) titleInput.value = vid.title || '';
        if (catSelect) catSelect.value = vid.category || '2mins';
        
        const durMin = vid.duration ? Math.floor(vid.duration / 60) : 2;
        const durSec = vid.duration ? (vid.duration % 60).toString().padStart(2, '0') : '00';
        if (durInput) durInput.value = `${durMin}:${durSec}`;
        if (urlInput) urlInput.value = vid.url || `https://www.youtube.com/watch?v=${vid.id}`;

        if (modal) modal.style.display = 'flex';
      });
    });
  }

  // Filter Listeners
  document.getElementById('adminVideoFilterSearch')?.addEventListener('input', applyAdminVideoFilters);
  document.getElementById('adminVideoFilterCategory')?.addEventListener('change', applyAdminVideoFilters);

  // Toggle Add Video Form
  const toggleAddBtn = document.getElementById('toggleAddVideoFormBtn');
  const addFormBox = document.getElementById('addVideoFormBox');
  const cancelAddBtn = document.getElementById('cancelAddVideoBtn');

  toggleAddBtn?.addEventListener('click', () => {
    if (addFormBox) {
      const isHidden = addFormBox.style.display === 'none';
      addFormBox.style.display = isHidden ? 'block' : 'none';
      if (isHidden) document.getElementById('newVideoUrlInput')?.focus();
    }
  });

  cancelAddBtn?.addEventListener('click', () => {
    if (addFormBox) addFormBox.style.display = 'none';
    if (document.getElementById('newVideoUrlInput')) document.getElementById('newVideoUrlInput').value = '';
    if (document.getElementById('newVideoTitleInput')) document.getElementById('newVideoTitleInput').value = '';
    if (document.getElementById('newVideoDurationInput')) document.getElementById('newVideoDurationInput').value = '';
  });

  // Submit Add Video
  document.getElementById('saveNewVideoBtn')?.addEventListener('click', async () => {
    const urlInput = document.getElementById('newVideoUrlInput');
    const titleInput = document.getElementById('newVideoTitleInput');
    const catSelect = document.getElementById('newVideoCategorySelect');
    const durInput = document.getElementById('newVideoDurationInput');

    const url = (urlInput?.value || '').trim();
    const title = (titleInput?.value || '').trim();
    const category = catSelect?.value || '2mins';
    const duration = (durInput?.value || '').trim() || '2:30';

    if (!url) {
      alert('Please enter a YouTube video URL or Video ID.');
      urlInput?.focus();
      return;
    }
    if (!title) {
      alert('Please enter a Title for this video episode.');
      titleInput?.focus();
      return;
    }

    try {
      const res = await fetch('/api/admin/videos', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url, title, category, duration })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Save failed');

      showCmsToast('New video added & published live!', 'success');
      if (addFormBox) addFormBox.style.display = 'none';
      if (urlInput) urlInput.value = '';
      if (titleInput) titleInput.value = '';
      if (durInput) durInput.value = '';

      loadAdminVideos();
    } catch (err) {
      showCmsToast(err.message || 'Failed to add video', 'error');
    }
  });

  // Edit Video Modal Handlers
  const editModal = document.getElementById('editVideoModal');
  const closeEditBtn = document.getElementById('closeEditVideoModalBtn');
  const cancelEditBtn = document.getElementById('cancelEditVideoModalBtn');
  const saveEditBtn = document.getElementById('saveEditVideoModalBtn');

  function closeEditModal() {
    if (editModal) editModal.style.display = 'none';
  }

  closeEditBtn?.addEventListener('click', closeEditModal);
  cancelEditBtn?.addEventListener('click', closeEditModal);
  editModal?.addEventListener('click', (e) => {
    if (e.target === editModal) closeEditModal();
  });

  saveEditBtn?.addEventListener('click', async () => {
    const id = document.getElementById('editVideoId')?.value;
    const title = document.getElementById('editVideoTitle')?.value;
    const category = document.getElementById('editVideoCategory')?.value;
    const duration = document.getElementById('editVideoDuration')?.value;
    const url = document.getElementById('editVideoUrl')?.value;

    if (!id) return;
    if (!title) {
      alert('Please enter a title');
      return;
    }

    try {
      const res = await fetch(`/api/admin/videos/${encodeURIComponent(id)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, category, duration, url })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Update failed');

      showCmsToast('Video details updated successfully!', 'success');
      closeEditModal();
      loadAdminVideos();
    } catch (err) {
      showCmsToast(err.message || 'Failed to update video', 'error');
    }
  });

  // ==============================================================================
  // 12. Photo Archive Manager (Add, Change Image/Caption, Delete Photos)
  // ==============================================================================
  let adminPhotosState = [];
  let filteredAdminPhotos = [];

  async function loadAdminPhotos() {
    const container = document.getElementById('adminPhotosListContainer');
    const badge = document.getElementById('adminPhotoCounterBadge');
    if (!container) return;

    try {
      const res = await fetch('/api/admin/photos');
      if (!res.ok) throw new Error('Failed to fetch photos');
      const data = await res.json();
      adminPhotosState = data.photos || [];
      applyAdminPhotoFilters();
    } catch (err) {
      console.error('loadAdminPhotos error:', err);
      if (container) {
        container.innerHTML = '<div style="text-align: center; padding: 30px; color: #dc2626; font-weight: 700;">Could not load photo archive. Please refresh.</div>';
      }
      if (badge) badge.textContent = 'Error Loading';
    }
  }

  function applyAdminPhotoFilters() {
    const searchInput = document.getElementById('adminPhotoFilterSearch');
    const catSelect = document.getElementById('adminPhotoFilterCategory');
    const query = (searchInput ? searchInput.value : '').toLowerCase().trim();
    const cat = catSelect ? catSelect.value : 'all';

    filteredAdminPhotos = adminPhotosState.filter(p => {
      const matchQuery = !query || (p.title && p.title.toLowerCase().includes(query)) || (p.full_caption && p.full_caption.toLowerCase().includes(query));
      const matchCat = cat === 'all' || p.category_id === cat;
      return matchQuery && matchCat;
    });

    renderAdminPhotos();
  }

  function renderAdminPhotos() {
    const container = document.getElementById('adminPhotosListContainer');
    const badge = document.getElementById('adminPhotoCounterBadge');
    if (!container) return;

    if (badge) {
      badge.innerHTML = `<i class="fa-solid fa-images"></i> ${filteredAdminPhotos.length} of ${adminPhotosState.length} Photos`;
    }

    if (filteredAdminPhotos.length === 0) {
      container.innerHTML = `
        <div style="text-align: center; padding: 40px; color: #64748b;">
          <i class="fa-solid fa-image" style="font-size: 2rem; color: #cbd5e1; margin-bottom: 10px; display: block;"></i>
          No photographs found matching your query.
        </div>
      `;
      return;
    }

    container.innerHTML = `
      <div style="display: flex; flex-direction: column;">
        ${filteredAdminPhotos.map((p, idx) => {
          const imgSrc = p.image_url || (p.relative_path ? `/dossier/${p.relative_path}` : '/static/img/tushar_dodia/profile_slide1.jpg');
          return `
            <div class="admin-photo-row" data-id="${escapeHtml(p.id)}" style="display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--border-light); gap: 14px; background: ${idx % 2 === 0 ? '#ffffff' : '#f8fafc'};">
              <div style="display: flex; align-items: center; gap: 14px; flex: 1; min-width: 0;">
                <div style="position: relative; width: 78px; height: 54px; border-radius: 6px; overflow: hidden; flex-shrink: 0; background: #e2e8f0; border: 1px solid var(--border-light);">
                  <img src="${escapeHtml(imgSrc)}" alt="${escapeHtml(p.title)}" style="width: 100%; height: 100%; object-fit: cover;" loading="lazy">
                </div>
                <div style="min-width: 0; flex: 1;">
                  <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 4px; flex-wrap: wrap;">
                    <span style="font-size: 0.68rem; font-weight: 800; background: #dbeafe; color: #1e3a8a; padding: 2px 8px; border-radius: 12px;">
                      ${escapeHtml(p.category_name || p.category_id)}
                    </span>
                    <span style="font-size: 0.7rem; color: #94a3b8;">Slide #${p.page || (idx + 1)}</span>
                  </div>
                  <div style="font-weight: 700; color: var(--royal-navy); font-size: 0.88rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${escapeHtml(p.title)}">
                    ${escapeHtml(p.title)}
                  </div>
                  ${p.full_caption ? `<div style="font-size: 0.76rem; color: #64748b; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${escapeHtml(p.full_caption)}</div>` : ''}
                </div>
              </div>

              <div style="display: flex; align-items: center; gap: 8px; flex-shrink: 0;">
                <button type="button" class="btn-edit-photo" data-id="${escapeHtml(p.id)}" title="Edit or Replace Photo" style="background: #eff6ff; color: var(--royal-blue); border: 1px solid #bfdbfe; padding: 6px 10px; border-radius: 6px; cursor: pointer; font-size: 0.76rem; font-weight: 700; display: inline-flex; align-items: center; gap: 5px;">
                  <i class="fa-solid fa-pen-to-square"></i> Change / Edit
                </button>
                <button type="button" class="btn-delete-photo" data-id="${escapeHtml(p.id)}" data-title="${escapeHtml(p.title)}" title="Delete Photo" style="background: #fef2f2; color: #dc2626; border: 1px solid #fecaca; width: 32px; height: 32px; border-radius: 6px; cursor: pointer; display: flex; align-items: center; justify-content: center;">
                  <i class="fa-solid fa-trash-can" style="font-size: 0.78rem;"></i>
                </button>
              </div>
            </div>
          `;
        }).join('')}
      </div>
    `;

    container.querySelectorAll('.btn-delete-photo').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const title = btn.getAttribute('data-title') || id;
        if (!confirm(`Delete this photo permanently from Gallery Archive?\n\n"${title}"`)) return;
        try {
          const res = await fetch(`/api/admin/photos/${encodeURIComponent(id)}`, { method: 'DELETE' });
          if (!res.ok) throw new Error('Delete failed');
          showCmsToast('Photo deleted from gallery!', 'success');
          loadAdminPhotos();
        } catch (err) {
          showCmsToast('Failed to delete photo', 'error');
        }
      });
    });

    container.querySelectorAll('.btn-edit-photo').forEach(btn => {
      btn.addEventListener('click', () => {
        const id = btn.getAttribute('data-id');
        const photo = adminPhotosState.find(item => item.id === id);
        if (!photo) return;
        const imgSrc = photo.image_url || (photo.relative_path ? `/dossier/${photo.relative_path}` : '');
        document.getElementById('editPhotoId').value = photo.id;
        document.getElementById('editPhotoTitle').value = photo.title || '';
        document.getElementById('editPhotoCategory').value = photo.category_id || '06_School_And_Student_Workshops';
        document.getElementById('editPhotoUrl').value = imgSrc;
        document.getElementById('editPhotoCaption').value = photo.full_caption || '';
        document.getElementById('editPhotoPreviewImg').src = imgSrc || '/static/img/tushar_dodia/profile_slide1.jpg';
        const modal = document.getElementById('editPhotoModal');
        if (modal) modal.style.display = 'flex';
      });
    });
  }

  document.getElementById('adminPhotoFilterSearch')?.addEventListener('input', applyAdminPhotoFilters);
  document.getElementById('adminPhotoFilterCategory')?.addEventListener('change', applyAdminPhotoFilters);

  const addPhotoFormBox = document.getElementById('addPhotoFormBox');
  document.getElementById('toggleAddPhotoFormBtn')?.addEventListener('click', () => {
    if (!addPhotoFormBox) return;
    const isHidden = addPhotoFormBox.style.display === 'none';
    addPhotoFormBox.style.display = isHidden ? 'block' : 'none';
    if (isHidden) document.getElementById('newPhotoTitleInput')?.focus();
  });

  document.getElementById('cancelAddPhotoBtn')?.addEventListener('click', () => {
    if (addPhotoFormBox) addPhotoFormBox.style.display = 'none';
    ['newPhotoTitleInput', 'newPhotoUrlInput', 'newPhotoCaptionInput'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.value = '';
    });
    const prev = document.getElementById('newPhotoPreviewImg');
    if (prev) prev.src = '/static/img/tushar_dodia/profile_slide1.jpg';
  });

  document.getElementById('newPhotoFileInput')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      showCmsToast('Uploading photo...', 'success');
      const url = await uploadImageAsset(file);
      document.getElementById('newPhotoUrlInput').value = url;
      document.getElementById('newPhotoPreviewImg').src = url;
      if (!document.getElementById('newPhotoTitleInput').value.trim()) {
        document.getElementById('newPhotoTitleInput').value = file.name.replace(/\.[^/.]+$/, '').replace(/[_-]+/g, ' ');
      }
      showCmsToast('Photo uploaded cleanly!', 'success');
    } catch (err) {
      showCmsToast(err.message || 'Upload failed', 'error');
    }
  });

  document.getElementById('newPhotoUrlInput')?.addEventListener('input', (e) => {
    const val = e.target.value.trim();
    if (val) document.getElementById('newPhotoPreviewImg').src = val;
  });

  document.getElementById('saveNewPhotoBtn')?.addEventListener('click', async () => {
    const title = (document.getElementById('newPhotoTitleInput')?.value || '').trim();
    const category_id = document.getElementById('newPhotoCategorySelect')?.value || '06_School_And_Student_Workshops';
    const image_url = (document.getElementById('newPhotoUrlInput')?.value || '').trim();
    const full_caption = (document.getElementById('newPhotoCaptionInput')?.value || '').trim();

    if (!image_url) {
      alert('Please upload a photo or paste a valid image URL.');
      return;
    }
    if (!title) {
      alert('Please enter a Photo Title.');
      document.getElementById('newPhotoTitleInput')?.focus();
      return;
    }

    try {
      const res = await fetch('/api/admin/photos', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, category_id, image_url, full_caption })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Save failed');

      showCmsToast('New photo added & published to /gallery!', 'success');
      document.getElementById('cancelAddPhotoBtn')?.click();
      loadAdminPhotos();
    } catch (err) {
      showCmsToast(err.message || 'Failed to save photo', 'error');
    }
  });

  // Edit Photo Modal Listeners
  const editPhotoModal = document.getElementById('editPhotoModal');
  function closeEditPhotoModal() {
    if (editPhotoModal) editPhotoModal.style.display = 'none';
  }
  document.getElementById('closeEditPhotoModalBtn')?.addEventListener('click', closeEditPhotoModal);
  document.getElementById('cancelEditPhotoModalBtn')?.addEventListener('click', closeEditPhotoModal);
  editPhotoModal?.addEventListener('click', (e) => { if (e.target === editPhotoModal) closeEditPhotoModal(); });

  document.getElementById('editPhotoFileInput')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      showCmsToast('Uploading replacement image...', 'success');
      const url = await uploadImageAsset(file);
      document.getElementById('editPhotoUrl').value = url;
      document.getElementById('editPhotoPreviewImg').src = url;
      showCmsToast('Replacement image ready! Click Save Photo Changes.', 'success');
    } catch (err) {
      showCmsToast(err.message || 'Upload failed', 'error');
    }
  });

  document.getElementById('editPhotoUrl')?.addEventListener('input', (e) => {
    const val = e.target.value.trim();
    if (val) document.getElementById('editPhotoPreviewImg').src = val;
  });

  document.getElementById('saveEditPhotoModalBtn')?.addEventListener('click', async () => {
    const id = document.getElementById('editPhotoId')?.value;
    const title = (document.getElementById('editPhotoTitle')?.value || '').trim();
    const category_id = document.getElementById('editPhotoCategory')?.value;
    const image_url = (document.getElementById('editPhotoUrl')?.value || '').trim();
    const full_caption = (document.getElementById('editPhotoCaption')?.value || '').trim();

    if (!id) return;
    if (!title || !image_url) {
      alert('Photo title and image URL are required.');
      return;
    }

    try {
      const res = await fetch(`/api/admin/photos/${encodeURIComponent(id)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, category_id, image_url, full_caption })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Update failed');
      showCmsToast('Photo updated & live!', 'success');
      closeEditPhotoModal();
      loadAdminPhotos();
    } catch (err) {
      showCmsToast(err.message || 'Failed to update photo', 'error');
    }
  });

  // ==============================================================================
  // 13. Trusted by Leaders & Institutions (Names + Custom Logos)
  // ==============================================================================
  let trustedLeadersState = { section_heading: '', leaders: [] };

  function hydrateTrustedLeaders(data) {
    trustedLeadersState = {
      section_heading: data.section_heading || 'Trusted by Leading Financial Institutions, Universities & Schools',
      leaders: JSON.parse(JSON.stringify(data.leaders || []))
    };
    const headingInput = document.getElementById('trustedSectionHeading');
    if (headingInput) headingInput.value = trustedLeadersState.section_heading;
    renderTrustedLeadersList();
  }

  function syncTrustedLeadersFromDOM() {
    const headingInput = document.getElementById('trustedSectionHeading');
    if (headingInput) trustedLeadersState.section_heading = headingInput.value || '';
    const container = document.getElementById('trustedLeadersListContainer');
    if (!container) return;
    const cards = container.querySelectorAll('.trusted-leader-card');
    if (!cards.length && trustedLeadersState.leaders.length === 0) return;
    const updated = [];
    cards.forEach((c, idx) => {
      const orig = trustedLeadersState.leaders[idx] || {};
      updated.push({
        id: orig.id || ('leader_' + Date.now() + '_' + idx),
        name: c.querySelector('.leader-name')?.value || 'Partner Institution',
        subtitle: c.querySelector('.leader-subtitle')?.value || '',
        logo_url: c.querySelector('.leader-logo-url')?.value || '',
        icon: c.querySelector('.leader-icon')?.value || 'fa-building-columns',
        is_active: c.querySelector('.leader-active')?.checked ?? true
      });
    });
    trustedLeadersState.leaders = updated;
  }

  function renderTrustedLeadersList() {
    const container = document.getElementById('trustedLeadersListContainer');
    if (!container) return;
    container.innerHTML = '';

    if (!trustedLeadersState.leaders.length) {
      container.innerHTML = '<div style="text-align:center; padding:30px; color:#64748b;">No trusted leaders added yet. Click "+ Add Leader / Logo" above.</div>';
      return;
    }

    const icons = [
      ['fa-building-columns', 'Bank / Institution'],
      ['fa-graduation-cap', 'University / Education'],
      ['fa-scale-balanced', 'Society / Governance'],
      ['fa-user-doctor', 'Medical / Healthcare'],
      ['fa-award', 'Award / Honor'],
      ['fa-briefcase', 'Corporate / Finance'],
      ['fa-users', 'Community / Youth'],
      ['fa-globe', 'Global Organization']
    ];

    trustedLeadersState.leaders.forEach((item, idx) => {
      const card = document.createElement('div');
      card.className = 'trusted-leader-card';
      card.style.cssText = 'background:#ffffff; border:1px solid var(--border-light); border-radius:10px; padding:16px; margin-bottom:12px; box-shadow:var(--shadow-sm);';

      const iconOptions = icons.map(([val, lbl]) =>
        `<option value="${val}" ${item.icon === val ? 'selected' : ''}>${lbl}</option>`
      ).join('');

      const logoVisual = item.logo_url
        ? `<img src="${escapeHtml(item.logo_url)}" alt="${escapeHtml(item.name)}" style="max-width:100%; max-height:100%; object-fit:contain;">`
        : `<i class="fa-solid ${escapeHtml(item.icon || 'fa-building-columns')}" style="font-size:1.4rem; color:var(--royal-blue);"></i>`;

      card.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; flex-wrap:wrap; gap:8px;">
          <div style="display:flex; align-items:center; gap:8px;">
            <span style="background:var(--royal-navy); color:#ffffff; font-weight:800; font-size:0.74rem; padding:3px 9px; border-radius:4px;">#${idx + 1}</span>
            <button type="button" class="btn-leader-up" style="background:#f1f5f9; border:1px solid var(--border-light); border-radius:4px; padding:4px 8px; cursor:pointer;" ${idx === 0 ? 'disabled' : ''}>
              <i class="fa-solid fa-arrow-up" style="font-size:0.72rem; color:#475569;"></i>
            </button>
            <button type="button" class="btn-leader-down" style="background:#f1f5f9; border:1px solid var(--border-light); border-radius:4px; padding:4px 8px; cursor:pointer;" ${idx === trustedLeadersState.leaders.length - 1 ? 'disabled' : ''}>
              <i class="fa-solid fa-arrow-down" style="font-size:0.72rem; color:#475569;"></i>
            </button>
            <strong style="color:var(--royal-navy); font-size:0.92rem;">${escapeHtml(item.name || 'New Leader')}</strong>
          </div>
          <div style="display:flex; align-items:center; gap:10px;">
            <label style="display:flex; align-items:center; gap:6px; font-size:0.8rem; font-weight:700; cursor:pointer;">
              <input type="checkbox" class="leader-active" ${item.is_active !== false ? 'checked' : ''} style="width:16px; height:16px; accent-color:var(--royal-blue); cursor:pointer;">
              <span>Visible</span>
            </label>
            <button type="button" class="btn-del-leader" style="background:#fee2e2; color:#b91c1c; border:none; border-radius:6px; padding:5px 10px; font-size:0.78rem; font-weight:700; cursor:pointer;">
              <i class="fa-solid fa-trash"></i> Delete
            </button>
          </div>
        </div>

        <div style="display:grid; grid-template-columns: 90px repeat(auto-fit, minmax(180px, 1fr)); gap:12px; align-items:center;">
          <div class="leader-logo-preview" style="width:84px; height:64px; border:1px dashed #cbd5e1; border-radius:8px; background:#f8fafc; display:flex; align-items:center; justify-content:center; padding:6px; overflow:hidden;">
            ${logoVisual}
          </div>
          <div>
            <label style="font-size:0.74rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Leader / Institution Name *</label>
            <input type="text" class="leader-name form-input" value="${escapeHtml(item.name || '')}" placeholder="e.g. Rajarshi Shahu Bank" style="font-weight:700;">
          </div>
          <div>
            <label style="font-size:0.74rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Subtitle / Impact Tag (Optional)</label>
            <input type="text" class="leader-subtitle form-input" value="${escapeHtml(item.subtitle || '')}" placeholder="e.g. 69 Managers Trained">
          </div>
          <div>
            <label style="font-size:0.74rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Fallback Icon (if no logo image)</label>
            <select class="leader-icon form-select">${iconOptions}</select>
          </div>
        </div>

        <div style="display:flex; gap:8px; align-items:center; margin-top:10px; flex-wrap:wrap;">
          <label style="background:var(--royal-blue); color:#ffffff; padding:6px 12px; border-radius:6px; font-size:0.76rem; font-weight:700; cursor:pointer; display:inline-flex; align-items:center; gap:6px;">
            <i class="fa-solid fa-upload"></i> Upload Logo
            <input type="file" class="leader-logo-file" accept="image/*" style="display:none;">
          </label>
          <input type="text" class="leader-logo-url form-input" value="${escapeHtml(item.logo_url || '')}" placeholder="Or paste logo URL..." style="flex:1; min-width:200px; font-size:0.8rem; padding:6px 10px;">
          <button type="button" class="btn-clear-logo" style="background:#f8fafc; color:#64748b; border:1px solid var(--border-light); padding:6px 10px; border-radius:6px; font-size:0.76rem; font-weight:700; cursor:pointer;">
            Clear Logo
          </button>
        </div>
      `;

      const previewBox = card.querySelector('.leader-logo-preview');
      const urlInput = card.querySelector('.leader-logo-url');
      const iconSelect = card.querySelector('.leader-icon');
      const fileInput = card.querySelector('.leader-logo-file');

      function refreshLeaderPreview() {
        const u = (urlInput?.value || '').trim();
        if (u) {
          previewBox.innerHTML = `<img src="${escapeHtml(u)}" alt="Logo" style="max-width:100%; max-height:100%; object-fit:contain;">`;
        } else {
          const ic = iconSelect?.value || 'fa-building-columns';
          previewBox.innerHTML = `<i class="fa-solid ${escapeHtml(ic)}" style="font-size:1.4rem; color:var(--royal-blue);"></i>`;
        }
      }

      fileInput?.addEventListener('change', async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        try {
          showCmsToast('Uploading institution logo...', 'success');
          const url = await uploadImageAsset(f);
          if (urlInput) urlInput.value = url;
          refreshLeaderPreview();
          showCmsToast('Logo uploaded! Click Save & Publish Leaders to apply.', 'success');
        } catch (err) {
          showCmsToast(err.message || 'Logo upload failed', 'error');
        }
      });

      urlInput?.addEventListener('input', refreshLeaderPreview);
      iconSelect?.addEventListener('change', refreshLeaderPreview);
      card.querySelector('.btn-clear-logo')?.addEventListener('click', () => {
        if (urlInput) urlInput.value = '';
        refreshLeaderPreview();
      });

      card.querySelector('.btn-leader-up')?.addEventListener('click', () => {
        if (idx === 0) return;
        syncTrustedLeadersFromDOM();
        const tmp = trustedLeadersState.leaders[idx - 1];
        trustedLeadersState.leaders[idx - 1] = trustedLeadersState.leaders[idx];
        trustedLeadersState.leaders[idx] = tmp;
        renderTrustedLeadersList();
      });

      card.querySelector('.btn-leader-down')?.addEventListener('click', () => {
        if (idx >= trustedLeadersState.leaders.length - 1) return;
        syncTrustedLeadersFromDOM();
        const tmp = trustedLeadersState.leaders[idx + 1];
        trustedLeadersState.leaders[idx + 1] = trustedLeadersState.leaders[idx];
        trustedLeadersState.leaders[idx] = tmp;
        renderTrustedLeadersList();
      });

      card.querySelector('.btn-del-leader')?.addEventListener('click', () => {
        syncTrustedLeadersFromDOM();
        if (confirm(`Remove "${trustedLeadersState.leaders[idx]?.name || 'this leader'}"?`)) {
          trustedLeadersState.leaders.splice(idx, 1);
          renderTrustedLeadersList();
        }
      });

      container.appendChild(card);
    });
  }

  document.getElementById('addTrustedLeaderBtn')?.addEventListener('click', () => {
    syncTrustedLeadersFromDOM();
    trustedLeadersState.leaders.push({
      id: 'leader_' + Date.now(),
      name: 'New Partner Institution',
      subtitle: 'Institutional Partner',
      logo_url: '',
      icon: 'fa-building-columns',
      is_active: true
    });
    renderTrustedLeadersList();
  });

  document.getElementById('saveTrustedLeadersBtn')?.addEventListener('click', async () => {
    syncTrustedLeadersFromDOM();
    try {
      const res = await fetch('/api/admin/cms/section/trusted_leaders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(trustedLeadersState)
      });
      if (!res.ok) throw new Error('Save failed');
      currentCms.trusted_leaders = trustedLeadersState;
      showCmsToast('Trusted Leaders & Logos published live!', 'success');
    } catch (err) {
      showCmsToast('Failed to save trusted leaders', 'error');
    }
  });

  // ==============================================================================
  // 14. Event Pop-up Poster Modal Manager (Enable/Disable Anytime)
  // ==============================================================================
  function collectEventPopupPayload() {
    return {
      enabled: document.getElementById('popupEnabled')?.checked || false,
      badge: document.getElementById('popupBadge')?.value || '',
      title: document.getElementById('popupTitle')?.value || '',
      subtitle: document.getElementById('popupSubtitle')?.value || '',
      event_date: document.getElementById('popupDate')?.value || '',
      poster_url: document.getElementById('popupPosterUrl')?.value || '',
      cta_label: document.getElementById('popupCtaLabel')?.value || '',
      cta_url: document.getElementById('popupCtaUrl')?.value || '',
      show_frequency: document.getElementById('popupFrequency')?.value || 'once_per_session'
    };
  }

  function renderEventPopupCardHtml(data, closeBtnId = '') {
    return `
      <div style="position: relative; background: #ffffff;">
        ${closeBtnId ? `<button type="button" id="${closeBtnId}" style="position:absolute; top:10px; right:10px; z-index:5; width:32px; height:32px; border-radius:50%; background:rgba(15,23,42,0.85); color:#ffffff; border:2px solid #ffffff; font-size:1.1rem; font-weight:800; cursor:pointer; display:flex; align-items:center; justify-content:center;">&times;</button>` : ''}
        ${data.poster_url ? `
          <div style="background:#0f172a; text-align:center;">
            <img src="${escapeHtml(data.poster_url)}" alt="${escapeHtml(data.title || 'Event Poster')}" style="width:100%; max-height:290px; object-fit:contain; display:block; margin:0 auto;">
          </div>
        ` : ''}
        <div style="padding: 18px 20px; text-align: center;">
          <div style="display:flex; justify-content:center; gap:8px; flex-wrap:wrap; margin-bottom:8px;">
            ${data.badge ? `<span style="background:#fef3c7; color:#92400e; border:1px solid #fde68a; font-size:0.7rem; font-weight:800; padding:3px 10px; border-radius:999px; text-transform:uppercase;">${escapeHtml(data.badge)}</span>` : ''}
            ${data.event_date ? `<span style="background:#eff6ff; color:#1e3a8a; font-size:0.72rem; font-weight:700; padding:3px 10px; border-radius:999px;"><i class="fa-regular fa-calendar"></i> ${escapeHtml(data.event_date)}</span>` : ''}
          </div>
          ${data.title ? `<h4 style="font-size:1.15rem; font-weight:800; color:var(--royal-navy); margin:0 0 6px; line-height:1.3;">${escapeHtml(data.title)}</h4>` : ''}
          ${data.subtitle ? `<p style="font-size:0.84rem; color:#475569; margin:0 0 14px; line-height:1.5;">${escapeHtml(data.subtitle)}</p>` : ''}
          ${data.cta_label ? `
            <a href="${escapeHtml(data.cta_url || '#')}" target="_blank" class="btn btn-primary" style="display:inline-flex; align-items:center; justify-content:center; gap:6px; width:100%; padding:10px 18px; font-size:0.88rem; text-decoration:none;">
              ${escapeHtml(data.cta_label)} <i class="fa-solid fa-arrow-right"></i>
            </a>
          ` : ''}
        </div>
      </div>
    `;
  }

  function updatePopupLivePreview() {
    const data = collectEventPopupPayload();
    const pill = document.getElementById('popupStatusPill');
    const banner = document.getElementById('popupStatusBanner');
    if (pill && banner) {
      if (data.enabled) {
        pill.textContent = 'LIVE ON WEBSITE';
        pill.style.background = '#dcfce7';
        pill.style.color = '#166534';
        banner.style.borderColor = '#86efac';
        banner.style.background = '#f0fdf4';
      } else {
        pill.textContent = 'DISABLED (HIDDEN)';
        pill.style.background = '#fee2e2';
        pill.style.color = '#991b1b';
        banner.style.borderColor = '#fecaca';
        banner.style.background = '#fef2f2';
      }
    }
    const preview = document.getElementById('popupLivePreviewBox');
    if (preview) preview.innerHTML = renderEventPopupCardHtml(data);
  }

  function hydrateEventPopup(data) {
    if (document.getElementById('popupEnabled')) document.getElementById('popupEnabled').checked = !!data.enabled;
    if (document.getElementById('popupBadge')) document.getElementById('popupBadge').value = data.badge || '';
    if (document.getElementById('popupTitle')) document.getElementById('popupTitle').value = data.title || '';
    if (document.getElementById('popupSubtitle')) document.getElementById('popupSubtitle').value = data.subtitle || '';
    if (document.getElementById('popupDate')) document.getElementById('popupDate').value = data.event_date || '';
    if (document.getElementById('popupPosterUrl')) document.getElementById('popupPosterUrl').value = data.poster_url || '';
    if (document.getElementById('popupCtaLabel')) document.getElementById('popupCtaLabel').value = data.cta_label || '';
    if (document.getElementById('popupCtaUrl')) document.getElementById('popupCtaUrl').value = data.cta_url || '';
    if (document.getElementById('popupFrequency')) document.getElementById('popupFrequency').value = data.show_frequency || 'once_per_session';
    updatePopupLivePreview();
  }

  ['popupEnabled', 'popupBadge', 'popupTitle', 'popupSubtitle', 'popupDate', 'popupPosterUrl', 'popupCtaLabel', 'popupCtaUrl', 'popupFrequency'].forEach(id => {
    document.getElementById(id)?.addEventListener('input', updatePopupLivePreview);
    document.getElementById(id)?.addEventListener('change', updatePopupLivePreview);
  });

  document.getElementById('popupPosterFileInput')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      showCmsToast('Uploading event poster artwork...', 'success');
      const url = await uploadImageAsset(file);
      document.getElementById('popupPosterUrl').value = url;
      updatePopupLivePreview();
      showCmsToast('Poster uploaded! Click Save & Publish Pop-up.', 'success');
    } catch (err) {
      showCmsToast(err.message || 'Poster upload failed', 'error');
    }
  });

  document.getElementById('clearPopupPosterBtn')?.addEventListener('click', () => {
    document.getElementById('popupPosterUrl').value = '';
    updatePopupLivePreview();
  });

  document.getElementById('previewEventPopupBtn')?.addEventListener('click', () => {
    const overlay = document.getElementById('adminPopupPreviewOverlay');
    const card = document.getElementById('adminPopupPreviewCard');
    if (!overlay || !card) return;
    card.innerHTML = renderEventPopupCardHtml(collectEventPopupPayload(), 'closeAdminPopupPreviewBtn');
    overlay.style.display = 'flex';
    document.getElementById('closeAdminPopupPreviewBtn')?.addEventListener('click', () => {
      overlay.style.display = 'none';
    });
  });

  document.getElementById('adminPopupPreviewOverlay')?.addEventListener('click', (e) => {
    if (e.target.id === 'adminPopupPreviewOverlay') e.target.style.display = 'none';
  });

  document.getElementById('saveEventPopupBtn')?.addEventListener('click', async () => {
    const payload = collectEventPopupPayload();
    try {
      const res = await fetch('/api/admin/cms/section/event_popup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error('Save failed');
      const data = await res.json();
      currentCms.event_popup = data.data || payload;
      showCmsToast(payload.enabled ? 'Event Pop-up Poster is now LIVE!' : 'Event Pop-up Poster disabled successfully.', 'success');
    } catch (err) {
      showCmsToast('Failed to save pop-up poster settings', 'error');
    }
  });

  // 14. Test Page Configuration & Question Bank Editor
  let testCardsState = [];
  let adminQuestionBank = {};

  function hydrateTestsConfig(data) {
    setVal('testCfgHeroTitle', data.hero_title || 'Student Diagnostic Center & Psychometric Assessment');
    setVal('testCfgCircularHeading', data.circular_heading || 'Official Academy Circular to Students & Parents');
    setVal('testCfgCircularBody', data.circular_body || '');
    testCardsState = Array.isArray(data.cards) ? JSON.parse(JSON.stringify(data.cards)) : [];
    renderTestCardsEditor();
  }

  function renderTestCardsEditor() {
    const container = document.getElementById('testCardsEditorContainer');
    if (!container) return;
    container.innerHTML = '';
    testCardsState.forEach((c, idx) => {
      const card = document.createElement('div');
      card.style.cssText = 'border:1px solid #cbd5e1; border-radius:8px; padding:12px; background:#f8fafc;';
      card.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
          <strong style="font-size:0.84rem; color:var(--royal-navy);">${escapeHtml((c.id || '').toUpperCase())}</strong>
          <label style="font-size:0.76rem; font-weight:700; display:flex; align-items:center; gap:5px; cursor:pointer;">
            <input type="checkbox" class="tcfg-active" ${c.is_active !== false ? 'checked' : ''}> Active
          </label>
        </div>
        <input type="text" class="tcfg-title form-input" value="${escapeHtml(c.title || '')}" placeholder="Card Title" style="font-size:0.82rem; margin-bottom:6px;">
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px; margin-bottom:6px;">
          <input type="text" class="tcfg-badge form-input" value="${escapeHtml(c.badge || '')}" placeholder="Badge" style="font-size:0.78rem;">
          <input type="text" class="tcfg-duration form-input" value="${escapeHtml(c.duration || '')}" placeholder="Duration / Questions" style="font-size:0.78rem;">
        </div>
        <textarea class="tcfg-desc form-textarea" rows="2" style="font-size:0.78rem;">${escapeHtml(c.description || '')}</textarea>
      `;
      container.appendChild(card);
    });
  }

  document.getElementById('saveTestsConfigBtn')?.addEventListener('click', async () => {
    const cardEls = document.querySelectorAll('#testCardsEditorContainer > div');
    const updatedCards = [];
    cardEls.forEach((el, idx) => {
      const orig = testCardsState[idx] || {};
      updatedCards.push({
        id: orig.id || ('tier_' + idx),
        title: el.querySelector('.tcfg-title')?.value || '',
        badge: el.querySelector('.tcfg-badge')?.value || '',
        duration: el.querySelector('.tcfg-duration')?.value || '',
        description: el.querySelector('.tcfg-desc')?.value || '',
        is_active: el.querySelector('.tcfg-active')?.checked ?? true,
      });
    });
    const payload = {
      hero_title: getVal('testCfgHeroTitle'),
      hero_subtitle: currentCms?.tests_config?.hero_subtitle || '',
      circular_heading: getVal('testCfgCircularHeading'),
      circular_body: getVal('testCfgCircularBody'),
      circular_quote: currentCms?.tests_config?.circular_quote || 'शुरुआत strong करो — और इस बार Finish भी करो।',
      cards: updatedCards,
    };
    const res = await fetch('/api/admin/cms/section/tests_config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      currentCms.tests_config = payload;
      showCmsToast('Test page circular & track cards saved live!', 'success');
    } else {
      showCmsToast('Failed saving test settings', 'error');
    }
  });

  async function loadAdminQuestionBank() {
    try {
      const res = await fetch('/api/admin/assessment-bank');
      if (!res.ok) return;
      const data = await res.json();
      adminQuestionBank = data.bank || {};
      renderQuestionBankEditor();
    } catch (_) {}
  }

  function renderQuestionBankEditor() {
    const sel = document.getElementById('adminTestBankTierSelect');
    const listEl = document.getElementById('adminQuestionBankList');
    if (!sel || !listEl) return;
    const tKey = sel.value || 'swot5';
    const tierObj = adminQuestionBank[tKey] || { title: tKey, sections: [], questions: [] };
    const qs = tierObj.questions || [];
    listEl.innerHTML = '';
    if (!qs.length) {
      listEl.innerHTML = '<div style="font-size:0.84rem; color:#64748b;">No questions yet. Click + Add Question to add one.</div>';
      return;
    }
    qs.forEach((q, qIdx) => {
      const box = document.createElement('div');
      box.className = 'qbank-edit-item';
      box.style.cssText = 'background:#ffffff; border:1px solid #cbd5e1; border-radius:8px; padding:12px;';
      const optsHtml = (q.options || []).map((opt, oIdx) => `
        <div style="display:flex; gap:6px; align-items:center; margin-top:4px;">
          <input type="text" class="qb-opt-text form-input" data-oidx="${oIdx}" value="${escapeHtml(opt.text || opt.label || '')}" style="font-size:0.8rem; padding:5px 8px;">
        </div>
      `).join('');
      box.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:6px;">
          <strong style="font-size:0.8rem; color:var(--royal-navy);">Q${qIdx + 1} (${escapeHtml(q.id || '')})</strong>
          <button type="button" class="qb-del-btn" style="background:#fee2e2; color:#b91c1c; border:none; border-radius:4px; padding:3px 8px; font-size:0.74rem; font-weight:700; cursor:pointer;">Remove</button>
        </div>
        <input type="text" class="qb-q-prompt form-input" value="${escapeHtml(q.question || '')}" style="font-weight:700; font-size:0.84rem; margin-bottom:6px;">
        <div>${optsHtml}</div>
      `;
      box.querySelector('.qb-del-btn').addEventListener('click', () => {
        qs.splice(qIdx, 1);
        qs.forEach((item, n) => { item.number = n + 1; });
        renderQuestionBankEditor();
      });
      listEl.appendChild(box);
    });
  }

  function syncQuestionBankFromDom() {
    const sel = document.getElementById('adminTestBankTierSelect');
    const listEl = document.getElementById('adminQuestionBankList');
    if (!sel || !listEl) return;
    const tKey = sel.value || 'swot5';
    const tierObj = adminQuestionBank[tKey];
    if (!tierObj) return;
    const domBoxes = listEl.querySelectorAll('.qbank-edit-item');
    domBoxes.forEach((box, idx) => {
      const q = tierObj.questions[idx];
      if (!q) return;
      q.question = box.querySelector('.qb-q-prompt')?.value || q.question;
      box.querySelectorAll('.qb-opt-text').forEach(inp => {
        const oIdx = Number(inp.getAttribute('data-oidx'));
        if (q.options && q.options[oIdx]) {
          q.options[oIdx].text = inp.value;
          q.options[oIdx].label = inp.value;
        }
      });
    });
  }

  document.getElementById('adminTestBankTierSelect')?.addEventListener('change', renderQuestionBankEditor);

  document.getElementById('addQuestionRowBtn')?.addEventListener('click', () => {
    syncQuestionBankFromDom();
    const tKey = document.getElementById('adminTestBankTierSelect')?.value || 'swot5';
    if (!adminQuestionBank[tKey]) adminQuestionBank[tKey] = { title: tKey, sections: [], questions: [] };
    const qs = adminQuestionBank[tKey].questions;
    const num = qs.length + 1;
    qs.push({
      id: `${tKey[0]}${Date.now().toString().slice(-4)}_${num}`,
      number: num,
      section_id: (adminQuestionBank[tKey].sections?.[0]?.id) || 'general',
      section: (adminQuestionBank[tKey].sections?.[0]?.title) || 'GENERAL ASSESSMENT',
      domain: 'execution_habits',
      question: `New diagnostic question #${num}`,
      options: [
        { text: 'A. Strongly Agree / Consistent Daily Habit', score: 92, idea: 88, comp: 90 },
        { text: 'B. Sometimes / Moderate Follow-Through', score: 68, idea: 82, comp: 64 },
        { text: 'C. Rarely / High Distraction Risk', score: 38, idea: 74, comp: 34 },
        { text: 'D. Needs Immediate Structured Guidance', score: 22, idea: 60, comp: 20 },
      ]
    });
    renderQuestionBankEditor();
  });

  document.getElementById('saveQuestionBankBtn')?.addEventListener('click', async () => {
    syncQuestionBankFromDom();
    const tKey = document.getElementById('adminTestBankTierSelect')?.value || 'swot5';
    const tierObj = adminQuestionBank[tKey];
    if (!tierObj) return;
    const res = await fetch(`/api/admin/assessment-bank/${tKey}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(tierObj),
    });
    const data = await res.json();
    if (res.ok) {
      adminQuestionBank[tKey] = data.data || tierObj;
      showCmsToast(data.message || `Saved ${tKey.toUpperCase()} test questions live!`, 'success');
    } else {
      showCmsToast(data.detail || 'Could not save test questions', 'error');
    }
  });

  // ── Bulk Section Download All PDFs (Client-side ZIP packer to avoid server HTTP timeout) ──
  const crc32Table = (() => {
    const t = new Uint32Array(256);
    for (let i = 0; i < 256; i++) {
      let c = i;
      for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
      t[i] = c >>> 0;
    }
    return t;
  })();

  function crc32Bytes(bytes) {
    let crc = 0xffffffff;
    for (let i = 0; i < bytes.length; i++) crc = crc32Table[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
    return (crc ^ 0xffffffff) >>> 0;
  }

  function buildZipBlob(entries) {
    const enc = new TextEncoder();
    const locals = [];
    const centrals = [];
    let offset = 0;
    for (const item of entries) {
      const nameBytes = enc.encode(item.name);
      const data = item.bytes;
      const crc = crc32Bytes(data);

      const lh = new ArrayBuffer(30 + nameBytes.length);
      const lv = new DataView(lh);
      lv.setUint32(0, 0x04034b50, true);
      lv.setUint16(4, 20, true);
      lv.setUint16(6, 0x0800, true);
      lv.setUint16(8, 0, true);
      lv.setUint16(10, 0, true);
      lv.setUint16(12, 0x5421, true);
      lv.setUint32(14, crc, true);
      lv.setUint32(18, data.length, true);
      lv.setUint32(22, data.length, true);
      lv.setUint16(26, nameBytes.length, true);
      lv.setUint16(28, 0, true);
      new Uint8Array(lh, 30).set(nameBytes);

      const ch = new ArrayBuffer(46 + nameBytes.length);
      const cv = new DataView(ch);
      cv.setUint32(0, 0x02014b50, true);
      cv.setUint16(4, 20, true);
      cv.setUint16(6, 20, true);
      cv.setUint16(8, 0x0800, true);
      cv.setUint16(10, 0, true);
      cv.setUint16(12, 0, true);
      cv.setUint16(14, 0x5421, true);
      cv.setUint32(16, crc, true);
      cv.setUint32(20, data.length, true);
      cv.setUint32(24, data.length, true);
      cv.setUint16(28, nameBytes.length, true);
      cv.setUint16(30, 0, true);
      cv.setUint16(32, 0, true);
      cv.setUint16(34, 0, true);
      cv.setUint16(36, 0, true);
      cv.setUint32(38, 0, true);
      cv.setUint32(42, offset, true);
      new Uint8Array(ch, 46).set(nameBytes);

      locals.push(lh, data);
      centrals.push(ch);
      offset += lh.byteLength + data.length;
    }
    const cdSize = centrals.reduce((acc, b) => acc + b.byteLength, 0);
    const eocd = new ArrayBuffer(22);
    const ev = new DataView(eocd);
    ev.setUint32(0, 0x06054b50, true);
    ev.setUint16(4, 0, true);
    ev.setUint16(6, 0, true);
    ev.setUint16(8, entries.length, true);
    ev.setUint16(10, entries.length, true);
    ev.setUint32(12, cdSize, true);
    ev.setUint32(16, offset, true);
    ev.setUint16(20, 0, true);

    return new Blob([...locals, ...centrals, eocd], { type: 'application/zip' });
  }

  async function downloadAllSectionPdfs(rowSelector, zipFilename, btn) {
    const rows = Array.from(document.querySelectorAll(rowSelector));
    if (!rows.length) {
      showCmsToast('No reports available in this section to download.', 'error');
      return;
    }
    const origHtml = btn.innerHTML;
    btn.disabled = true;
    const items = rows.map(r => {
      const id = r.getAttribute('data-id') || '';
      const rawName = (r.getAttribute('data-text') || id).split(/\s+/).slice(0, 3).join('_').replace(/[^a-zA-Z0-9_-]/g, '');
      return { id, filename: `${rawName || 'Report'}_${id}.pdf` };
    }).filter(x => x.id);

    const files = [];
    let failed = 0;
    let done = 0;
    const queue = items.slice();
    async function worker() {
      while (queue.length) {
        const job = queue.shift();
        try {
          const res = await fetch(`/api/admin/reports/${encodeURIComponent(job.id)}/pdf`);
          if (!res.ok) throw new Error('HTTP ' + res.status);
          const buf = await res.arrayBuffer();
          files.push({ name: job.filename, bytes: new Uint8Array(buf) });
        } catch (_) {
          failed += 1;
        } finally {
          done += 1;
          btn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Building ZIP (${done}/${items.length})...`;
        }
      }
    }
    try {
      await Promise.all([worker(), worker()]);
      if (!files.length) throw new Error('No PDFs could be generated');
      const zipBlob = buildZipBlob(files);
      const url = URL.createObjectURL(zipBlob);
      const a = document.createElement('a');
      a.href = url;
      a.download = zipFilename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      showCmsToast(
        failed
          ? `Downloaded ${files.length} PDFs in ZIP (${failed} skipped).`
          : `Downloaded all ${files.length} PDFs in ${zipFilename}!`,
        failed ? 'info' : 'success'
      );
    } catch (err) {
      showCmsToast(err.message || 'Bulk PDF ZIP download failed', 'error');
    } finally {
      btn.disabled = false;
      btn.innerHTML = origHtml;
    }
  }

  document.getElementById('downloadAllStudentPdfsBtn')?.addEventListener('click', (e) => {
    downloadAllSectionPdfs('#submissionsTableBody .submission-row', 'Dodia_Student_Reports_All_PDFs.zip', e.currentTarget);
  });
  document.getElementById('downloadAllBizPdfsBtn')?.addEventListener('click', (e) => {
    downloadAllSectionPdfs('#bizReportsTableBody .biz-report-row', 'Dodia_Business_Reports_All_PDFs.zip', e.currentTarget);
  });

});
