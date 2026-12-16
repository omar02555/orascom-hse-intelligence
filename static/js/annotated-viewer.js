// Interactive CSP-compliant 3-Way Annotated Image Viewer (Original | YOLO | ORASCOM HSE Intelligence)
document.addEventListener("DOMContentLoaded", () => {
  const root = document.getElementById("visual-annotation-root");
  if (!root || !root.dataset.detectionUrl) return;

  const isAr = document.documentElement.lang === "ar";
  const stage = document.getElementById("anno-zoom-stage");
  const origStage = document.getElementById("anno-orig-zoom-stage");
  const aiStage = document.getElementById("anno-ai-zoom-stage");
  const aiStageImg = document.getElementById("anno-ai-stage-img");
  const overlay = document.getElementById("anno-overlay-layer");
  const aiOverlay = document.getElementById("anno-ai-overlay-layer");
  const zoomReadout = document.getElementById("anno-zoom-readout");
  const paneAnnotated = document.getElementById("anno-pane-annotated");
  const paneOriginal = document.getElementById("anno-pane-original");
  const paneAiAnnotated = document.getElementById("anno-pane-ai-annotated");
  const inspectorCard = document.getElementById("detection-inspector-card");

  const inspTitle = document.getElementById("insp-title");
  const inspSourceLabel = document.getElementById("insp-source-label");
  const inspRaw = document.getElementById("insp-raw-yolo");
  const inspAi = document.getElementById("insp-ai-review");
  const inspHuman = document.getElementById("insp-human-status");
  const verifyForm = inspectorCard ? inspectorCard.querySelector("form") : null;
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
  let aiBoxes = [];
  let selectedId = null;

  const setZoom = (val) => {
    zoom = Math.max(0.5, Math.min(3.0, val));
    const tf = `scale(${zoom.toFixed(2)})`;
    if (stage) stage.style.transform = tf;
    if (origStage) origStage.style.transform = tf;
    if (aiStage) aiStage.style.transform = tf;
    if (zoomReadout) zoomReadout.textContent = `${Math.round(zoom * 100)}%`;
  };

  const selectAiBox = (box) => {
    if (!box) return;
    selectedId = box.box_id;
    renderBoxes();
    if (inspectorCard) inspectorCard.hidden = false;
    if (verifyForm) verifyForm.hidden = true;
    if (inspSourceLabel) {
      inspSourceLabel.textContent = isAr ? "مربع رصد المخاطر (AI):" : "AI Hazard Spatial Region:";
    }
    if (inspTitle) {
      inspTitle.textContent = `${box.box_id} · ${box.title} (${box.severity}) — ${box.classification_label}`;
      inspTitle.style.color = box.color_hex;
    }
    if (inspRaw) {
      inspRaw.textContent = `Region: [${box.bbox_xyxy.join(", ")}] | Category: ${box.category || "-"} | Type: ${box.observation_kind}`;
    }
    if (inspAi) {
      inspAi.textContent = `${box.explanation || ""}` + (box.recommended_action ? ` | Action: ${box.recommended_action}` : "");
    }
    if (inspHuman) {
      inspHuman.textContent = isAr
        ? "استخدم نموذج التحقق أسفل تفاصيل الخطر لتأكيد أو تعديل هذه الملاحظة."
        : "Use the hazard card verification form below to confirm or annotate this finding.";
    }
  };

  const selectDetection = (det) => {
    if (!det) return;
    selectedId = det.id;
    renderBoxes();
    if (inspectorCard) inspectorCard.hidden = false;
    if (verifyForm) verifyForm.hidden = false;
    if (inspSourceLabel) {
      inspSourceLabel.textContent = isAr ? "مخرجات الرصد الأولية (YOLO):" : "Raw YOLO Output:";
    }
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
    if (overlay) {
      overlay.innerHTML = "";
      if (showAll) {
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
      }
    }

    if (aiStageImg) {
      const targetSrc = showAll ? aiStageImg.dataset.aiSrc : aiStageImg.dataset.origSrc;
      if (targetSrc && aiStageImg.getAttribute("src") !== targetSrc) {
        aiStageImg.setAttribute("src", targetSrc);
      }
    }

    if (aiOverlay) {
      aiOverlay.innerHTML = "";
      if (showAll) {
        aiBoxes.forEach((box) => {
          if (!activeLayers.has(box.classification)) return;
          const [nx1, ny1, nx2, ny2] = box.bbox_norm;
          const hitBtn = document.createElement("button");
          hitBtn.type = "button";
          hitBtn.className = "anno-bbox anno-bbox-hit" + (box.box_id === selectedId ? " is-selected" : "");
          hitBtn.style.left = `${(nx1 * 100).toFixed(3)}%`;
          hitBtn.style.top = `${(ny1 * 100).toFixed(3)}%`;
          hitBtn.style.width = `${Math.max(1.5, (nx2 - nx1) * 100).toFixed(3)}%`;
          hitBtn.style.height = `${Math.max(1.5, (ny2 - ny1) * 100).toFixed(3)}%`;
          hitBtn.style.borderColor = box.color_hex;
          hitBtn.title = `${box.box_id} · ${box.title}`;
          hitBtn.addEventListener("click", () => selectAiBox(box));
          aiOverlay.appendChild(hitBtn);
        });
      }
    }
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
      if (!paneOriginal) return;
      if (mode === "annotated") {
        if (paneAnnotated) paneAnnotated.hidden = false;
        paneOriginal.hidden = true;
        if (paneAiAnnotated) paneAiAnnotated.hidden = true;
      } else if (mode === "original") {
        if (paneAnnotated) paneAnnotated.hidden = true;
        paneOriginal.hidden = false;
        if (paneAiAnnotated) paneAiAnnotated.hidden = true;
      } else if (mode === "ai") {
        if (paneAnnotated) paneAnnotated.hidden = true;
        paneOriginal.hidden = true;
        if (paneAiAnnotated) paneAiAnnotated.hidden = false;
      } else {
        if (paneAnnotated) paneAnnotated.hidden = false;
        paneOriginal.hidden = false;
        if (paneAiAnnotated) paneAiAnnotated.hidden = false;
      }
    });
  });

  fetch(root.dataset.detectionUrl, { credentials: "same-origin" })
    .then((r) => r.json())
    .then((data) => {
      detections = data.detected_objects || [];
      aiBoxes = data.ai_hazard_boxes || [];
      renderBoxes();
      if (aiBoxes.length > 0) {
        selectAiBox(aiBoxes[0]);
      } else if (detections.length > 0) {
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
