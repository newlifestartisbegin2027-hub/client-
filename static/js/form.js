document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("inquiryForm");
  if (!form) return;

  const steps = Array.from(form.querySelectorAll(".form-step"));
  const totalSteps = steps.length;
  let currentStep = 1;
  let maxVisitedStep = 1;
  let isSubmitting = false;

  const prevBtn = document.getElementById("prevBtn");
  const nextBtn = document.getElementById("nextBtn");
  const submitBtn = document.getElementById("submitBtn");
  const progressFill = document.getElementById("progressFill");
  const progressTrack = document.getElementById("progressTrack");
  const progressStepLabel = document.getElementById("progressStepLabel");
  const progressPercent = document.getElementById("progressPercent");
  const stepDots = Array.from(document.querySelectorAll(".step-dot"));

  const EMAIL_RE = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
  const PHONE_RE = /^\+?[\d\s\-().]{7,20}$/;
  const URL_RE = /^(https?:\/\/)?[^\s/$.?#].[^\s]*$/i;
  const ALLOWED_EXTS = new Set(["png", "jpg", "jpeg", "webp", "svg", "pdf", "zip", "ai", "eps"]);
  const MAX_FILE_BYTES = 10 * 1024 * 1024;
  const MAX_TOTAL_BYTES = 16 * 1024 * 1024;

  // ---------- CONDITIONAL LOGIC ----------
  const condEcommerce = document.getElementById("conditional-ecommerce");
  const condRedesign = document.getElementById("conditional-redesign");
  const condBranding = document.getElementById("conditional-branding");
  const condCopywriting = document.getElementById("conditional-copywriting");
  const condMaintenance = document.getElementById("conditional-maintenance");

  function setSectionState(sectionEl, isVisible, requiredFieldIds) {
    if (!sectionEl) return;
    sectionEl.hidden = !isVisible;
    requiredFieldIds.forEach((id) => {
      const field = document.getElementById(id);
      if (!field) return;
      field.required = isVisible;
      if (!isVisible) {
        clearError(id);
      }
    });
  }

  function syncConditionals() {
    const websiteType = form.querySelector('input[name="website_type"]:checked')?.value || "";
    setSectionState(condEcommerce, websiteType === "E-commerce", [
      "ecommerce_product_count",
      "ecommerce_payment",
      "ecommerce_shipping",
    ]);

    const projectType = form.querySelector('input[name="project_type"]:checked')?.value || "";
    setSectionState(condRedesign, projectType === "Website Redesign", ["redesign_problems"]);

    const hasBrand = form.querySelector('input[name="has_brand_identity"]:checked')?.value || "";
    setSectionState(condBranding, hasBrand === "No", ["needs_branding"]);

    const hasContent = form.querySelector('input[name="has_content"]:checked')?.value || "";
    setSectionState(condCopywriting, hasContent === "No", ["content_copywriting_needed"]);

    const maintenanceBudget =
      form.querySelector('input[name="maintenance_budget"]:checked')?.value || "";
    setSectionState(condMaintenance, maintenanceBudget === "Yes", ["maintenance_requirements"]);
  }

  ["website_type", "project_type", "has_brand_identity", "has_content", "maintenance_budget"].forEach(
    (name) => {
      form.querySelectorAll(`input[name="${name}"]`).forEach((input) => {
        input.addEventListener("change", syncConditionals);
      });
    }
  );
  syncConditionals();

  // ---------- FILE UPLOAD VALIDATION & UI ----------
  const fileInput = document.getElementById("brand_assets");
  const fileListEl = document.getElementById("fileList");
  const fileDropZone = document.getElementById("fileDropZone");

  function validateFiles() {
    if (!fileInput || !fileInput.files) return true;
    clearError("brand_assets");
    if (fileListEl) fileListEl.innerHTML = "";

    let totalSize = 0;
    for (const file of fileInput.files) {
      const ext = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
      if (!ALLOWED_EXTS.has(ext)) {
        showError(
          "brand_assets",
          `Unsupported file type: ${file.name}. Allowed: ${Array.from(ALLOWED_EXTS).join(", ")}`
        );
        return false;
      }
      if (file.size === 0) {
        showError("brand_assets", `${file.name} is empty.`);
        return false;
      }
      if (file.size > MAX_FILE_BYTES) {
        showError("brand_assets", `${file.name} exceeds the 10 MB per-file limit.`);
        return false;
      }
      totalSize += file.size;
      if (fileListEl) {
        const li = document.createElement("li");
        li.innerHTML = `<span>${escapeHtml(file.name)}</span><span>${(file.size / 1024).toFixed(
          1
        )} KB</span>`;
        fileListEl.appendChild(li);
      }
    }

    if (totalSize > MAX_TOTAL_BYTES) {
      showError("brand_assets", "Total uploaded files exceed the 16 MB limit.");
      return false;
    }
    return true;
  }

  if (fileInput) {
    fileInput.addEventListener("change", validateFiles);
  }
  if (fileDropZone) {
    ["dragenter", "dragover"].forEach((evt) => {
      fileDropZone.addEventListener(evt, (e) => {
        e.preventDefault();
        fileDropZone.classList.add("dragover");
      });
    });
    ["dragleave", "drop"].forEach((evt) => {
      fileDropZone.addEventListener(evt, () => fileDropZone.classList.remove("dragover"));
    });
  }

  // ---------- ERROR HELPERS ----------
  function showError(fieldKey, message) {
    const errEl = document.getElementById(`err-${fieldKey}`);
    if (errEl) errEl.textContent = message;
    const inputEl = document.getElementById(fieldKey);
    if (inputEl) {
      inputEl.classList.add("input-invalid");
      inputEl.setAttribute("aria-invalid", "true");
      if (errEl) inputEl.setAttribute("aria-describedby", errEl.id);
    }
  }

  function clearError(fieldKey) {
    const errEl = document.getElementById(`err-${fieldKey}`);
    if (errEl) errEl.textContent = "";
    const inputEl = document.getElementById(fieldKey);
    if (inputEl) {
      inputEl.classList.remove("input-invalid");
      inputEl.removeAttribute("aria-invalid");
    }
  }

  function escapeHtml(str) {
    return str.replace(/[&<>"']/g, (m) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[m]));
  }

  // Clear errors on input
  form.querySelectorAll("input, select, textarea").forEach((el) => {
    const evt = el.type === "radio" || el.type === "checkbox" || el.tagName === "SELECT" ? "change" : "input";
    el.addEventListener(evt, () => {
      const key = el.id || el.name;
      if (key) clearError(key);
    });
  });

  // ---------- STEP VALIDATION ----------
  function validateStep(stepNumber) {
    const stepEl = steps.find((s) => Number(s.dataset.step) === stepNumber);
    if (!stepEl) return true;

    let isValid = true;
    let firstInvalidEl = null;

    // Validate required radio groups inside visible elements of this step
    const radioNames = new Set();
    stepEl.querySelectorAll('input[type="radio"][required]').forEach((r) => {
      if (!r.closest("[hidden]")) radioNames.add(r.name);
    });

    radioNames.forEach((name) => {
      clearError(name);
      const checked = stepEl.querySelector(`input[name="${name}"]:checked`);
      if (!checked) {
        isValid = false;
        showError(name, "Please select an option.");
        if (!firstInvalidEl) firstInvalidEl = stepEl.querySelector(`input[name="${name}"]`);
      }
    });

    // Validate required inputs, selects, textareas inside visible elements
    stepEl.querySelectorAll("input:not([type='radio']), select, textarea").forEach((el) => {
      if (el.closest("[hidden]")) return;
      const key = el.id || el.name;
      clearError(key);

      const val = el.value.trim();
      if (el.type === "checkbox" && el.required && !el.checked) {
        isValid = false;
        showError(key, "This confirmation is required to submit.");
        if (!firstInvalidEl) firstInvalidEl = el;
        return;
      }

      if (el.required && !val) {
        isValid = false;
        showError(key, "This field is required.");
        if (!firstInvalidEl) firstInvalidEl = el;
        return;
      }

      if (el.type === "email" && val && !EMAIL_RE.test(val)) {
        isValid = false;
        showError(key, "Please enter a valid email address.");
        if (!firstInvalidEl) firstInvalidEl = el;
      }

      if (el.type === "tel" && val) {
        const digits = val.replace(/\D/g, "");
        if (!PHONE_RE.test(val) || digits.length < 7 || digits.length > 15) {
          isValid = false;
          showError(key, "Please enter a valid phone number (7–15 digits).");
          if (!firstInvalidEl) firstInvalidEl = el;
        }
      }

      if (el.type === "url" && val && !URL_RE.test(val)) {
        isValid = false;
        showError(key, "Please enter a valid URL (e.g. https://example.com).");
        if (!firstInvalidEl) firstInvalidEl = el;
      }
    });

    if (stepNumber === 4 && !validateFiles()) {
      isValid = false;
      if (!firstInvalidEl) firstInvalidEl = fileInput;
    }

    if (firstInvalidEl) {
      firstInvalidEl.focus({ preventScroll: false });
    }
    return isValid;
  }

  // ---------- NAVIGATION & PROGRESS ----------
  function showStep(stepNumber) {
    currentStep = stepNumber;
    if (stepNumber > maxVisitedStep) maxVisitedStep = stepNumber;

    steps.forEach((step) => {
      const sNum = Number(step.dataset.step);
      step.hidden = sNum !== currentStep;
      step.classList.toggle("active", sNum === currentStep);
    });

    const activeStepEl = steps.find((s) => Number(s.dataset.step) === currentStep);
    const title = activeStepEl ? activeStepEl.dataset.title : "";
    const pct = Math.round((currentStep / totalSteps) * 100);

    if (progressFill) progressFill.style.width = `${(currentStep / totalSteps) * 100}%`;
    if (progressTrack) progressTrack.setAttribute("aria-valuenow", String(currentStep));
    if (progressStepLabel) progressStepLabel.textContent = `Step ${currentStep} of ${totalSteps}: ${title}`;
    if (progressPercent) progressPercent.textContent = `${pct}%`;

    stepDots.forEach((dot) => {
      const dNum = Number(dot.dataset.step);
      dot.classList.toggle("active", dNum === currentStep);
      dot.classList.toggle("completed", dNum < currentStep);
    });

    prevBtn.hidden = currentStep === 1;
    nextBtn.hidden = currentStep === totalSteps;
    submitBtn.hidden = currentStep !== totalSteps;

    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  nextBtn.addEventListener("click", () => {
    if (validateStep(currentStep) && currentStep < totalSteps) {
      showStep(currentStep + 1);
    }
  });

  prevBtn.addEventListener("click", () => {
    if (currentStep > 1) {
      showStep(currentStep - 1);
    }
  });

  stepDots.forEach((dot) => {
    dot.addEventListener("click", () => {
      const target = Number(dot.dataset.step);
      if (target < currentStep || target <= maxVisitedStep) {
        if (target > currentStep && !validateStep(currentStep)) return;
        showStep(target);
      }
    });
  });

  // Prevent accidental duplicate submissions
  form.addEventListener("submit", (e) => {
    if (isSubmitting) {
      e.preventDefault();
      return;
    }
    if (!validateStep(currentStep)) {
      e.preventDefault();
      return;
    }
    isSubmitting = true;
    submitBtn.disabled = true;
    submitBtn.innerHTML = "Submitting...";
  });

  showStep(1);
});
