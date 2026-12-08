/**
 * Chronova Authentication & Validation Controller
 * Luxury UX with Floating Error Toast & Email OTP Verification
 */

document.addEventListener('DOMContentLoaded', () => {

    // -------------------------------------------------------------
    // 1. Password Visibility Eye Toggle
    // -------------------------------------------------------------
    function initPasswordToggles() {
        const toggleButtons = document.querySelectorAll('.field-icon-eye');
        toggleButtons.forEach(btn => {
            if (btn.dataset.eyeBound === 'true') return;
            btn.dataset.eyeBound = 'true';

            btn.addEventListener('click', (e) => {
                e.preventDefault();
                e.stopPropagation();
                const targetId = btn.getAttribute('data-target');
                const input = document.getElementById(targetId);
                if (!input) return;

                const willShow = input.type === 'password';
                input.type = willShow ? 'text' : 'password';

                if (willShow) {
                    btn.innerHTML = `
                        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"></path>
                            <line x1="1" y1="1" x2="23" y2="23"></line>
                        </svg>
                    `;
                    btn.classList.add('active');
                    btn.setAttribute('title', 'Hide password');
                    btn.setAttribute('aria-label', 'Hide password');
                } else {
                    btn.innerHTML = `
                        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                            <circle cx="12" cy="12" r="3"></circle>
                        </svg>
                    `;
                    btn.classList.remove('active');
                    btn.setAttribute('title', 'Show password');
                    btn.setAttribute('aria-label', 'Show password');
                }
            });
        });
    }
    initPasswordToggles();

    // -------------------------------------------------------------
    // 2. Floating Error Toast Management
    // -------------------------------------------------------------
    const toast = document.getElementById('floatingErrorToast');
    const toastMessage = document.getElementById('floatingErrorMessage');
    const toastCloseBtn = document.getElementById('toastCloseBtn');
    let toastTimeout = null;

    function showFloatingError(message, targetInput = null, focusInput = true) {
        if (!toast || !toastMessage) return;

        // Clear existing error states on all inputs
        clearInputErrors();

        // Highlight offending input if specified
        if (targetInput) {
            targetInput.classList.add('has-error');
            const parent = targetInput.closest('.input-container');
            if (parent) parent.classList.add('has-error');
            if (focusInput) targetInput.focus();
        }

        toastMessage.textContent = message;
        toast.classList.remove('active');
        // Trigger reflow for animation restart
        void toast.offsetWidth;
        toast.classList.add('active');

        if (toastCloseBtn) {
            toastCloseBtn.onclick = hideFloatingError;
        }

        // Auto dismiss after 10s if user does not type
        if (toastTimeout) clearTimeout(toastTimeout);
        toastTimeout = setTimeout(() => {
            hideFloatingError();
        }, 10000);
    }

    function hideFloatingError() {
        if (!toast) return;
        toast.classList.remove('active');
        clearInputErrors();
        if (toastTimeout) {
            clearTimeout(toastTimeout);
            toastTimeout = null;
        }
    }

    function clearInputErrors() {
        document.querySelectorAll('.auth-input, .otp-box').forEach(el => {
            el.classList.remove('has-error');
        });
        document.querySelectorAll('.input-container').forEach(el => {
            el.classList.remove('has-error');
        });
    }

    // Immediate 1-click selection & focus management across all auth inputs
    const authInputs = document.querySelectorAll('.auth-input, .otp-box');

    function onInputActive(input) {
        if (input) {
            input.classList.remove('has-error');
            const parent = input.closest('.input-container');
            if (parent) parent.classList.remove('has-error');
        }
        if (toast && toast.classList.contains('active')) {
            hideFloatingError();
        }
    }

    function activateAndFocusInput(input, event) {
        if (!input) return;
        onInputActive(input);
        if (document.activeElement !== input) {
            input.focus({ preventScroll: true });
        }
    }

    // Direct input activation on pointerdown, mousedown, touchstart, and click
    authInputs.forEach(input => {
        const handleDirectActivation = (e) => {
            activateAndFocusInput(input, e);
        };

        input.addEventListener('pointerdown', handleDirectActivation);
        input.addEventListener('mousedown', handleDirectActivation);
        input.addEventListener('touchstart', handleDirectActivation, { passive: true });
        input.addEventListener('focus', handleDirectActivation);
        input.addEventListener('click', handleDirectActivation);
        input.addEventListener('input', () => onInputActive(input));
        input.addEventListener('change', () => onInputActive(input));
    });

    // Make the entire .input-container and .form-field-group activate the input on 1 click
    // regardless of whether the user clicked padding, icon, border, or background
    document.querySelectorAll('.input-container, .form-field-group').forEach(container => {
        const handleContainerActivation = (e) => {
            // Allow password eye toggle button to function uninterrupted
            if (e.target.closest('.field-icon-eye')) return;

            const input = container.querySelector('.auth-input');
            if (!input) return;

            // If user clicked any portion of container (not the input itself), prevent focus theft and focus input
            if (e.target !== input) {
                if (e.cancelable) e.preventDefault();
                activateAndFocusInput(input, e);
            }
        };

        container.addEventListener('pointerdown', handleContainerActivation);
        container.addEventListener('mousedown', handleContainerActivation);
        container.addEventListener('click', handleContainerActivation);
    });

    // Check if server-side flash error message exists on page load
    const serverErrorMsg = document.querySelector('.alert-message.error span');
    if (serverErrorMsg && serverErrorMsg.textContent.trim()) {
        showFloatingError(serverErrorMsg.textContent.trim());
    }

    // -------------------------------------------------------------
    // 3. Validation Logic
    // -------------------------------------------------------------
    const emailRegex = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
    const nameRegex = /^[a-zA-Z\s]+$/;
    const phoneRegex = /^\d{10}$/;
    const digitRegex = /\d/;
    const letterRegex = /[a-zA-Z]/;
    const specialCharRegex = /[!@#$%^&*()_+\-=\[\]{};':"\\|,.<>\/?`~]/;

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
    // 4. Registration Form & OTP Handling
    // -------------------------------------------------------------
    const registerForm = document.getElementById('registerForm');
    const otpModal = document.getElementById('otpModal');
    const btnCancelOtp = document.getElementById('btnCancelOtp');
    const btnResendOtp = document.getElementById('btnResendOtp');
    const resendCountdown = document.getElementById('resendCountdown');
    const otpDemoBadge = document.getElementById('otpDemoBadge');
    const otpDemoCode = document.getElementById('otpDemoCode');
    const otpEmailTarget = document.getElementById('otpEmailTarget');
    const btnVerifyOtp = document.getElementById('btnVerifyOtp');
    const otpBoxes = document.querySelectorAll('.otp-box');

    let currentRegistrationPayload = null;
    let resendTimerInterval = null;

    if (registerForm) {
        const fullNameInput = document.getElementById('fullName');
        const emailInput = document.getElementById('emailAddress');
        const phoneInput = document.getElementById('phoneNumber');
        const passwordInput = document.getElementById('password');
        const confirmPasswordInput = document.getElementById('confirmPassword');

        // Live formatting & instant feedback as user types in registration boxes
        if (fullNameInput) {
            fullNameInput.addEventListener('input', () => {
                if (fullNameInput.value.length > 0) {
                    if (fullNameInput.value.trim() === '') {
                        showFloatingError("Full Name cannot contain only spaces.", fullNameInput);
                    } else if (!/^[a-zA-Z\s]*$/.test(fullNameInput.value)) {
                        showFloatingError("Full Name must contain only letters and spaces.", fullNameInput);
                    } else {
                        hideFloatingError();
                    }
                }
            });
            fullNameInput.addEventListener('blur', () => {
                if (!fullNameInput.value.trim()) {
                    showFloatingError("Full Name cannot be empty or contain only spaces.", fullNameInput, false);
                } else if (!nameRegex.test(fullNameInput.value.trim())) {
                    showFloatingError("Full Name must contain only letters and spaces.", fullNameInput, false);
                } else if (fullNameInput.value.trim().length < 2) {
                    showFloatingError("Full Name must be at least 2 characters.", fullNameInput, false);
                }
            });
        }

        if (phoneInput) {
            phoneInput.addEventListener('input', () => {
                phoneInput.value = phoneInput.value.replace(/\D/g, '').slice(0, 10);
                if (phoneInput.value.length > 0 && phoneInput.value.length < 10) {
                    showFloatingError(`Phone Number must contain exactly 10 digits (${phoneInput.value.length}/10 entered).`, phoneInput, false);
                } else if (phoneInput.value.length === 10) {
                    hideFloatingError();
                }
            });
            phoneInput.addEventListener('blur', () => {
                if (!phoneInput.value.trim()) {
                    showFloatingError("Phone Number cannot be empty or contain only spaces.", phoneInput, false);
                } else if (phoneInput.value.length !== 10) {
                    showFloatingError("Phone Number must contain exactly 10 digits only.", phoneInput, false);
                }
            });
        }

        if (emailInput) {
            emailInput.addEventListener('input', () => {
                if (emailInput.value.includes('@') && emailRegex.test(emailInput.value.trim())) {
                    hideFloatingError();
                }
            });
            emailInput.addEventListener('blur', () => {
                if (!emailInput.value.trim()) {
                    showFloatingError("Email Address cannot be empty or contain only spaces.", emailInput, false);
                } else if (!emailRegex.test(emailInput.value.trim())) {
                    showFloatingError("Please enter a valid email address.", emailInput, false);
                }
            });
        }

        if (passwordInput) {
            passwordInput.addEventListener('input', () => {
                const val = passwordInput.value;
                if (val.length > 0 && val.length < 8) {
                    showFloatingError("Password must contain at least 8 characters.", passwordInput, false);
                } else if (val.length >= 8 && !letterRegex.test(val)) {
                    showFloatingError("Password must include at least one letter.", passwordInput, false);
                } else if (val.length >= 8 && !digitRegex.test(val)) {
                    showFloatingError("Password must include at least one digit.", passwordInput, false);
                } else if (val.length >= 8 && !specialCharRegex.test(val)) {
                    showFloatingError("Password must include at least one special symbol (!@#$%^&*...).", passwordInput, false);
                } else if (val.length >= 8) {
                    hideFloatingError();
                }
            });
            passwordInput.addEventListener('blur', () => {
                const val = passwordInput.value;
                if (!val.trim()) {
                    showFloatingError("Password cannot be empty or contain only spaces.", passwordInput, false);
                } else if (val.length < 8) {
                    showFloatingError("Password must contain at least 8 characters.", passwordInput, false);
                } else if (!letterRegex.test(val)) {
                    showFloatingError("Password must include at least one letter.", passwordInput, false);
                } else if (!digitRegex.test(val)) {
                    showFloatingError("Password must include at least one digit.", passwordInput, false);
                } else if (!specialCharRegex.test(val)) {
                    showFloatingError("Password must include at least one special symbol (!@#$%^&*...).", passwordInput, false);
                }
            });
        }

        if (confirmPasswordInput) {
            confirmPasswordInput.addEventListener('input', () => {
                if (confirmPasswordInput.value.length > 0 && passwordInput && confirmPasswordInput.value !== passwordInput.value) {
                    showFloatingError("Passwords do not match.", confirmPasswordInput, false);
                } else if (passwordInput && confirmPasswordInput.value === passwordInput.value) {
                    hideFloatingError();
                }
            });
            confirmPasswordInput.addEventListener('blur', () => {
                if (!confirmPasswordInput.value.trim()) {
                    showFloatingError("Please confirm your password.", confirmPasswordInput, false);
                } else if (passwordInput && confirmPasswordInput.value !== passwordInput.value) {
                    showFloatingError("Passwords do not match.", confirmPasswordInput, false);
                }
            });
        }

        registerForm.addEventListener('submit', async (e) => {
            e.preventDefault();

            const fullNameInput = document.getElementById('fullName');
            const emailInput = document.getElementById('emailAddress');
            const phoneInput = document.getElementById('phoneNumber');
            const passwordInput = document.getElementById('password');
            const confirmPasswordInput = document.getElementById('confirmPassword');

            const fullName = fullNameInput ? fullNameInput.value.trim() : '';
            const email = emailInput ? emailInput.value.trim() : '';
            const phone = phoneInput ? phoneInput.value.trim() : '';
            const password = passwordInput ? passwordInput.value.trim() : '';
            const confirmPassword = confirmPasswordInput ? confirmPasswordInput.value.trim() : '';

            // Rule 1: No empty or only whitespace
            if (!fullName) {
                showFloatingError("Full Name cannot be empty or contain only spaces.", fullNameInput);
                return;
            }

            // Rule 2: Full Name contains only letters and spaces
            if (!nameRegex.test(fullName)) {
                showFloatingError("Full Name must contain only letters.", fullNameInput);
                return;
            }

            // Rule 3: Email cannot be empty and must follow format
            if (!email) {
                showFloatingError("Email Address cannot be empty or contain only spaces.", emailInput);
                return;
            }
            if (!emailRegex.test(email)) {
                showFloatingError("Please enter a valid email address.", emailInput);
                return;
            }

            // Rule 4: Phone number must contain only 10 numbers
            if (!phone) {
                showFloatingError("Phone Number cannot be empty or contain only spaces.", phoneInput);
                return;
            }
            if (!phoneRegex.test(phone)) {
                showFloatingError("Phone Number must contain exactly 10 digits only.", phoneInput);
                return;
            }

            // Rule 5: Password must contain AT LEAST 8 CHARACTERS INCLUDING LETTERS, A SPECIAL SYMBOL, AND A DIGIT
            if (!password) {
                showFloatingError("Password cannot be empty or contain only spaces.", passwordInput);
                return;
            }
            if (password.length < 8) {
                showFloatingError("Password must contain at least 8 characters.", passwordInput);
                return;
            }
            if (!letterRegex.test(password)) {
                showFloatingError("Password must include at least one letter.", passwordInput);
                return;
            }
            if (!digitRegex.test(password)) {
                showFloatingError("Password must include at least one digit.", passwordInput);
                return;
            }
            if (!specialCharRegex.test(password)) {
                showFloatingError("Password must include at least one special symbol (!@#$%^&*...).", passwordInput);
                return;
            }

            // Rule 6: Confirm password check
            if (!confirmPassword) {
                showFloatingError("Please confirm your password.", confirmPasswordInput);
                return;
            }
            if (password !== confirmPassword) {
                showFloatingError("Passwords do not match.", confirmPasswordInput);
                return;
            }

            // All validations passed! Save payload and request OTP
            currentRegistrationPayload = {
                full_name: fullName,
                email: email,
                phone_number: phone,
                password: password,
                confirm_password: confirmPassword
            };

            const submitBtn = registerForm.querySelector('button[type="submit"]');
            const originalBtnHtml = submitBtn ? submitBtn.innerHTML : '';
            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.innerHTML = `<span>Dispatching OTP...</span>`;
            }

            try {
                const csrftoken = getCookie('csrftoken') || (document.querySelector('[name=csrfmiddlewaretoken]') ? document.querySelector('[name=csrfmiddlewaretoken]').value : '');
                const response = await fetch('/send-otp/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrftoken,
                        'X-Requested-With': 'XMLHttpRequest'
                    },
                    body: JSON.stringify(currentRegistrationPayload)
                });

                const data = await response.json();

                if (!data.success) {
                    showFloatingError(data.error || "Unable to send verification code. Please try again.");
                    if (submitBtn) {
                        submitBtn.disabled = false;
                        submitBtn.innerHTML = originalBtnHtml;
                    }
                    return;
                }

                // Show OTP Modal
                openOtpModal(email, data.otp);

            } catch (err) {
                console.warn("Could not dispatch OTP via backend endpoint:", err);
                if (window.location.protocol === 'file:') {
                    const demoOtp = Math.floor(100000 + Math.random() * 900000).toString();
                    openOtpModal(email, demoOtp);
                } else {
                    showFloatingError("Unable to reach the server to send verification code. Please check your internet connection.");
                }
            } finally {
                if (submitBtn) {
                    submitBtn.disabled = false;
                    submitBtn.innerHTML = originalBtnHtml;
                }
            }
        });
    }

    function openOtpModal(email, otp) {
        if (!otpModal) return;
        if (otpEmailTarget) otpEmailTarget.textContent = email;
        if (otpDemoBadge && otpDemoCode) {
            otpDemoCode.textContent = otp || '123456';
            otpDemoBadge.style.display = 'inline-flex';
        }
        otpModal.classList.add('active');

        // Clear boxes
        otpBoxes.forEach(box => {
            box.value = '';
            box.classList.remove('has-error');
        });
        if (otpBoxes.length > 0) {
            setTimeout(() => otpBoxes[0].focus(), 100);
        }

        startResendTimer();
    }

    function closeOtpModal() {
        if (!otpModal) return;
        otpModal.classList.remove('active');
        if (resendTimerInterval) clearInterval(resendTimerInterval);
        hideFloatingError();
    }

    if (btnCancelOtp) {
        btnCancelOtp.addEventListener('click', closeOtpModal);
    }

    function startResendTimer() {
        if (!btnResendOtp || !resendCountdown) return;
        let seconds = 30;
        btnResendOtp.disabled = true;
        resendCountdown.textContent = `(${seconds}s)`;

        if (resendTimerInterval) clearInterval(resendTimerInterval);
        resendTimerInterval = setInterval(() => {
            seconds--;
            if (seconds <= 0) {
                clearInterval(resendTimerInterval);
                btnResendOtp.disabled = false;
                resendCountdown.textContent = '';
            } else {
                resendCountdown.textContent = `(${seconds}s)`;
            }
        }, 1000);
    }

    if (btnResendOtp) {
        btnResendOtp.addEventListener('click', async () => {
            if (!currentRegistrationPayload) return;
            btnResendOtp.disabled = true;
            btnResendOtp.textContent = "Sending...";

            try {
                const csrftoken = getCookie('csrftoken') || (document.querySelector('[name=csrfmiddlewaretoken]') ? document.querySelector('[name=csrfmiddlewaretoken]').value : '');
                const response = await fetch('/send-otp/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrftoken,
                        'X-Requested-With': 'XMLHttpRequest'
                    },
                    body: JSON.stringify(currentRegistrationPayload)
                });
                const data = await response.json();
                if (data.success) {
                    if (otpDemoCode && data.otp) otpDemoCode.textContent = data.otp;
                    showFloatingError("A new 6-digit verification code has been dispatched.");
                    startResendTimer();
                } else {
                    showFloatingError(data.error || "Failed to resend code.");
                    btnResendOtp.disabled = false;
                }
            } catch (e) {
                if (window.location.protocol === 'file:') {
                    const newOtp = Math.floor(100000 + Math.random() * 900000).toString();
                    if (otpDemoCode) otpDemoCode.textContent = newOtp;
                    startResendTimer();
                } else {
                    showFloatingError("Network error: Could not resend code. Please try again.");
                    btnResendOtp.disabled = false;
                }
            } finally {
                btnResendOtp.textContent = "Resend Code";
            }
        });
    }

    // OTP Boxes Keyboard Navigation & Paste Handling
    otpBoxes.forEach((box, index) => {
        box.addEventListener('input', (e) => {
            box.classList.remove('has-error');
            const val = box.value;
            if (val.length > 0) {
                // Keep only first digit
                box.value = val.slice(0, 1).replace(/\D/g, '');
                if (box.value && index < otpBoxes.length - 1) {
                    otpBoxes[index + 1].focus();
                } else if (box.value && index === otpBoxes.length - 1) {
                    let entered = '';
                    otpBoxes.forEach(b => entered += b.value.trim());
                    if (entered.length === 6 && btnVerifyOtp) {
                        btnVerifyOtp.focus();
                    }
                }
            }
        });

        box.addEventListener('keydown', (e) => {
            if (e.key === 'Backspace' && !box.value && index > 0) {
                otpBoxes[index - 1].focus();
            } else if (e.key === 'Enter') {
                e.preventDefault();
                if (btnVerifyOtp) btnVerifyOtp.click();
            }
        });

        box.addEventListener('paste', (e) => {
            e.preventDefault();
            const pasteData = (e.clipboardData || window.clipboardData).getData('text').trim();
            const digits = pasteData.replace(/\D/g, '').slice(0, 6);
            for (let i = 0; i < digits.length; i++) {
                if (otpBoxes[i]) {
                    otpBoxes[i].value = digits[i];
                    otpBoxes[i].classList.remove('has-error');
                }
            }
            if (digits.length > 0) {
                const targetIdx = Math.min(digits.length, otpBoxes.length - 1);
                otpBoxes[targetIdx].focus();
            }
            if (digits.length === 6 && btnVerifyOtp) {
                btnVerifyOtp.focus();
            }
        });
    });

    // Verify OTP & Finalize Registration
    if (btnVerifyOtp) {
        btnVerifyOtp.addEventListener('click', async () => {
            let enteredOtp = '';
            otpBoxes.forEach(b => enteredOtp += b.value.trim());

            if (enteredOtp.length < 6) {
                showFloatingError("Please enter the complete 6-digit verification code.", otpBoxes[0]);
                return;
            }

            btnVerifyOtp.disabled = true;
            const originalVerifyText = btnVerifyOtp.innerHTML;
            btnVerifyOtp.innerHTML = `<span>Verifying...</span>`;

            try {
                const payload = {
                    ...currentRegistrationPayload,
                    otp: enteredOtp
                };

                const csrftoken = getCookie('csrftoken') || (document.querySelector('[name=csrfmiddlewaretoken]') ? document.querySelector('[name=csrfmiddlewaretoken]').value : '');
                const response = await fetch('/register/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrftoken,
                        'X-Requested-With': 'XMLHttpRequest'
                    },
                    body: JSON.stringify(payload)
                });

                const data = await response.json();

                if (!data.success) {
                    showFloatingError(data.error || "Invalid or expired OTP. Please try again.", otpBoxes[0]);
                    otpBoxes.forEach(b => b.classList.add('has-error'));
                    btnVerifyOtp.disabled = false;
                    btnVerifyOtp.innerHTML = originalVerifyText;
                    return;
                }

                // Success! Redirect to home/dashboard
                window.location.href = data.redirect_url || '/';

            } catch (err) {
                // If running offline file preview demo
                console.warn("Server unavailable, verifying against demo badge code:", err);
                const expectedOtp = otpDemoCode ? otpDemoCode.textContent.trim() : '';
                if (expectedOtp && enteredOtp === expectedOtp) {
                    alert("Account verified successfully! Welcome to Chronova.");
                    window.location.href = 'home.html';
                } else {
                    showFloatingError("Invalid or expired OTP. Please try again.", otpBoxes[0]);
                    btnVerifyOtp.disabled = false;
                    btnVerifyOtp.innerHTML = originalVerifyText;
                }
            }
        });
    }

    // -------------------------------------------------------------
    // 5. Login Form Validation
    // -------------------------------------------------------------
    const loginForm = document.getElementById('loginForm');
    if (loginForm) {
        const identifierInput = document.getElementById('loginIdentifier');
        const passwordInput = document.getElementById('loginPassword');

        if (identifierInput) {
            identifierInput.addEventListener('input', () => {
                if (identifierInput.value.length > 0 && identifierInput.value.trim() === '') {
                    showFloatingError("Email or Username cannot contain only spaces.", identifierInput, false);
                } else if (identifierInput.value.trim().length > 0) {
                    hideFloatingError();
                }
            });
            identifierInput.addEventListener('blur', () => {
                if (!identifierInput.value.trim()) {
                    showFloatingError("Email or Username cannot be empty or contain only spaces.", identifierInput, false);
                }
            });
        }

        if (passwordInput) {
            passwordInput.addEventListener('input', () => {
                if (passwordInput.value.length > 0 && passwordInput.value.trim() === '') {
                    showFloatingError("Password cannot contain only spaces.", passwordInput, false);
                } else if (passwordInput.value.trim().length > 0) {
                    hideFloatingError();
                }
            });
            passwordInput.addEventListener('blur', () => {
                if (!passwordInput.value.trim()) {
                    showFloatingError("Password cannot be empty or contain only spaces.", passwordInput, false);
                }
            });
        }

        loginForm.addEventListener('submit', (e) => {
            const identifierInput = document.getElementById('loginIdentifier');
            const passwordInput = document.getElementById('loginPassword');

            const identifier = identifierInput ? identifierInput.value.trim() : '';
            const password = passwordInput ? passwordInput.value.trim() : '';

            // Check empty or whitespace
            if (!identifier) {
                e.preventDefault();
                showFloatingError("Email or Username cannot be empty or contain only spaces.", identifierInput);
                return;
            }

            if (!password) {
                e.preventDefault();
                showFloatingError("Password cannot be empty or contain only spaces.", passwordInput);
                return;
            }

            // Client validation passed, proceed with form submission
        });
    }

// Social buttons removed

});
