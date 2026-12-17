document.addEventListener("DOMContentLoaded", () => {
    // Password visibility toggles on login and registration forms
    document.querySelectorAll("[data-toggle-password]").forEach((toggleBtn) => {
        toggleBtn.addEventListener("click", () => {
            const targetId = toggleBtn.getAttribute("data-toggle-password");
            const input = document.getElementById(targetId);
            if (!input) {
                return;
            }
            const isPassword = input.type === "password";
            input.type = isPassword ? "text" : "password";
            const icon = toggleBtn.querySelector("i");
            if (icon) {
                icon.className = isPassword ? "bi bi-eye-slash" : "bi bi-eye";
            }
            toggleBtn.setAttribute("aria-label", isPassword ? "Hide password" : "Show password");
        });
    });

    // Live password match hint on registration (UX aid; server-side validation remains authoritative)
    const passwordInput = document.getElementById("id_password");
    const confirmInput = document.getElementById("id_confirm_password");
    const matchHint = document.getElementById("passwordMatchHint");
    if (passwordInput && confirmInput && matchHint) {
        const updateMatchHint = () => {
            if (!confirmInput.value) {
                matchHint.classList.add("d-none");
                matchHint.textContent = "";
                return;
            }
            matchHint.classList.remove("d-none", "text-success", "text-danger");
            if (passwordInput.value === confirmInput.value) {
                matchHint.classList.add("text-success");
                matchHint.textContent = "Passwords match.";
            } else {
                matchHint.classList.add("text-danger");
                matchHint.textContent = "Passwords do not match yet.";
            }
        };
        passwordInput.addEventListener("input", updateMatchHint);
        confirmInput.addEventListener("input", updateMatchHint);
    }

    // Service Provider portal button notice on Login page
    const providerBtn = document.getElementById("providerLoginNoticeBtn");
    const providerNotice = document.getElementById("providerPortalNotice");
    if (providerBtn && providerNotice) {
        providerBtn.addEventListener("click", () => {
            providerNotice.classList.toggle("d-none");
        });
    }
});

// WarrantySafe Product Form Helpers (warranty expiry auto-calculation & file upload previews)
document.addEventListener("DOMContentLoaded", () => {
    const purchaseDateInput = document.getElementById("id_purchase_date");
    const startDateInput = document.getElementById("id_warranty_start_date");
    const durationSelect = document.getElementById("id_warranty_duration_months");
    const expiryDateInput = document.getElementById("id_warranty_expiry_date");

    const computeExpiryDate = (startVal, monthsVal) => {
        if (!startVal || !monthsVal) {
            return "";
        }
        const parts = startVal.split("-").map(Number);
        if (parts.length !== 3) {
            return "";
        }
        const [year, month, day] = parts;
        const months = parseInt(monthsVal, 10);
        if (Number.isNaN(months) || months <= 0) {
            return "";
        }
        const totalMonths = (month - 1) + months;
        const targetYear = year + Math.floor(totalMonths / 12);
        const targetMonth = (totalMonths % 12) + 1;
        const maxDay = new Date(targetYear, targetMonth, 0).getDate();
        const targetDay = Math.min(day, maxDay);
        return `${targetYear}-${String(targetMonth).padStart(2, "0")}-${String(targetDay).padStart(2, "0")}`;
    };

    if (purchaseDateInput && startDateInput) {
        purchaseDateInput.addEventListener("change", () => {
            if (!startDateInput.value) {
                startDateInput.value = purchaseDateInput.value;
            }
            if (expiryDateInput && durationSelect) {
                expiryDateInput.value = computeExpiryDate(startDateInput.value, durationSelect.value);
            }
        });
    }

    if (startDateInput && durationSelect && expiryDateInput) {
        const updateExpiry = () => {
            const calculated = computeExpiryDate(startDateInput.value, durationSelect.value);
            if (calculated) {
                expiryDateInput.value = calculated;
            }
        };
        startDateInput.addEventListener("change", updateExpiry);
        durationSelect.addEventListener("change", updateExpiry);
    }

    const imageInput = document.getElementById("id_product_image");
    const imagePreviewBox = document.getElementById("productImagePreviewBox");
    const imageLabel = document.getElementById("productImageLabel");
    if (imageInput && imagePreviewBox && imageLabel) {
        imageInput.addEventListener("change", () => {
            const file = imageInput.files && imageInput.files[0];
            if (!file) {
                return;
            }
            imageLabel.textContent = file.name;
            const reader = new FileReader();
            reader.onload = (e) => {
                imagePreviewBox.innerHTML = `<img src="${e.target.result}" alt="Selected product preview">`;
            };
            reader.readAsDataURL(file);
        });
    }

    const invoiceInput = document.getElementById("id_invoice_file");
    const invoiceLabel = document.getElementById("invoiceFileLabel");
    if (invoiceInput && invoiceLabel) {
        invoiceInput.addEventListener("change", () => {
            const file = invoiceInput.files && invoiceInput.files[0];
            if (file) {
                invoiceLabel.textContent = `Selected: ${file.name}`;
            }
        });
    }
});
