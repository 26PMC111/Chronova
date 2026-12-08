/**
 * Chronova Universal Form & Textbox Validation Engine
 *
 * Enforces real-time format validation, live character filtering, and instant custom error messages
 * across all textboxes in the entire project (Address Add/Edit, Checkout, Profile, Admin Forms, etc.)
 * matching the luxury registration design pattern.
 *
 * When a user leaves a textbox (blur, focusout, or clicks the next textbox), if the field has whitespace,
 * invalid format, or is required and incomplete, the error is immediately displayed under the previous box
 * without waiting for the final form submit button.
 */
(function () {
  'use strict';

  // Exclude auth pages (register & login) which use dedicated auth.js controller
  if (
    document.body && (
      document.body.classList.contains('auth-page') ||
      document.getElementById('registerForm') ||
      document.getElementById('loginForm')
    )
  ) {
    return;
  }

  // Inject luxury error styles & animations
  const styleEl = document.createElement('style');
  styleEl.textContent = `
    .chronova-invalid-input {
      border-color: #EF4444 !important;
      box-shadow: 0 0 10px rgba(239, 68, 68, 0.45) !important;
      background: rgba(30, 10, 10, 0.6) !important;
      transition: border-color 0.2s ease, box-shadow 0.2s ease, background 0.2s ease !important;
    }
    .chronova-field-error {
      color: #FCA5A5 !important;
      font-size: 0.78rem !important;
      margin-top: 0.35rem !important;
      display: flex !important;
      align-items: center !important;
      gap: 5px !important;
      animation: chronovaShake 0.3s cubic-bezier(0.16, 1, 0.3, 1) !important;
      font-weight: 500 !important;
      pointer-events: none !important;
      user-select: none !important;
      line-height: 1.3 !important;
    }
    .chronova-field-error::before {
      content: '⚠️';
      font-size: 0.8rem;
      flex-shrink: 0;
    }
    @keyframes chronovaShake {
      0%, 100% { transform: translateX(0); }
      20%, 60% { transform: translateX(-4px); }
      40%, 80% { transform: translateX(4px); }
    }
    .chronova-validation-floating-toast {
      position: fixed;
      top: 24px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 99999999;
      background: rgba(24, 10, 12, 0.96);
      border: 1px solid rgba(239, 68, 68, 0.65);
      color: #FCA5A5;
      padding: 0.65rem 1.4rem;
      border-radius: 9999px;
      font-size: 0.88rem;
      font-weight: 600;
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.8), 0 0 20px rgba(239, 68, 68, 0.35);
      backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px);
      display: inline-flex;
      align-items: center;
      gap: 10px;
      animation: chronovaToastDrop 0.35s cubic-bezier(0.16, 1, 0.3, 1);
      max-width: 90vw;
      text-align: center;
    }
    @keyframes chronovaToastDrop {
      from { opacity: 0; transform: translate(-50%, -20px) scale(0.95); }
      to { opacity: 1; transform: translate(-50%, 0) scale(1); }
    }
  `;
  document.head.appendChild(styleEl);

  let activeToastTimer = null;
  function showToast(message) {
    const existing = document.getElementById('chronovaValidationToast');
    if (existing) existing.remove();
    if (activeToastTimer) clearTimeout(activeToastTimer);

    const toast = document.createElement('div');
    toast.id = 'chronovaValidationToast';
    toast.className = 'chronova-validation-floating-toast';
    toast.innerHTML = `
      <span style="font-size: 0.95rem;">⚠️</span>
      <span>${message}</span>
      <button type="button" onclick="this.parentElement.remove()" style="background: transparent; border: none; color: inherit; font-size: 1.2rem; cursor: pointer; padding: 0 0 0 0.4rem; line-height: 1; opacity: 0.7;">&times;</button>
    `;
    document.body.appendChild(toast);

    activeToastTimer = setTimeout(() => {
      if (toast && toast.parentElement) {
        toast.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
        toast.style.opacity = '0';
        toast.style.transform = 'translate(-50%, -15px)';
        setTimeout(() => toast.remove(), 400);
      }
    }, 4500);
  }

  function clearError(input) {
    if (!input) return;
    input.classList.remove('chronova-invalid-input');
    const container = input.parentElement;
    if (container) {
      const errBadges = container.querySelectorAll('.chronova-field-error');
      errBadges.forEach(b => b.remove());
      if (container.parentElement) {
        const outerBadges = container.parentElement.querySelectorAll(':scope > .chronova-field-error');
        outerBadges.forEach(b => b.remove());
      }
    }
  }

  function setError(input, message) {
    if (!input) return;
    clearError(input);
    input.classList.add('chronova-invalid-input');

    const errBadge = document.createElement('div');
    errBadge.className = 'chronova-field-error';
    errBadge.textContent = message;

    const parent = input.parentElement;
    if (parent) {
      const computed = window.getComputedStyle(parent);
      if (computed.display === 'flex' && computed.flexDirection === 'row') {
        if (parent.nextSibling) {
          parent.parentNode.insertBefore(errBadge, parent.nextSibling);
        } else {
          parent.parentNode.appendChild(errBadge);
        }
        return;
      }
    }

    if (input.nextSibling) {
      input.parentNode.insertBefore(errBadge, input.nextSibling);
    } else {
      input.parentNode.appendChild(errBadge);
    }
  }

  // Regex Patterns
  const REGEX_NAME = /^[a-zA-Z\s]+$/;
  const REGEX_ALPHA_PUNCT = /^[a-zA-Z\s-]+$/;
  const REGEX_EMAIL = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
  const REGEX_SKU = /^CRN-[A-Z0-9]+(-[A-Z0-9]+)+$/;
  const REGEX_PHONE_10 = /^\d{10}$/;
  const REGEX_PIN_6 = /^\d{6}$/;

  // Critical field names that must never be empty or whitespace-only
  const ALWAYS_REQUIRED_NAMES = new Set([
    'name',
    'full_name',
    'first_name',
    'username',
    'username_or_email',
    'email',
    'phone',
    'phone_number',
    'password',
    'confirm_password',
    'street_address',
    'shipping_address',
    'city',
    'postal_code',
    'model_number',
    'modelnumberinput',
    'description',
    'price',
    'watchbasepriceinput',
    'comment',
    'title',
    'sku',
    'addvarsku',
    'editvarsku',
    'editvarname',
    'editvardial',
    'editvarstrap',
    'dial_color',
    'strap_type',
    'movement',
    'case_material',
    'code',
    'discount_percentage',
    'address_line_1',
    'recipient_name',
    'add_full_name',
    'edit_full_name',
    'add_phone_number',
    'edit_phone_number',
    'add_street_address',
    'edit_street_address',
    'add_city',
    'edit_city',
    'add_postal_code',
    'edit_postal_code'
  ]);

  function isFieldRequired(input) {
    if (!input || input.disabled || input.readOnly || input.type === 'hidden') return false;
    if (input.type === 'search' || input.name === 'q' || input.name === 'search') return false;
    if (input.getAttribute('data-optional') === 'true') return false;
    if (input.hasAttribute('required') || input.required) return true;
    if (input.getAttribute('aria-required') === 'true') return true;
    if (input.classList.contains('required') || input.classList.contains('required-field')) return true;

    const key = (input.name || input.id || '').toLowerCase();
    for (const reqName of ALWAYS_REQUIRED_NAMES) {
      if (key === reqName || key.endsWith('_' + reqName) || key.startsWith(reqName + '_') || key.includes(reqName)) return true;
    }
    return false;
  }

  function getFieldType(input) {
    const key = (input.name || input.id || '').toLowerCase();
    const type = (input.type || '').toLowerCase();

    // 1. Phone number fields
    if (type === 'tel' || key.includes('phone') || key.includes('mobile')) {
      return 'phone';
    }

    // 2. PIN / Postal code fields
    if (key.includes('postal') || key.includes('pincode') || key.includes('pin_code') || key.includes('zip')) {
      return 'pincode';
    }

    // 3. Name fields
    if (
      key === 'full_name' || key === 'first_name' || key === 'last_name' ||
      key === 'fullname' || key === 'firstname' || key === 'lastname' ||
      key === 'add_full_name' || key === 'edit_full_name' || key === 'recipient_name'
    ) {
      return 'name';
    }

    // 4. City fields
    if (key === 'city' || key === 'add_city' || key === 'edit_city') {
      return 'city';
    }

    // 5. State fields
    if (key === 'state' || key === 'add_state' || key === 'edit_state') {
      return 'state';
    }

    // 6. Street Address fields
    if (
      key === 'street_address' || key === 'shipping_address' || key === 'address' ||
      key === 'add_street_address' || key === 'edit_street_address'
    ) {
      return 'street';
    }

    // 7. Email fields
    if (type === 'email' || key.includes('email')) {
      return 'email';
    }

    // 8. Model / SKU fields
    if (key.includes('model_number') || key.includes('modelnumber') || key.includes('sku') || key === 'addvarsku' || key === 'editvarsku') {
      return 'sku_model';
    }

    // 9. Pricing fields
    if (type === 'number' || key === 'price' || key.includes('price')) {
      return 'price';
    }

    // 10. Stock fields
    if (key === 'stock') {
      return 'stock';
    }

    // 11. Alphabetic specification fields
    if (key === 'dial_color' || key === 'strap_type' || key === 'movement' || key === 'case_material' || key === 'strap_material') {
      return 'text_alpha';
    }

    // 12. General text / title / description
    if (key === 'name' || key === 'title' || key === 'code' || key === 'description' || key === 'comment' || key === 'tagline') {
      return 'generic_text';
    }

    return 'generic';
  }

  /**
   * Universal format validator for any input element
   * @param {HTMLElement} input - Input or Textarea
   * @param {boolean} isLive - True if actively typing (oninput)
   * @param {boolean} notify - True to trigger top floating toast if invalid
   * @returns {boolean} - True if valid, false if invalid
   */
  function validateField(input, isLive = false, notify = false) {
    if (!input || input.disabled || input.readOnly || input.type === 'hidden' || input.type === 'submit' || input.type === 'button') {
      return true;
    }

    const rawVal = typeof input.value === 'string' ? input.value : '';
    const trimmed = rawVal.trim();
    const fieldType = getFieldType(input);
    const isReq = isFieldRequired(input);

    // Rule 1: Whitespace-only check across ALL textboxes (triggers live and on blur)
    if (rawVal.length > 0 && trimmed === '') {
      let msg = 'This field cannot contain only spaces.';
      if (fieldType === 'phone') msg = 'Phone Number cannot contain only spaces.';
      else if (fieldType === 'pincode') msg = 'PIN / Postal Code cannot contain only spaces.';
      else if (fieldType === 'name') msg = 'Name cannot contain only spaces.';
      else if (fieldType === 'price') msg = 'Price cannot contain only spaces.';
      else if (fieldType === 'street') msg = 'Street address cannot contain only spaces.';

      setError(input, msg);
      if (notify) showToast(msg);
      return false;
    }

    // Rule 2: Empty check for required fields on blur (when leaving box or moving to next)
    if (trimmed === '') {
      if (!isLive && isReq) {
        let msg = 'This field cannot be empty or contain only spaces.';
        if (fieldType === 'phone') msg = 'Phone Number cannot be empty or contain only spaces.';
        else if (fieldType === 'pincode') msg = 'PIN / Postal Code cannot be empty or contain only spaces.';
        else if (fieldType === 'name') msg = 'Name cannot be empty or contain only spaces.';
        else if (fieldType === 'city') msg = 'City cannot be empty or contain only spaces.';
        else if (fieldType === 'street') msg = 'Street address cannot be empty or contain only spaces.';
        else if (fieldType === 'email') msg = 'Email address cannot be empty or contain only spaces.';
        else if (fieldType === 'sku_model') msg = 'Model/SKU cannot be empty or contain only spaces.';
        else if (fieldType === 'price') msg = 'Price is required.';
        else if (fieldType === 'stock') msg = 'Stock quantity is required.';

        setError(input, msg);
        if (notify) showToast(msg);
        return false;
      }

      if (trimmed === '' && !isReq) {
        clearError(input);
        return true;
      }

      if (isLive) {
        // While actively typing, if user cleared to empty, keep error if required on submit or blur
        return false;
      }
    }

    // Rule 3: Field-specific format enforcement
    switch (fieldType) {
      case 'phone': {
        // Reject letters / symbols
        if (/[^\d\s]/.test(rawVal)) {
          setError(input, 'Phone Number must contain only digits (no letters or symbols).');
          if (notify) showToast('Phone Number must contain only digits (no letters or symbols).');
          return false;
        }

        const digitsOnly = rawVal.replace(/\D/g, '');
        if (digitsOnly.length > 10) {
          input.value = digitsOnly.slice(0, 10);
        }

        const currentDigits = input.value.replace(/\D/g, '');
        if (currentDigits.length < 10) {
          const msg = isLive
            ? `Phone Number must contain exactly 10 digits (${currentDigits.length}/10 entered).`
            : `Phone Number must contain exactly 10 digits only.`;
          setError(input, msg);
          if (notify) showToast(msg);
          return false;
        }

        if (!REGEX_PHONE_10.test(currentDigits)) {
          setError(input, 'Phone Number must contain exactly 10 digits only.');
          if (notify) showToast('Phone Number must contain exactly 10 digits only.');
          return false;
        }

        clearError(input);
        return true;
      }

      case 'pincode': {
        // Reject letters / symbols
        if (/[^\d\s]/.test(rawVal)) {
          setError(input, 'PIN / Postal Code must contain only digits (no letters or symbols).');
          if (notify) showToast('PIN / Postal Code must contain only digits (no letters or symbols).');
          return false;
        }

        const digitsOnly = rawVal.replace(/\D/g, '');
        if (digitsOnly.length > 6) {
          input.value = digitsOnly.slice(0, 6);
        }

        const currentDigits = input.value.replace(/\D/g, '');
        if (currentDigits.length < 6) {
          const msg = isLive
            ? `PIN / Postal Code must contain exactly 6 digits (${currentDigits.length}/6 entered).`
            : `PIN / Postal Code must contain exactly 6 digits (e.g. 400001).`;
          setError(input, msg);
          if (notify) showToast(msg);
          return false;
        }

        if (!REGEX_PIN_6.test(currentDigits)) {
          setError(input, 'PIN / Postal Code must contain exactly 6 digits (e.g. 400001).');
          if (notify) showToast('PIN / Postal Code must contain exactly 6 digits (e.g. 400001).');
          return false;
        }

        clearError(input);
        return true;
      }

      case 'name': {
        if (!REGEX_NAME.test(rawVal)) {
          setError(input, 'Full Name must contain only letters and spaces.');
          if (notify) showToast('Full Name must contain only letters and spaces.');
          return false;
        }

        if (!isLive && trimmed.length < 2) {
          setError(input, 'Full Name must be at least 2 characters long.');
          if (notify) showToast('Full Name must be at least 2 characters long.');
          return false;
        }

        clearError(input);
        return true;
      }

      case 'city': {
        if (!REGEX_NAME.test(rawVal)) {
          setError(input, 'City must contain only letters and spaces.');
          if (notify) showToast('City must contain only letters and spaces.');
          return false;
        }

        clearError(input);
        return true;
      }

      case 'state': {
        if (!REGEX_NAME.test(rawVal)) {
          setError(input, 'State must contain only letters and spaces.');
          if (notify) showToast('State must contain only letters and spaces.');
          return false;
        }

        clearError(input);
        return true;
      }

      case 'street': {
        if (!isLive && trimmed.length < 5) {
          setError(input, 'Street Address must be at least 5 characters long.');
          if (notify) showToast('Street Address must be at least 5 characters long.');
          return false;
        }

        clearError(input);
        return true;
      }

      case 'email': {
        if (!isLive || rawVal.includes('@')) {
          if (!REGEX_EMAIL.test(trimmed)) {
            setError(input, 'Please enter a valid email address (e.g. user@domain.com).');
            if (notify) showToast('Please enter a valid email address (e.g. user@domain.com).');
            return false;
          }
        }

        clearError(input);
        return true;
      }

      case 'sku_model': {
        const upper = rawVal.toUpperCase();
        if (input.value !== upper) {
          input.value = upper;
        }

        if (!REGEX_SKU.test(upper)) {
          setError(input, 'Must follow pattern CRN-XXX-YYY (e.g. CRN-APX-SPORT).');
          if (notify) showToast('Must follow pattern CRN-XXX-YYY (e.g. CRN-APX-SPORT).');
          return false;
        }

        // Check uniqueness if sku array is present on page
        const existingSkus = window.existingSkus || window.existingModelNumbers;
        if (Array.isArray(existingSkus) && existingSkus.length > 0) {
          const orig = (input.dataset.originalValue || window.currentEditingSku || window.currentModelNumber || '').toUpperCase();
          if (existingSkus.some(s => s && s.toUpperCase() === upper && s.toUpperCase() !== orig)) {
            setError(input, `SKU/Model "${upper}" already exists. It must be unique.`);
            if (notify) showToast(`SKU/Model "${upper}" already exists. It must be unique.`);
            return false;
          }
        }

        clearError(input);
        return true;
      }

      case 'price': {
        const num = parseFloat(trimmed);
        if (isNaN(num)) {
          setError(input, 'Please enter a valid numeric price.');
          if (notify) showToast('Please enter a valid numeric price.');
          return false;
        }

        const inputName = (input.name || input.id || '').toLowerCase();
        // Check base retail price rule: minimum ₹50,000 for watch form
        if ((inputName === 'price' || input.id === 'watchBasePriceInput') && (document.getElementById('watchForm') || document.getElementById('watchBasePriceInput'))) {
          if (num < 50000) {
            setError(input, 'Base retail price must be at least ₹50,000.00.');
            if (notify) showToast('Base retail price must be at least ₹50,000.00.');
            return false;
          }
        } else if (inputName === 'discount_price' || input.id === 'watchDiscountPriceInput') {
          const baseInp = document.getElementById('watchBasePriceInput') || document.querySelector('input[name="price"]');
          if (baseInp && baseInp.value) {
            const bVal = parseFloat(baseInp.value);
            if (!isNaN(bVal) && num >= bVal) {
              setError(input, 'Discounted price must be less than base retail price.');
              if (notify) showToast('Discounted price must be less than base retail price.');
              return false;
            }
          }
        } else if (num < 0) {
          setError(input, 'Price cannot be negative.');
          if (notify) showToast('Price cannot be negative.');
          return false;
        }

        clearError(input);
        return true;
      }

      case 'stock': {
        const num = parseInt(trimmed, 10);
        if (isNaN(num) || num < 0) {
          setError(input, 'Stock quantity cannot be negative.');
          if (notify) showToast('Stock quantity cannot be negative.');
          return false;
        }

        clearError(input);
        return true;
      }

      case 'text_alpha': {
        if (!REGEX_ALPHA_PUNCT.test(rawVal)) {
          setError(input, 'Must contain only letters, spaces, or hyphens.');
          if (notify) showToast('Must contain only letters, spaces, or hyphens.');
          return false;
        }

        clearError(input);
        return true;
      }

      case 'generic_text': {
        if (!isLive && trimmed.length < 2 && isReq) {
          setError(input, 'Must be at least 2 characters long.');
          if (notify) showToast('Must be at least 2 characters long.');
          return false;
        }

        clearError(input);
        return true;
      }

      default: {
        clearError(input);
        return true;
      }
    }
  }

  // -------------------------------------------------------------
  // Real-Time Event Handlers & Inter-field Focus Transitions
  // -------------------------------------------------------------
  let activeInput = null;

  // Real-time listener: triggers instantly as user types (oninput)
  document.addEventListener('input', function (e) {
    const el = e.target;
    if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {
      activeInput = el;
      validateField(el, true, false);
    }
  }, true);

  // Focus-in listener: when user clicks or tabs into the NEXT textbox,
  // immediately validate the PREVIOUS textbox and show its error!
  document.addEventListener('focusin', function (e) {
    const nextInput = e.target;
    if (activeInput && activeInput !== nextInput && (activeInput.tagName === 'INPUT' || activeInput.tagName === 'TEXTAREA')) {
      validateField(activeInput, false, false);
    }
    if (nextInput && (nextInput.tagName === 'INPUT' || nextInput.tagName === 'TEXTAREA')) {
      activeInput = nextInput;
    }
  }, true);

  // Blur listener: validates format when user leaves field (onblur)
  document.addEventListener('blur', function (e) {
    const el = e.target;
    if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {
      validateField(el, false, false);
    }
  }, true);

  // Focusout listener (bubbles across all form controls)
  document.addEventListener('focusout', function (e) {
    const el = e.target;
    if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {
      validateField(el, false, false);
    }
  }, true);

  // Change listener: triggers when user commits changes / pastes
  document.addEventListener('change', function (e) {
    const el = e.target;
    if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {
      validateField(el, false, false);
    }
  }, true);

  // Prevent submitting via ENTER key if any active input is invalid
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Enter') {
      const el = e.target;
      if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {
        if (el.type === 'submit' || el.type === 'button') return;

        const isValid = validateField(el, false, true);
        if (!isValid) {
          e.preventDefault();
          e.stopPropagation();
          e.stopImmediatePropagation();
          el.focus();
          return false;
        }
      }
    }
  }, true);

  // Form submission interception across ALL forms
  function handleFormSubmit(e) {
    const form = e.target;
    if (!form || form.tagName !== 'FORM') return true;
    if (form.getAttribute('data-skip-validation') === 'true') return true;
    if (form.method && form.method.toLowerCase() === 'get') return true;

    const inputs = form.querySelectorAll(
      'input:not([type="checkbox"]):not([type="radio"]):not([type="file"]):not([type="submit"]):not([type="button"]):not([type="hidden"]), textarea'
    );

    let firstInvalid = null;
    let invalidCount = 0;

    inputs.forEach((input) => {
      // In checkout: if saved address is chosen, skip new address fields
      if (form.id === 'checkoutForm') {
        const newAddrRadio = form.querySelector('input[name="saved_address_id"][value="new"]');
        if (newAddrRadio && !newAddrRadio.checked) {
          const newAddrFields = ['full_name', 'phone', 'shipping_address', 'city', 'postal_code'];
          if (newAddrFields.includes(input.name)) {
            clearError(input);
            return;
          }
        }
      }

      const isValid = validateField(input, false, false);
      if (!isValid) {
        invalidCount++;
        if (!firstInvalid) firstInvalid = input;
      }
    });

    if (invalidCount > 0) {
      e.preventDefault();
      e.stopPropagation();
      e.stopImmediatePropagation();

      if (firstInvalid) {
        firstInvalid.focus();
        firstInvalid.scrollIntoView({ behavior: 'smooth', block: 'center' });
        // Trigger validateField with notify=true to show toast
        validateField(firstInvalid, false, true);
      } else {
        showToast(`Please correct the ${invalidCount} highlighted field(s).`);
      }
      return false;
    }

    // Auto-trim all valid inputs before sending to server
    inputs.forEach((input) => {
      if (input.value && typeof input.value === 'string') {
        input.value = input.value.trim();
      }
    });

    return true;
  }

  document.addEventListener('submit', function (e) {
    if (e.target && e.target.tagName === 'FORM') {
      handleFormSubmit(e);
    }
  }, true);

  // Expose universal luxury validation helpers to window
  window.chronovaSetError = setError;
  window.chronovaClearError = clearError;
  window.chronovaShowToast = showToast;
  window.chronovaValidateField = validateField;

  console.log('Chronova Universal Real-Time Form Validation Engine active across all project textboxes.');
})();
