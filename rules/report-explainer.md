# Report explainer

Each Script Report has an explainer below the data. It tells the user what each
column means. When you add a report, or change its columns, filters or
calculation, add or update the explainer in the same change. Do not change a
report only to add an explainer.

## Content

Write in Simplified Technical English (`technical-writing`). Use 2 collapsible sections:

1. **Columns.** What each column is and how it is calculated.
2. **For managers.** The filters, and the settings that change the result (for
   example RIGPL Settings, or Item ROL and ROQ), and how to change them.

## Pattern for v13

The explainer is a `<details>` block below the datatable, inside the report
wrapper. The report JS adds it when the datatable has rendered. The method runs
after each refresh, so remove the old block first.

```js
frappe.query_reports["My Report"] = {
	after_datatable_render() {
		const $report = frappe.query_report.$report;
		$report.find(".report-explainer").remove();
		$report.append(`<div class="report-explainer">
			<details><summary>${__("Columns")}</summary>...</details>
			<details><summary>${__("For managers")}</summary>...</details>
		</div>`);
	},
};
```

Keep the block inside the wrapper. The page reuses the wrapper for the next
report, and a block next to it stays on that report. A report with no rows
shows no explainer.
