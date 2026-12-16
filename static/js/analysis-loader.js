// CSP-safe Image Analysis Progress & Uiverse Loader Controller
document.addEventListener("DOMContentLoaded", () => {
  const loaderBox = document.getElementById("hse-analysis-loader-box");
  const percentText = document.getElementById("hse-analysis-percent-text");
  const stageText = document.getElementById("hse-analysis-stage-text");
  const progressTrack = loaderBox ? loaderBox.querySelector(".hse-progress-track") : null;
  const progressFill = document.getElementById("hse-progress-fill");
  const errorBox = document.getElementById("hse-analysis-error-box");
  const errorMsg = document.getElementById("hse-analysis-error-msg");
  const retryBtn = document.getElementById("hse-analysis-retry-btn");

  const forms = document.querySelectorAll("form[data-analysis-form], form[data-retry-analysis-form]");
  if (!forms.length || !loaderBox) return;

  const isAr = document.documentElement.lang === "ar";
  let isSubmitting = false;
  let pollTimer = null;
  let activeForm = null;

  const setFormLocked = (form, locked) => {
    const submitBtn = form ? form.querySelector('button[type="submit"]') : null;
    if (submitBtn) submitBtn.disabled = locked;
  };

  const stopPolling = () => {
    if (pollTimer !== null) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  };

  const showError = (message) => {
    stopPolling();
    loaderBox.hidden = true;
    isSubmitting = false;
    setFormLocked(activeForm, false);
    if (errorBox && errorMsg) {
      errorMsg.textContent = message || (isAr ? "حدث خطأ أثناء تحليل الصورة. يرجى المحاولة مرة أخرى." : "Image analysis failed. Please try again.");
      errorBox.hidden = false;
    }
  };

  const renderRealProgress = (data) => {
    const pct = typeof data.percent === "number" ? data.percent : null;
    if (percentText) {
      percentText.textContent = pct !== null ? `Analyzing... ${pct}%` : "Analyzing...";
    }
    if (stageText) {
      stageText.textContent = data.display_stage || "";
    }
    if (progressTrack && progressFill) {
      if (pct !== null) {
        progressTrack.setAttribute("aria-valuenow", String(pct));
        progressFill.style.width = `${pct}%`;
        progressFill.classList.toggle("is-indeterminate", Boolean(data.indeterminate_stage && pct < 100));
      } else {
        progressTrack.removeAttribute("aria-valuenow");
        progressFill.style.width = "35%";
        progressFill.classList.add("is-indeterminate");
      }
    }
  };

  const pollProgress = async (progressUrl, fallbackRedirectUrl) => {
    try {
      const resp = await fetch(progressUrl, {
        credentials: "same-origin",
        headers: { "X-Requested-With": "XMLHttpRequest" },
      });
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`);
      }
      const data = await resp.json();
      renderRealProgress(data);

      if (data.state === "COMPLETED") {
        stopPolling();
        loaderBox.hidden = true;
        window.location.assign(data.redirect_url || fallbackRedirectUrl);
        return;
      }
      if (data.state === "FAILED") {
        showError(data.error);
        return;
      }
      pollTimer = setTimeout(() => pollProgress(progressUrl, fallbackRedirectUrl), 400);
    } catch (_err) {
      showError(isAr ? "تعذر متابعة حالة التحليل. يرجى إعادة المحاولة." : "Could not check analysis status. Please retry.");
    }
  };

  const startSubmission = async (form, submitter = null) => {
    if (isSubmitting) return;
    isSubmitting = true;
    activeForm = form;
    setFormLocked(form, true);
    if (errorBox) errorBox.hidden = true;
    loaderBox.hidden = false;
    const isStudyForm = Boolean(form && form.hasAttribute("data-study-form"));
    renderRealProgress({
      percent: isStudyForm ? null : 0,
      indeterminate_stage: true,
      display_stage: isStudyForm
        ? (isAr ? "جاري تحليل نطاق الدراسة الهندسية والرسومات وإجراءات أوراسكوم..." : "Analyzing engineering scope, P&IDs & ORASCOM procedures...")
        : (isAr ? "جاري رفع الصورة وتجهيز التحليل..." : "Uploading photograph..."),
    });

    try {
      const formData = submitter ? new FormData(form, submitter) : new FormData(form);
      const resp = await fetch(form.getAttribute("action") || window.location.href, {
        method: "POST",
        body: formData,
        credentials: "same-origin",
        headers: { "X-Requested-With": "XMLHttpRequest" },
      });

      const contentType = resp.headers.get("content-type") || "";
      if (!contentType.includes("application/json")) {
        if (resp.ok && resp.redirected) {
          loaderBox.hidden = true;
          window.location.assign(resp.url);
          return;
        }
        throw new Error(`Unexpected response (${resp.status})`);
      }

      const payload = await resp.json();
      if (!resp.ok || !payload.ok) {
        showError(payload.error || (isAr ? "تأكد من البيانات المرفوعة." : "Invalid upload or form data."));
        return;
      }

      if (payload.completed && payload.redirect_url) {
        renderRealProgress({
          percent: 100,
          indeterminate_stage: false,
          display_stage: isAr ? "اكتمل التحليل بنجاح" : "Completed successfully",
        });
        stopPolling();
        loaderBox.hidden = true;
        window.location.assign(payload.redirect_url);
        return;
      }

      pollProgress(payload.progress_url, payload.redirect_url);
    } catch (_err) {
      showError(isStudyForm
        ? (isAr ? "تعذر إكمال توليد الدراسة الهندسية. يرجى إعادة المحاولة." : "Failed to generate engineering study. Please retry.")
        : (isAr ? "فشل إرسال الصورة للتحليل. تحقق من الاتصال وأعد المحاولة." : "Failed to submit photograph for analysis. Please retry."));
    }
  };

  forms.forEach((form) => {
    form.addEventListener("submit", (evt) => {
      evt.preventDefault();
      startSubmission(form, evt.submitter || null);
    });
  });

  if (retryBtn) {
    retryBtn.addEventListener("click", () => {
      if (activeForm && !isSubmitting) {
        startSubmission(activeForm);
      } else if (errorBox) {
        errorBox.hidden = true;
      }
    });
  }
});
