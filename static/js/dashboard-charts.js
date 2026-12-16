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
      const palette = ["#013d7d", "#0055b3", "#2997ff", "#1d6f42", "#b45309", "#c81e1e", "#475569"];
      const pointValueLabelsPlugin = {
        id: "pointValueLabels",
        afterDatasetsDraw(chart) {
          if (chart.config.type !== "line") return;
          const { ctx } = chart;
          const meta = chart.getDatasetMeta(0);
          const dataset = chart.data.datasets[0];
          if (!meta || !meta.data) return;
          const suffix = chart.canvas.id === "chart-observation-quality" ? "%" : "";
          ctx.save();
          ctx.font = "600 11px system-ui, -apple-system, sans-serif";
          ctx.fillStyle = "#0f172a";
          ctx.textAlign = "center";
          ctx.textBaseline = "bottom";
          meta.data.forEach((pt, idx) => {
            const val = dataset.data[idx];
            if (val === null || val === undefined) return;
            ctx.fillText(`${val}${suffix}`, pt.x, pt.y - 8);
          });
          ctx.restore();
        },
      };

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

        const rawLabels = Array.isArray(series.labels) && series.labels.length ? series.labels : [noDataLabel];
        const rawValues = Array.isArray(series.values) && series.values.length ? series.values : [0];
        const isLine = type === "line";
        const isBar = type === "bar";
        const isQuality = canvasId === "chart-observation-quality";
        const maxVal = Math.max(0, ...rawValues.map((v) => Number(v) || 0));

        // Pie/Doughnut charts with all-zero values render invisibly unless given a neutral empty slice
        let chartDataValues = rawValues;
        let chartColors = isLine ? "rgba(1, 61, 125, 0.14)" : palette;
        if ((type === "pie" || type === "doughnut") && maxVal === 0) {
          chartDataValues = [1];
          chartColors = ["#cbd5e1"];
        }

        const options = {
          responsive: true,
          maintainAspectRatio: false,
          layout: { padding: { top: 20, right: 16, bottom: 6, left: 10 } },
          interaction: { mode: "index", intersect: false },
          plugins: {
            legend: { display: type === "pie" || type === "doughnut" },
          },
        };

        if (isLine || isBar) {
          options.scales = {
            y: {
              beginAtZero: true,
              max: isQuality ? 105 : undefined,
              suggestedMax: isQuality ? 105 : Math.max(5, maxVal + 2),
              ticks: {
                precision: 0,
              },
            },
            x: {
              offset: isLine,
              grid: {
                display: isLine,
                color: "rgba(148, 163, 184, 0.15)",
              },
            },
          };
        }

        new window.Chart(canvas, {
          type,
          plugins: isLine ? [pointValueLabelsPlugin] : [],
          data: {
            labels: (type === "pie" || type === "doughnut") && maxVal === 0 ? [noDataLabel] : rawLabels,
            datasets: [
              {
                label,
                data: chartDataValues,
                backgroundColor: chartColors,
                borderColor: "#013d7d",
                borderWidth: isLine ? 3 : 1.5,
                tension: 0.25,
                fill: isLine,
                showLine: isLine,
                spanGaps: isLine,
                borderRadius: isBar ? 6 : 0,
                pointRadius: isLine ? 6 : 0,
                pointHoverRadius: isLine ? 8 : 0,
                pointBackgroundColor: isLine ? "#013d7d" : undefined,
                pointBorderColor: isLine ? "#ffffff" : undefined,
                pointBorderWidth: isLine ? 2 : 0,
              },
            ],
          },
          options,
        });
      });
    })
    .catch(() => {});
});
