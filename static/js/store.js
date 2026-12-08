/**
 * Chronova Luxury Store - Interactive Catalog Controller
 * Handles Public Browsing, Client-Side Filters, Protected Action Interception, Modals
 */

document.addEventListener('DOMContentLoaded', () => {

    const csrfToken = getCookie('csrftoken');

    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    // -------------------------------------------------------------
    // Toast Notification System
    // -------------------------------------------------------------
    const toast = document.getElementById('storeToast');
    const toastMsg = document.getElementById('storeToastMsg');
    let toastTimer = null;

    function showStoreToast(message, isGold = true) {
        const t = toast || document.getElementById('storeToast');
        const tm = toastMsg || document.getElementById('storeToastMsg');
        if (!t || !tm) return;
        tm.textContent = message;
        t.classList.add('active');
        if (toastTimer) clearTimeout(toastTimer);
        toastTimer = setTimeout(() => {
            t.classList.remove('active');
        }, 3500);
    }
    window.showStoreToast = showStoreToast;

    // -------------------------------------------------------------
    // Protected Action (Login Required) Modal
    // -------------------------------------------------------------
    const authPromptModal = document.getElementById('authPromptModal');
    const btnCloseAuthPrompt = document.getElementById('btnCloseAuthPrompt');
    const btnCancelPrompt = document.getElementById('btnCancelPrompt');

    function openAuthPromptModal(customNotice = null) {
        const modal = authPromptModal || document.getElementById('authPromptModal');
        if (!modal) return;
        const descEl = modal.querySelector('.auth-prompt-desc');
        if (descEl && customNotice) {
            descEl.textContent = customNotice;
        }
        modal.classList.add('active');
    }
    window.openAuthPromptModal = openAuthPromptModal;

    function closeAuthPromptModal() {
        if (!authPromptModal) return;
        authPromptModal.classList.remove('active');
    }

    if (btnCloseAuthPrompt) btnCloseAuthPrompt.addEventListener('click', closeAuthPromptModal);
    if (btnCancelPrompt) btnCancelPrompt.addEventListener('click', closeAuthPromptModal);

    // -------------------------------------------------------------
    // Add to Cart Handlers (Direct Card Buttons if present)
    // -------------------------------------------------------------
    document.querySelectorAll('.btn-card-cart:not(#qvAddToCartBtn)').forEach(btn => {
        btn.addEventListener('click', async (e) => {
            e.preventDefault();
            const watchId = btn.getAttribute('data-watch-id');
            const watchName = btn.getAttribute('data-watch-name');

            btn.disabled = true;
            const originalText = btn.innerHTML;
            btn.innerHTML = `<span>Adding...</span>`;

            try {
                const res = await fetch(`/api/cart/add/${watchId}/`, {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': csrfToken,
                        'X-Requested-With': 'XMLHttpRequest'
                    }
                });

                if (res.status === 401) {
                    // Not signed in -> Prompt signup modal!
                    openAuthPromptModal(`Please sign in or create an account to add "${watchName}" to your cart.`);
                    return;
                }

                let data;
                try {
                    data = await res.json();
                } catch (jsonErr) {
                    showStoreToast('Server error while adding to cart. Please try again.');
                    return;
                }
                if (data.success) {
                    showStoreToast(data.message || `"${watchName}" added to your cart.`);
                    const navCart = document.getElementById('navCartCount');
                    if (navCart) navCart.textContent = data.cart_count;
                } else {
                    showStoreToast(data.message || 'Unable to add watch to cart.');
                }
            } catch (err) {
                console.error(err);
                showStoreToast('Connection error. Please check your network and try again.');
            } finally {
                btn.disabled = false;
                btn.innerHTML = originalText;
            }
        });
    });

    // -------------------------------------------------------------
    // Wishlist Heart Handlers (Public vs Authenticated)
    // -------------------------------------------------------------
    document.querySelectorAll('.card-wishlist-btn').forEach(btn => {
        btn.addEventListener('click', async (e) => {
            e.preventDefault();
            e.stopPropagation();
            const watchId = btn.getAttribute('data-watch-id');
            const watchName = btn.getAttribute('data-watch-name');

            try {
                const res = await fetch(`/api/wishlist/toggle/${watchId}/`, {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': csrfToken,
                        'X-Requested-With': 'XMLHttpRequest'
                    }
                });

                if (res.status === 401) {
                    // Not signed in -> Prompt signup modal!
                    openAuthPromptModal(`Please sign in or create an account to save "${watchName}" to your wishlist.`);
                    return;
                }

                const data = await res.json();
                if (data.success) {
                    if (data.is_wishlisted) {
                        btn.classList.add('active');
                        // Fill SVG heart
                        const svg = btn.querySelector('svg');
                        if (svg) svg.setAttribute('fill', '#EF4444');
                    } else {
                        btn.classList.remove('active');
                        const svg = btn.querySelector('svg');
                        if (svg) svg.setAttribute('fill', 'none');
                    }

                    showStoreToast(data.message);
                    const navWishlist = document.getElementById('navWishlistCount');
                    if (navWishlist) navWishlist.textContent = data.wishlist_count;
                }
            } catch (err) {
                console.error(err);
                showStoreToast('Unable to update wishlist.');
            }
        });
    });

    // -------------------------------------------------------------
    // Product Detail Page (PDP) Actions
    // -------------------------------------------------------------
    // Note: PDP Add to Cart and Quantity Upgrade Controller is managed dynamically on watch_detail.html

    const pdpWishlistBtn = document.getElementById('pdpWishlistBtn');
    if (pdpWishlistBtn) {
        pdpWishlistBtn.addEventListener('click', async () => {
            const watchId = pdpWishlistBtn.getAttribute('data-watch-id');
            const watchName = pdpWishlistBtn.getAttribute('data-watch-name');
            const wishlistText = document.getElementById('pdpWishlistText');

            try {
                const res = await fetch(`/api/wishlist/toggle/${watchId}/`, {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': csrfToken,
                        'X-Requested-With': 'XMLHttpRequest'
                    }
                });

                if (res.status === 401) {
                    openAuthPromptModal(`Please sign in or create an account to save "${watchName}" to your wishlist.`);
                    return;
                }

                const data = await res.json();
                if (data.success) {
                    const svg = pdpWishlistBtn.querySelector('svg');
                    if (data.is_wishlisted) {
                        pdpWishlistBtn.classList.add('active');
                        if (svg) svg.setAttribute('fill', '#EF4444');
                        if (wishlistText) wishlistText.textContent = 'Saved to Wishlist';
                    } else {
                        pdpWishlistBtn.classList.remove('active');
                        if (svg) svg.setAttribute('fill', 'none');
                        if (wishlistText) wishlistText.textContent = 'Add to Wishlist';
                    }
                    showStoreToast(data.message);
                    const navWishlist = document.getElementById('navWishlistCount');
                    if (navWishlist) navWishlist.textContent = data.wishlist_count;
                }
            } catch (err) {
                console.error(err);
                showStoreToast('Unable to update wishlist.');
            }
        });
    }

    // -------------------------------------------------------------
    // Real-Time Search & Category Filter
    // -------------------------------------------------------------
    const searchInputs = document.querySelectorAll('#navSearchInput, #catalogSearchInput');
    const watchCards = document.querySelectorAll('.watch-card');
    const resultsCountEl = document.getElementById('resultsCount');

    searchInputs.forEach(input => {
        input.addEventListener('input', () => {
            const query = input.value.toLowerCase().trim();
            let visibleCount = 0;

            watchCards.forEach(card => {
                const name = (card.getAttribute('data-name') || '').toLowerCase();
                const category = (card.getAttribute('data-category') || '').toLowerCase();
                const collection = (card.getAttribute('data-collection') || '').toLowerCase();
                const specs = (card.getAttribute('data-specs') || '').toLowerCase();

                const matches = name.includes(query) ||
                                collection.includes(query) ||
                                category.includes(query) ||
                                specs.includes(query);
                if (matches) {
                    card.style.display = 'flex';
                    visibleCount++;
                } else {
                    card.style.display = 'none';
                }
            });

            if (resultsCountEl) {
                resultsCountEl.textContent = `Showing ${visibleCount} bespoke timepieces`;
            }
        });
    });

    // Sort Dropdown
    const sortSelect = document.getElementById('sortSelect');
    if (sortSelect) {
        sortSelect.addEventListener('change', () => {
            const currentUrl = new URL(window.location.href);
            currentUrl.searchParams.set('sort', sortSelect.value);
            window.location.href = currentUrl.toString();
        });
    }

    // Close modals on Escape key
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            closeAuthPromptModal();
        }
    });

    // Close modals on background overlay click
    if (authPromptModal) {
        authPromptModal.addEventListener('click', (e) => {
            if (e.target === authPromptModal) {
                authPromptModal.classList.remove('active');
            }
        });
    }

});
