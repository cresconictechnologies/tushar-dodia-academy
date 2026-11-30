/**
 * Tushar Dodia Academy - Visual Website CMS & Drag-Drop Layout Controller
 * Powers the Executive Admin Panel CMS: Section reordering, live announcement
 * preview, programs & pricing management, and instant live publication.
 */

document.addEventListener('DOMContentLoaded', () => {
  // Tab Switching between Submissions, Inquiries, and CMS
  const tabSubmissionsBtn = document.getElementById('tabSubmissionsBtn');
  const tabInquiriesBtn = document.getElementById('tabInquiriesBtn');
  const tabCmsBtn = document.getElementById('tabCmsBtn');

  const submissionsView = document.getElementById('submissionsViewSection');
  const inquiriesView = document.getElementById('inquiriesViewSection');
  const cmsView = document.getElementById('cmsViewSection');

  function switchMainTab(activeTab) {
    [tabSubmissionsBtn, tabInquiriesBtn, tabCmsBtn].forEach(btn => {
      if (!btn) return;
      btn.style.background = '#ffffff';
      btn.style.color = 'var(--text-secondary)';
      btn.style.border = '1px solid var(--border-light)';
      btn.style.boxShadow = 'none';
    });

    [submissionsView, inquiriesView, cmsView].forEach(view => {
      if (view) view.style.display = 'none';
    });

    if (activeTab === 'submissions' && submissionsView && tabSubmissionsBtn) {
      submissionsView.style.display = 'block';
      tabSubmissionsBtn.style.background = 'var(--royal-blue)';
      tabSubmissionsBtn.style.color = '#ffffff';
      tabSubmissionsBtn.style.border = 'none';
      tabSubmissionsBtn.style.boxShadow = '0 4px 10px rgba(37,99,235,0.2)';
    } else if (activeTab === 'inquiries' && inquiriesView && tabInquiriesBtn) {
      inquiriesView.style.display = 'block';
      tabInquiriesBtn.style.background = 'var(--royal-blue)';
      tabInquiriesBtn.style.color = '#ffffff';
      tabInquiriesBtn.style.border = 'none';
      tabInquiriesBtn.style.boxShadow = '0 4px 10px rgba(37,99,235,0.2)';
    } else if (activeTab === 'cms' && cmsView && tabCmsBtn) {
      cmsView.style.display = 'block';
      tabCmsBtn.style.background = 'linear-gradient(135deg, #1e3a8a, #d97706)';
      tabCmsBtn.style.color = '#ffffff';
      tabCmsBtn.style.border = 'none';
      tabCmsBtn.style.boxShadow = '0 4px 12px rgba(217,119,6,0.25)';
      loadCmsData();
    }
  }

  tabSubmissionsBtn?.addEventListener('click', () => switchMainTab('submissions'));
  tabInquiriesBtn?.addEventListener('click', () => switchMainTab('inquiries'));
  tabCmsBtn?.addEventListener('click', () => switchMainTab('cms'));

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
    });
  });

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

  // 1. Fetch & Hydrate All CMS Data
  async function loadCmsData() {
    try {
      const res = await fetch('/api/admin/cms');
      if (!res.ok) throw new Error('Failed to load CMS data');
      currentCms = await res.json();
      hydrateLayoutSections(currentCms.homepage_sections || []);
      hydrateAnnouncement(currentCms.announcement || {});
      hydrateHero(currentCms.hero || {});
      hydrateBio(currentCms.bio || {});
      hydratePrograms(currentCms.programs || []);
      hydrateContact(currentCms.contact || {});
    } catch (err) {
      console.error(err);
      showCmsToast('Could not load website CMS settings', 'error');
    }
  }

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

  // 4. Hero & Positioning Editor
  function hydrateHero(data) {
    if (document.getElementById('heroTitle')) document.getElementById('heroTitle').value = data.title || '';
    if (document.getElementById('heroSubtitle')) document.getElementById('heroSubtitle').value = data.subtitle || '';
    if (document.getElementById('heroPrimaryCtaLabel')) document.getElementById('heroPrimaryCtaLabel').value = data.primary_cta_label || '';
    if (document.getElementById('heroPrimaryCtaLink')) document.getElementById('heroPrimaryCtaLink').value = data.primary_cta_link || '';
    if (document.getElementById('heroSecondaryCtaLabel')) document.getElementById('heroSecondaryCtaLabel').value = data.secondary_cta_label || '';
    if (document.getElementById('heroSecondaryCtaLink')) document.getElementById('heroSecondaryCtaLink').value = data.secondary_cta_link || '';
    if (document.getElementById('heroTagline')) document.getElementById('heroTagline').value = data.tagline_credentials || '';
    if (document.getElementById('heroStatLearners')) document.getElementById('heroStatLearners').value = data.stat_learners || '';
    if (document.getElementById('heroStatDin')) document.getElementById('heroStatDin').value = data.stat_director_din || '';
  }

  document.getElementById('saveHeroBtn')?.addEventListener('click', async () => {
    const payload = {
      title: document.getElementById('heroTitle')?.value || '',
      subtitle: document.getElementById('heroSubtitle')?.value || '',
      primary_cta_label: document.getElementById('heroPrimaryCtaLabel')?.value || '',
      primary_cta_link: document.getElementById('heroPrimaryCtaLink')?.value || '',
      secondary_cta_label: document.getElementById('heroSecondaryCtaLabel')?.value || '',
      secondary_cta_link: document.getElementById('heroSecondaryCtaLink')?.value || '',
      tagline_credentials: document.getElementById('heroTagline')?.value || '',
      stat_learners: document.getElementById('heroStatLearners')?.value || '',
      stat_learners_label: 'Learners & Video Viewers',
      stat_director_din: document.getElementById('heroStatDin')?.value || '',
      photo_url: currentCms?.hero?.photo_url || '/static/img/tushar_dodia/hero_avatar.jpg'
    };

    try {
      const res = await fetch('/api/admin/cms/section/hero', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error('Save failed');
      showCmsToast('Hero & Positioning updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to update hero section', 'error');
    }
  });

  // 5. Philosophy & Bio Editor
  function hydrateBio(data) {
    if (document.getElementById('bioHeading')) document.getElementById('bioHeading').value = data.heading || '';
    if (document.getElementById('bioQuote')) document.getElementById('bioQuote').value = data.quote || '';
    if (document.getElementById('bioP1')) document.getElementById('bioP1').value = data.summary_p1 || '';
    if (document.getElementById('bioP2')) document.getElementById('bioP2').value = data.summary_p2 || '';
  }

  document.getElementById('saveBioBtn')?.addEventListener('click', async () => {
    const payload = {
      heading: document.getElementById('bioHeading')?.value || '',
      quote: document.getElementById('bioQuote')?.value || '',
      summary_p1: document.getElementById('bioP1')?.value || '',
      summary_p2: document.getElementById('bioP2')?.value || ''
    };

    try {
      const res = await fetch('/api/admin/cms/section/bio', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) throw new Error('Save failed');
      showCmsToast('Philosophy & Bio updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to update bio', 'error');
    }
  });

  // 6. Programs & Pricing Editor
  let programsState = [];

  function hydratePrograms(programs) {
    programsState = JSON.parse(JSON.stringify(programs || []));
    renderProgramsList();
  }

  function renderProgramsList() {
    const container = document.getElementById('programsListContainer');
    if (!container) return;
    container.innerHTML = '';

    programsState.forEach((p, idx) => {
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
          <div style="display:flex; align-items:center; gap:10px;">
            <span style="background:var(--royal-navy); color:#ffffff; font-weight:800; font-size:0.75rem; padding:3px 10px; border-radius:4px;">#${idx + 1}</span>
            <input type="text" class="prog-title form-input" value="${p.title || ''}" placeholder="Program Title" style="font-weight:800; font-size:1rem; width:320px;">
          </div>
          <div style="display:flex; gap:10px; align-items:center;">
            <label style="display:flex; align-items:center; gap:6px; font-size:0.82rem; font-weight:700;">
              <input type="checkbox" class="prog-active" ${p.is_active ? 'checked' : ''} style="width:16px; height:16px; accent-color:var(--royal-blue);">
              <span>Active</span>
            </label>
            <button type="button" class="btn-del-prog" data-idx="${idx}" style="background:#fee2e2; color:#b91c1c; border:none; border-radius:6px; padding:6px 12px; font-size:0.8rem; font-weight:700; cursor:pointer;">
              <i class="fa-solid fa-trash"></i> Delete
            </button>
          </div>
        </div>

        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap:12px; margin-bottom:12px;">
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Category Badge</label>
            <input type="text" class="prog-category form-input" value="${p.category || ''}" placeholder="e.g. Corporate & BFSI">
          </div>
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Fee / Pricing (₹)</label>
            <input type="text" class="prog-fee form-input" value="${p.fee || ''}" placeholder="e.g. ₹35,000">
          </div>
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Duration</label>
            <input type="text" class="prog-duration form-input" value="${p.duration || ''}" placeholder="e.g. Full Day (6 Hours)">
          </div>
          <div>
            <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Target Audience</label>
            <input type="text" class="prog-audience form-input" value="${p.audience || ''}" placeholder="e.g. Bank Directors & CEOs">
          </div>
        </div>

        <div>
          <label style="font-size:0.75rem; font-weight:700; color:#64748b; display:block; margin-bottom:4px;">Features / Curriculum Highlights (1 per line)</label>
          <textarea class="prog-features form-textarea" rows="3" placeholder="Enter feature highlights, each on a new line">${(p.features || []).join('\n')}</textarea>
        </div>
      `;

      // Event listeners for this card
      card.querySelector('.btn-del-prog').addEventListener('click', () => {
        if (confirm(`Delete program "${p.title}"?`)) {
          programsState.splice(idx, 1);
          renderProgramsList();
        }
      });

      container.appendChild(card);
    });
  }

  // Add New Program Button
  document.getElementById('addNewProgramBtn')?.addEventListener('click', () => {
    programsState.push({
      id: 'custom_' + Date.now(),
      title: 'New Executive Program',
      category: 'Executive Mentorship',
      fee: '₹25,000',
      duration: 'Half Day',
      audience: 'Leaders & Professionals',
      features: ['Personalized Framework', 'Strategic Blueprint', 'Executive Debrief'],
      cta_label: 'Consult with Tushar Sir',
      cta_link: 'https://wa.me/917741823212',
      is_active: true,
      order_index: programsState.length + 1
    });
    renderProgramsList();
  });

  // Save All Programs Button
  document.getElementById('saveProgramsBtn')?.addEventListener('click', async () => {
    const container = document.getElementById('programsListContainer');
    if (!container) return;
    const cards = container.querySelectorAll('.program-edit-card');

    const updated = [];
    cards.forEach((c, idx) => {
      const orig = programsState[idx] || {};
      const featuresRaw = c.querySelector('.prog-features').value || '';
      const features = featuresRaw.split('\n').map(s => s.trim()).filter(Boolean);

      updated.push({
        id: orig.id || ('prog_' + idx),
        title: c.querySelector('.prog-title').value || 'Untitled',
        category: c.querySelector('.prog-category').value || '',
        fee: c.querySelector('.prog-fee').value || '',
        duration: c.querySelector('.prog-duration').value || '',
        audience: c.querySelector('.prog-audience').value || '',
        features: features,
        cta_label: orig.cta_label || 'Book Workshop',
        cta_link: orig.cta_link || 'https://wa.me/917741823212',
        is_active: c.querySelector('.prog-active').checked,
        order_index: idx + 1
      });
    });

    try {
      const res = await fetch('/api/admin/cms/section/programs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updated)
      });
      if (!res.ok) throw new Error('Save failed');
      programsState = updated;
      showCmsToast('Programs & Pricing updated & live!', 'success');
    } catch (err) {
      showCmsToast('Failed to save programs', 'error');
    }
  });

  // 7. Contact Coordinates Editor
  function hydrateContact(data) {
    if (document.getElementById('contactPhone')) document.getElementById('contactPhone').value = data.phone || '';
    if (document.getElementById('contactWhatsapp')) document.getElementById('contactWhatsapp').value = data.whatsapp || '';
    if (document.getElementById('contactEmail')) document.getElementById('contactEmail').value = data.email || '';
    if (document.getElementById('contactAddress')) document.getElementById('contactAddress').value = data.address || '';
    if (document.getElementById('contactDin')) document.getElementById('contactDin').value = data.director_din || '';
    if (document.getElementById('contactYoutube')) document.getElementById('contactYoutube').value = data.youtube_channel || '';
    if (document.getElementById('contactInstagram')) document.getElementById('contactInstagram').value = data.instagram_handle || '';
    if (document.getElementById('contactLinkedin')) document.getElementById('contactLinkedin').value = data.linkedin_profile || '';
  }

  document.getElementById('saveContactBtn')?.addEventListener('click', async () => {
    const payload = {
      phone: document.getElementById('contactPhone')?.value || '',
      whatsapp: document.getElementById('contactWhatsapp')?.value || '',
      email: document.getElementById('contactEmail')?.value || '',
      address: document.getElementById('contactAddress')?.value || '',
      director_din: document.getElementById('contactDin')?.value || '',
      youtube_channel: document.getElementById('contactYoutube')?.value || '',
      instagram_handle: document.getElementById('contactInstagram')?.value || '',
      linkedin_profile: document.getElementById('contactLinkedin')?.value || '',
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

});
