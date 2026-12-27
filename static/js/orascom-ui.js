// Progressive enhancement (CSP-compliant local script)
document.addEventListener("DOMContentLoaded", () => {
  // File upload thumbnail preview
  const fileInput = document.querySelector('input[type="file"][data-preview-target]');
  if (fileInput) {
    fileInput.addEventListener("change", () => {
      const target = document.getElementById(fileInput.dataset.previewTarget);
      if (!target || !fileInput.files || !fileInput.files[0]) return;
      const reader = new FileReader();
      reader.onload = (e) => {
        target.src = e.target.result;
        target.hidden = false;
      };
      reader.readAsDataURL(fileInput.files[0]);
    });
  }

  // One-tap Ahmed Omar Hashem Station sector location fill chips
  document.querySelectorAll("[data-fill-location]").forEach((chip) => {
    chip.addEventListener("click", () => {
      const val = chip.dataset.fillLocation || "";
      const input = document.querySelector(
        'input[name="work_location_text"], input[name="optional_work_location"], input[name="location"]'
      );
      if (input) {
        input.value = val;
        input.focus();
      }
      document.querySelectorAll("[data-fill-location]").forEach((c) => {
        c.classList.toggle("active", c === chip);
      });
    });
  });

  // CSP-safe native print button handler
  document.querySelectorAll("[data-print-page]").forEach((btn) => {
    btn.addEventListener("click", () => {
      window.print();
    });
  });

  // Mobile sidebar drawer toggle (LTR & RTL safe)
  const menuBtn = document.getElementById("mobile-menu-toggle");
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("mobile-backdrop");
  const setDrawer = (open) => {
    if (!sidebar) return;
    sidebar.classList.toggle("mobile-open", open);
    if (backdrop) backdrop.hidden = !open;
    if (menuBtn) menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
  };
  if (menuBtn && sidebar) {
    menuBtn.addEventListener("click", () => {
      setDrawer(!sidebar.classList.contains("mobile-open"));
    });
  }
  if (backdrop) {
    backdrop.addEventListener("click", () => setDrawer(false));
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") setDrawer(false);
  });

  // Register conservative PWA service worker (caches public /static/ assets only)
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  // Mobile-first Environmental NCR camera & gallery multi-photo preview + remove before submit
  document.querySelectorAll("input[type='file'][data-ncr-photo-input]").forEach((input) => {
    input.addEventListener("change", () => {
      const containerId = input.dataset.ncrPhotoInput;
      const container = document.getElementById(containerId);
      if (!container) return;
      const inputKey = input.name || "photos";
      container.querySelectorAll(`[data-preview-for="${inputKey}"]`).forEach((el) => el.remove());

      const files = Array.from(input.files || []);
      files.forEach((file, idx) => {
        if (!file.type || !file.type.startsWith("image/")) return;
        const wrap = document.createElement("div");
        wrap.className = "ncr-photo-thumb";
        wrap.dataset.previewFor = inputKey;

        const img = document.createElement("img");
        img.alt = file.name;
        const reader = new FileReader();
        reader.onload = (ev) => { img.src = ev.target.result; };
        reader.readAsDataURL(file);

        const caption = document.createElement("div");
        caption.className = "small muted";
        caption.textContent = file.name.slice(0, 26);

        const rmBtn = document.createElement("button");
        rmBtn.type = "button";
        rmBtn.className = "quiet small";
        rmBtn.style.color = "#b91c1c";
        rmBtn.textContent = "Remove";
        rmBtn.addEventListener("click", () => {
          const dt = new DataTransfer();
          Array.from(input.files || []).forEach((f, i) => {
            if (i !== idx) dt.items.add(f);
          });
          input.files = dt.files;
          wrap.remove();
        });

        wrap.appendChild(img);
        wrap.appendChild(caption);
        wrap.appendChild(rmBtn);
        container.appendChild(wrap);
      });
    });
  });

  // Upload progress indicator for NCR photo forms (CSP-safe progressive enhancement)
  document.querySelectorAll("form.ncr-upload-form").forEach((form) => {
    form.addEventListener("submit", (e) => {
      const hasFiles = Array.from(form.querySelectorAll("input[type='file']")).some(
        (inp) => inp.files && inp.files.length > 0
      );
      const bar = form.querySelector("progress.ncr-upload-progress");
      if (!hasFiles || !bar) return;
      e.preventDefault();
      bar.hidden = false;
      bar.value = 5;
      const xhr = new XMLHttpRequest();
      xhr.open("POST", form.action || window.location.href, true);
      xhr.upload.addEventListener("progress", (ev) => {
        if (ev.lengthComputable) {
          bar.value = Math.min(98, Math.round((ev.loaded / ev.total) * 100));
        }
      });
      xhr.addEventListener("load", () => {
        bar.value = 100;
        window.location.href = xhr.responseURL || window.location.href;
      });
      xhr.addEventListener("error", () => {
        bar.hidden = true;
        form.submit();
      });
      xhr.send(new FormData(form));
    });
  });
});
