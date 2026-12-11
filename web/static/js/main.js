// Main Frontend Interactions & Motion Logic

document.addEventListener('DOMContentLoaded', () => {
  // Mobile Nav Drawer Toggle
  const toggleBtn = document.querySelector('.mobile-menu-toggle');
  const mobileDrawer = document.getElementById('mobileNavDrawer');

  if (toggleBtn && mobileDrawer) {
    const closeDrawer = () => {
      mobileDrawer.classList.remove('open');
      toggleBtn.setAttribute('aria-expanded', 'false');
    };
    toggleBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      const willOpen = !mobileDrawer.classList.contains('open');
      mobileDrawer.classList.toggle('open', willOpen);
      toggleBtn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    });
    mobileDrawer.querySelectorAll('a').forEach(a => a.addEventListener('click', closeDrawer));
    document.addEventListener('click', (e) => {
      if (mobileDrawer.classList.contains('open') && !mobileDrawer.contains(e.target) && !toggleBtn.contains(e.target)) {
        closeDrawer();
      }
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && mobileDrawer.classList.contains('open')) closeDrawer();
    });
  }

  // Animate Metric Counters
  const countElements = document.querySelectorAll('.counter-val');
  if ('IntersectionObserver' in window && countElements.length > 0) {
    const observer = new IntersectionObserver((entries, obs) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          const target = entry.target;
          const endValue = parseInt(target.getAttribute('data-target') || '0', 10);
          const duration = 1800;
          const startTime = performance.now();
          
          const updateCounter = (currentTime) => {
            const elapsed = currentTime - startTime;
            const progress = Math.min(elapsed / duration, 1);
            const easeProgress = 1 - Math.pow(1 - progress, 3); // Ease out cubic
            const currentCount = Math.floor(easeProgress * endValue);
            target.textContent = currentCount.toLocaleString();
            
            if (progress < 1) {
              requestAnimationFrame(updateCounter);
            } else {
              target.textContent = endValue.toLocaleString() + (target.getAttribute('data-suffix') || '');
            }
          };
          
          requestAnimationFrame(updateCounter);
          obs.unobserve(target);
        }
      });
    }, { threshold: 0.2 });

    countElements.forEach(el => observer.observe(el));
  }

  // Sticky Navbar scroll elevation
  const navbarEl = document.querySelector('.navbar');
  if (navbarEl) {
    const syncNavScroll = () => {
      navbarEl.classList.toggle('scrolled', window.scrollY > 24);
    };
    syncNavScroll();
    window.addEventListener('scroll', syncNavScroll, { passive: true });
  }

  // Register GSAP animations if available (respect reduced motion)
  const prefersReducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (typeof gsap !== 'undefined' && !prefersReducedMotion) {
    if (document.querySelector('.hero-title')) {
      if (document.querySelector('.hero-pill-tag')) gsap.from('.hero-pill-tag', { opacity: 0, y: -16, duration: 0.7, delay: 0.1, ease: 'power3.out' });
      gsap.from('.hero-title', { opacity: 0, y: 26, duration: 0.85, delay: 0.2, ease: 'power3.out' });
      if (document.querySelector('.hero-desc')) gsap.from('.hero-desc', { opacity: 0, y: 18, duration: 0.8, delay: 0.35, ease: 'power3.out' });
      if (document.querySelector('.hero-btn-group')) gsap.from('.hero-btn-group', { opacity: 0, y: 16, duration: 0.75, delay: 0.5, ease: 'power3.out' });
      if (document.querySelector('.hero-cred-strip')) gsap.from('.hero-cred-strip .cred-item', { opacity: 0, y: 12, stagger: 0.08, duration: 0.6, delay: 0.6, ease: 'power2.out' });
      if (document.querySelector('.hero-image-wrapper')) gsap.from('.hero-image-wrapper', { opacity: 0, scale: 0.96, duration: 0.95, delay: 0.25, ease: 'power3.out' });
      if (document.querySelector('.hero-floating-badge')) gsap.from('.hero-floating-badge', { opacity: 0, x: -24, duration: 0.8, delay: 0.7, ease: 'back.out(1.6)' });
    }

    if (typeof ScrollTrigger !== 'undefined') {
      ScrollTrigger.refresh();
      const revealSelectors = ['.pillar-card', '.service-card', '.wisdom-card', '.mosaic-item', '.video-card', '.reveal-card'];
      const animateReveal = (el, i) => {
        gsap.fromTo(
          el,
          { y: 18 },
          {
            scrollTrigger: { trigger: el, start: 'top 92%', once: true },
            y: 0,
            duration: 0.55,
            delay: (i % 3) * 0.06,
            ease: 'power2.out',
            clearProps: 'transform'
          }
        );
      };
      revealSelectors.forEach((sel) => {
        gsap.utils.toArray(sel).forEach(animateReveal);
      });
    }
  }

  // Upcoming Event Pop-up Poster Modal
  const popupModal = document.getElementById('publicEventPopupModal');
  if (popupModal) {
    const version = popupModal.getAttribute('data-version') || '1';
    const frequency = popupModal.getAttribute('data-frequency') || 'once_per_session';
    const dismissKey = `dodia_event_popup_dismissed_${version}`;
    const shouldSkip = frequency === 'once_per_session' && sessionStorage.getItem(dismissKey) === '1';

    function closePublicEventPopup() {
      popupModal.style.display = 'none';
      document.body.style.overflow = '';
      if (frequency === 'once_per_session') {
        try {
          sessionStorage.setItem(dismissKey, '1');
        } catch (e) {}
      }
    }

    if (!shouldSkip) {
      setTimeout(() => {
        popupModal.style.display = 'flex';
        document.body.style.overflow = 'hidden';
      }, 450);
    }

    document.getElementById('closePublicEventPopupBtn')?.addEventListener('click', closePublicEventPopup);
    document.getElementById('dismissPublicEventPopupLink')?.addEventListener('click', closePublicEventPopup);
    popupModal.addEventListener('click', (e) => {
      if (e.target === popupModal) closePublicEventPopup();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && popupModal.style.display === 'flex') {
        closePublicEventPopup();
      }
    });
  }
});
