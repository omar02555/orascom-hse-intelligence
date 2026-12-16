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
});
