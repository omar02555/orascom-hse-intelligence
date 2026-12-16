// Interactive CSP-compliant CAD/P&ID viewer controls for Ahmed Omar Hashem Station
document.addEventListener("DOMContentLoaded", () => {
  const viewport = document.getElementById("pid-viewport");
  const img = document.getElementById("pid-canvas-image");
  const zoomLabel = document.getElementById("pid-zoom-readout");
  if (!viewport || !img) return;

  let scale = 1.0;
  let rotation = 0;
  let highContrast = false;

  const applyTransform = () => {
    img.style.transform = `scale(${scale.toFixed(2)}) rotate(${rotation}deg)`;
    if (zoomLabel) {
      zoomLabel.textContent = `${Math.round(scale * 100)}%`;
    }
  };

  document.querySelectorAll("[data-pid-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.dataset.pidAction;
      if (action === "zoom-in") {
        scale = Math.min(3.5, scale + 0.25);
      } else if (action === "zoom-out") {
        scale = Math.max(0.5, scale - 0.25);
      } else if (action === "rotate") {
        rotation = (rotation + 90) % 360;
      } else if (action === "contrast") {
        highContrast = !highContrast;
        img.classList.toggle("pid-cad-invert", highContrast);
        viewport.classList.toggle("pid-viewport-dark", highContrast);
      } else if (action === "reset") {
        scale = 1.0;
        rotation = 0;
        highContrast = false;
        img.classList.remove("pid-cad-invert");
        viewport.classList.remove("pid-viewport-dark");
        viewport.scrollTo({ top: 0, left: 0 });
      }
      applyTransform();
    });
  });

  // Drag-to-pan inside viewport
  let isDragging = false;
  let startX = 0;
  let startY = 0;
  let startScrollLeft = 0;
  let startScrollTop = 0;

  viewport.addEventListener("mousedown", (ev) => {
    isDragging = true;
    viewport.classList.add("is-grabbing");
    startX = ev.pageX - viewport.offsetLeft;
    startY = ev.pageY - viewport.offsetTop;
    startScrollLeft = viewport.scrollLeft;
    startScrollTop = viewport.scrollTop;
  });
  window.addEventListener("mouseup", () => {
    isDragging = false;
    viewport.classList.remove("is-grabbing");
  });
  viewport.addEventListener("mousemove", (ev) => {
    if (!isDragging) return;
    ev.preventDefault();
    const x = ev.pageX - viewport.offsetLeft;
    const y = ev.pageY - viewport.offsetTop;
    viewport.scrollLeft = startScrollLeft - (x - startX);
    viewport.scrollTop = startScrollTop - (y - startY);
  });
});
