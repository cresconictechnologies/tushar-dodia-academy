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

      if (targetId === 'panelMedia') {
        loadAdminVideos();
      }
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
      hydratePhilosophy(currentCms.philosophy || {});
      hydrateAbout(currentCms.about_page || {});
      hydrateServices(currentCms.services_page || {});
      hydrateAssessment(currentCms.assessment_section || {});
      hydrateMedia(currentCms.videos_page || {}, currentCms.gallery_page || {});
      hydrateContact(currentCms.contact || {});
      hydrateFooter(currentCms.footer || {});
      loadAdminVideos();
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

});
