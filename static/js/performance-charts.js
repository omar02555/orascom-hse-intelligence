// Renders Individual Engineer 6 Performance Charts & Team Overview Comparison Chart
document.addEventListener("DOMContentLoaded", () => {
  if (typeof window.Chart === "undefined") return;

  const isAr = document.documentElement.lang === "ar";
  const orascomPalette = [
    "#013d7d",
    "#0055b3",
    "#2997ff",
    "#1d6f42",
    "#b45309",
    "#c81e1e",
    "#475569",
  ];
  const noDataLabel = isAr ? "لا توجد بيانات بعد" : "No Data Yet";

  // Individual Engineer Charts
  const engRoot = document.getElementById("engineer-charts-root");
  if (engRoot && engRoot.dataset.chartsUrl) {
    fetch(engRoot.dataset.chartsUrl, { credentials: "same-origin" })
      .then((r) => r.json())
      .then((data) => {
        const specs = [
          [
            "eng-chart-timeline",
            "line",
            isAr ? "وتيرة الأنشطة اليومية" : "Daily Activities",
            data.activity_timeline,
            "#013d7d",
          ],
          [
            "eng-chart-types",
            "doughnut",
            isAr ? "توزيع أنواع الأنشطة" : "Activity Types",
            data.activity_types,
            orascomPalette,
          ],
          [
            "eng-chart-categories",
            "bar",
            isAr ? "فئات المخاطر" : "Hazard Categories",
            data.hazard_categories,
            "#0055b3",
          ],
          [
            "eng-chart-severity",
            "pie",
            isAr ? "مستويات الخطورة" : "Severity Levels",
            data.severity_split,
            ["#c81e1e", "#d97706", "#0055b3", "#1d6f42"],
          ],
          [
            "eng-chart-pipeline",
            "bar",
            isAr ? "مراحل المعالجة" : "Workflow Pipeline",
            data.status_pipeline,
            orascomPalette,
          ],
          [
            "eng-chart-quality",
            "bar",
            isAr ? "مؤشرات الجودة (%)" : "Quality Metrics (%)",
            data.quality_profile,
            "#013d7d",
          ],
        ];

        specs.forEach(([canvasId, type, label, series, colorSpec]) => {
          const canvas = document.getElementById(canvasId);
          if (!canvas || !series) return;
          const labels = series.labels && series.labels.length ? series.labels : [noDataLabel];
          const values = series.values && series.values.length ? series.values : [0];
          const isQuality = canvasId === "eng-chart-quality";
          new window.Chart(canvas, {
            type,
            data: {
              labels,
              datasets: [
                {
                  label,
                  data: values,
                  backgroundColor:
                    type === "line" ? "rgba(1, 61, 125, 0.14)" : colorSpec,
                  borderColor: "#013d7d",
                  borderWidth: type === "line" ? 2.5 : 1,
                  tension: 0.25,
                  fill: type === "line",
                  spanGaps: type === "line",
                  pointRadius: type === "line" ? 5 : 0,
                  pointHoverRadius: type === "line" ? 7 : 0,
                  borderRadius: type === "bar" ? 6 : 0,
                },
              ],
            },
            options: {
              responsive: true,
              maintainAspectRatio: false,
              plugins: {
                legend: { display: type === "pie" || type === "doughnut" },
              },
              scales:
                type === "bar" || type === "line"
                  ? {
                      y: {
                        beginAtZero: true,
                        max: isQuality ? 100 : undefined,
                        ticks: { precision: 0 },
                      },
                      x: {
                        offset: type === "line",
                      },
                    }
                  : undefined,
            },
          });
        });
      })
      .catch(() => {});
  }

  // Manager Performance Index Team Overview Chart
  const teamRoot = document.getElementById("team-performance-chart-root");
  if (teamRoot && teamRoot.dataset.chartsUrl) {
    fetch(teamRoot.dataset.chartsUrl, { credentials: "same-origin" })
      .then((r) => r.json())
      .then((data) => {
        const canvas = document.getElementById("team-comparison-canvas");
        if (!canvas) return;
        const labels = data.labels && data.labels.length ? data.labels : [noDataLabel];
        new window.Chart(canvas, {
          type: "bar",
          data: {
            labels,
            datasets: [
              {
                label: isAr ? "إجمالي الأنشطة" : "Total Activities",
                data: data.activities && data.activities.length ? data.activities : [0],
                backgroundColor: "#013d7d",
                borderRadius: 6,
              },
              {
                label: isAr ? "الإجراءات المسجلة" : "Actions Recorded",
                data: data.actions_recorded && data.actions_recorded.length ? data.actions_recorded : [0],
                backgroundColor: "#0071e3",
                borderRadius: 6,
              },
              {
                label: isAr ? "الإغلاقات المعتمدة" : "Verified Closures",
                data: data.verified_closures && data.verified_closures.length ? data.verified_closures : [0],
                backgroundColor: "#1d6f42",
                borderRadius: 6,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
          },
        });
      })
      .catch(() => {});
  }
});
