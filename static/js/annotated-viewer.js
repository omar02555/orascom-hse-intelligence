// Interactive CSP-compliant Annotated Image Viewer for YOLO + ORASCOM HSE Intelligence
document.addEventListener("DOMContentLoaded", () => {
  const root = document.getElementById("visual-annotation-root");
  if (!root || !root.dataset.detectionUrl) return;

  const isAr = document.documentElement.lang === "ar";
  const stage = document.getElementById("anno-zoom-stage");
  const overlay = document.getElementById("anno-overlay-layer");
  const zoomReadout = document.getElementById("anno-zoom-readout");
  const paneAnnotated = document.getElementById("anno-pane-annotated");
  const paneOriginal = document.getElementById("anno-pane-original");
  const inspectorCard = document.getElementById("detection-inspector-card");

  const inspTitle = document.getElementById("insp-title");
  const inspRaw = document.getElementById("insp-raw-yolo");
  const inspAi = document.getElementById("insp-ai-review");
  const inspHuman = document.getElementById("insp-human-status");
  const verifyObjInput = document.getElementById("verify-detected-object-id");
  const verifyDescInput = document.getElementById("verify-corrected-desc");
  const verifyActInput = document.getElementById("verify-corrected-action");

  let zoom = 1.0;
  let showAll = true;
  let showRejected = false;
  const activeLayers = new Set([
    "CONFIRMED_HAZARD",
    "POTENTIAL_HAZARD",
    "PPE_ISSUE",
    "DETECTED_OBJECT",
    "VERIFIED_SAFE",
  ]);
  let detections = [];
  let selectedId = null;

  const setZoom = (val) => {
    zoom = Math.max(0.5, Math.min(3.0, val));
    if (stage) {
      stage.style.transform = `scale(${zoom.toFixed(2)})`;
    }
    const origStage = document.getElementById("anno-orig-zoom-stage");
    if (origStage) {
      origStage.style.transform = `scale(${zoom.toFixed(2)})`;
    }
    if (zoomReadout) {
      zoomReadout.textContent = `${Math.round(zoom * 100)}%`;
    }
  };

  const selectDetection = (det) => {
    if (!det) return;
    selectedId = det.id;
    renderBoxes();
    if (inspectorCard) inspectorCard.hidden = false;
    const raw = det.raw_yolo;
    const ai = det.ai_assessment;
    const eff = det.effective_state;
    const hum = det.human_verification;

    if (inspTitle) {
      inspTitle.textContent = `${raw.detection_id} · ${raw.object_category} (${raw.confidence_pct}%) — ${eff.classification_label}`;
      inspTitle.style.color = eff.color_hex;
    }
    if (inspRaw) {
      inspRaw.textContent =
        `Label: ${raw.raw_label} -> ${raw.object_category} | Conf: ${raw.confidence_pct}% | Box: [${raw.bbox_xyxy.join(", ")}]`;
    }
    if (inspAi) {
      const agree = ai.yolo_agreement === "DISAGREES_FALSE_POSITIVE"
        ? (isAr ? "تعارض مع YOLO (احتمال رصد خاطئ): " : "AI Disagrees (Possible False Positive): ") + (ai.disagreement_reason || "")
        : ai.yolo_agreement === "UNCERTAIN"
        ? (isAr ? "غير مؤكد: " : "Uncertain: ") + (ai.disagreement_reason || "")
        : (isAr ? "تقييم النظام: " : "Assessment: ");
      inspAi.textContent = `${agree}${eff.explanation || ""}` + (eff.recommended_action ? ` | Action: ${eff.recommended_action}` : "");
    }
    if (inspHuman) {
      inspHuman.textContent = hum
        ? `${hum.decision_label} — ${hum.reviewed_by} (${hum.reviewed_at})${hum.reviewer_notes ? ": " + hum.reviewer_notes : ""}`
        : (isAr ? "لم يتم التحقق البشري بعد (بانتظار مراجعة المهندس أو المدير)" : "Pending human verification");
    }
    if (verifyObjInput) verifyObjInput.value = det.id;
    if (verifyDescInput) verifyDescInput.value = eff.explanation || "";
    if (verifyActInput) verifyActInput.value = eff.recommended_action || "";
  };

  const renderBoxes = () => {
    if (!overlay) return;
    overlay.innerHTML = "";
    if (!showAll) return;

    detections.forEach((det) => {
      const eff = det.effective_state;
      if (eff.hidden && !showRejected) return;
      if (!eff.hidden && !activeLayers.has(eff.classification)) return;

      const [nx1, ny1, nx2, ny2] = det.raw_yolo.bbox_norm;
      const boxBtn = document.createElement("button");
      boxBtn.type = "button";
      boxBtn.className = "anno-bbox" + (det.id === selectedId ? " is-selected" : "") + (eff.hidden ? " is-rejected" : "");
      boxBtn.style.left = `${(nx1 * 100).toFixed(3)}%`;
      boxBtn.style.top = `${(ny1 * 100).toFixed(3)}%`;
      boxBtn.style.width = `${Math.max(1.2, (nx2 - nx1) * 100).toFixed(3)}%`;
      boxBtn.style.height = `${Math.max(1.2, (ny2 - ny1) * 100).toFixed(3)}%`;
      boxBtn.style.borderColor = eff.hidden ? "#64748b" : eff.color_hex;
      boxBtn.dataset.detectionId = det.id;

      const labelSpan = document.createElement("span");
      labelSpan.className = "anno-bbox-label";
      labelSpan.style.backgroundColor = eff.hidden ? "#64748b" : eff.color_hex;
      if (eff.classification === "PPE_ISSUE") {
        labelSpan.style.color = "#0f172a";
      }
      labelSpan.textContent = `${det.raw_yolo.detection_id} · ${det.raw_yolo.object_category} (${det.raw_yolo.confidence_pct}%)`;
      boxBtn.appendChild(labelSpan);

      boxBtn.addEventListener("click", () => selectDetection(det));
      overlay.appendChild(boxBtn);
    });
  };

  // Wire controls
  document.querySelectorAll("[data-anno-zoom]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const op = btn.dataset.annoZoom;
      if (op === "in") setZoom(zoom + 0.25);
      else if (op === "out") setZoom(zoom - 0.25);
      else setZoom(1.0);
    });
  });

  const toggleAllBtn = document.getElementById("anno-toggle-all");
  if (toggleAllBtn) {
    toggleAllBtn.addEventListener("click", () => {
      showAll = !showAll;
      toggleAllBtn.classList.toggle("active", showAll);
      renderBoxes();
    });
  }

  const toggleRejectedBtn = document.getElementById("anno-toggle-rejected");
  if (toggleRejectedBtn) {
    toggleRejectedBtn.addEventListener("click", () => {
      showRejected = !showRejected;
      toggleRejectedBtn.classList.toggle("active", showRejected);
      renderBoxes();
    });
  }

  document.querySelectorAll("[data-anno-layer]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const layer = btn.dataset.annoLayer;
      if (activeLayers.has(layer)) {
        activeLayers.delete(layer);
        btn.classList.remove("active");
      } else {
        activeLayers.add(layer);
        btn.classList.add("active");
      }
      renderBoxes();
    });
  });

  document.querySelectorAll("[data-anno-view]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.dataset.annoView;
      document.querySelectorAll("[data-anno-view]").forEach((b) => b.classList.toggle("active", b === btn));
      if (!paneAnnotated || !paneOriginal) return;
      if (mode === "annotated") {
        paneAnnotated.hidden = false;
        paneOriginal.hidden = true;
      } else if (mode === "original") {
        paneAnnotated.hidden = true;
        paneOriginal.hidden = false;
      } else {
        paneAnnotated.hidden = false;
        paneOriginal.hidden = false;
      }
    });
  });

  fetch(root.dataset.detectionUrl, { credentials: "same-origin" })
    .then((r) => r.json())
    .then((data) => {
      detections = data.detected_objects || [];
      renderBoxes();
      if (detections.length > 0) {
        selectDetection(detections[0]);
      }
      document.querySelectorAll("[data-select-detection]").forEach((rowBtn) => {
        rowBtn.addEventListener("click", () => {
          const match = detections.find((d) => d.id === rowBtn.dataset.selectDetection);
          if (match) {
            selectDetection(match);
            if (inspectorCard) inspectorCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
          }
        });
      });
    })
    .catch(() => {});
});
