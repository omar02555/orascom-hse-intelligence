// Renders all 10 Chart.js Manager Dashboard charts with Orascom Navy palette & EN/AR labels
document.addEventListener("DOMContentLoaded", () => {
  const container = document.getElementById("manager-charts-root");
  if (!container || typeof window.Chart === "undefined") return;

  const endpoint = container.dataset.chartsUrl;
  if (!endpoint) return;

  const isAr = document.documentElement.lang === "ar";
  const noDataLabel = isAr ? "لا توجد بيانات بعد" : "No Data Yet";

  fetch(endpoint, { credentials: "same-origin" })
    .then((resp) => resp.json())
    .then((data) => {
      const palette = ["#013d7d", "#0055b3", "#2997ff", "#1d6f42", "#b45309", "#c81e1e"];
      const chartSpecs = [
        ["chart-engineer-comparison", "bar", isAr ? "مقارنة نشاط المهندسين" : "Engineer Activity Comparison", data.engineer_comparison],
        ["chart-activity-timeline", "line", isAr ? "الخط الزمني للأنشطة" : "Engineer Activity Timeline", data.activity_timeline],
        ["chart-hazard-categories", "doughnut", isAr ? "توزيع فئات المخاطر" : "Hazard Category Distribution", data.hazard_categories],
        ["chart-critical-split", "pie", isAr ? "المخاطر الحرجة مقابل غير الحرجة" : "Critical vs Non-Critical Findings", data.critical_vs_non_critical],
        ["chart-near-miss-trends", "line", isAr ? "اتجاهات الحوادث الوشيكة" : "Near Miss Trends", data.near_miss_trends],
        ["chart-action-effectiveness", "bar", isAr ? "فعالية الإجراءات التصحيحية" : "Corrective Action Effectiveness", data.action_effectiveness],
        ["chart-before-after", "doughnut", isAr ? "نتائج قبل / بعد" : "Before / After Outcomes", data.before_after_outcomes],
        ["chart-repeated-hazards", "bar", isAr ? "المخاطر المتكررة" : "Repeated Hazard Trends", data.repeated_hazards],
        ["chart-observation-quality", "line", isAr ? "جودة الملاحظات (%)" : "Observation Quality Trends (%)", data.observation_quality],
        ["chart-cumulative-volume", "line", isAr ? "حجم الأنشطة التراكمي" : "Activity Volume Over Time", data.cumulative_volume],
      ];

      chartSpecs.forEach(([canvasId, type, label, series]) => {
        const canvas = document.getElementById(canvasId);
        if (!canvas || !series) return;
        new window.Chart(canvas, {
          type,
          data: {
            labels: series.labels.length ? series.labels : [noDataLabel],
            datasets: [
              {
                label,
                data: series.values.length ? series.values : [0],
                backgroundColor: type === "line" ? "rgba(1, 61, 125, 0.14)" : palette,
                borderColor: "#013d7d",
                borderWidth: type === "line" ? 2.5 : 1.5,
                tension: 0.25,
                fill: type === "line",
                borderRadius: type === "bar" ? 6 : 0,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: type === "pie" || type === "doughnut" } },
          },
        });
      });
    })
    .catch(() => {});
});
