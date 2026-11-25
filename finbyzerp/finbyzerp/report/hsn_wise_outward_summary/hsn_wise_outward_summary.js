// Copyright (c) 2016, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt
/* eslint-disable */


frappe.query_reports["HSN WISE OUTWARD SUMMARY"] = {
	"filters": [
		{
			"fieldname":"company",
			"label": __("Company"),
			"fieldtype": "Link",
			"options": "Company",
			"reqd": 1,
			"default": frappe.defaults.get_user_default("Company"),
			"on_change": report => india_compliance.set_gstin_filter_options(report, true)
		},
		{
			"fieldname":"gst_hsn_code",
			"label": __("HSN/SAC"),
			"fieldtype": "Link",
			"options": "GST HSN Code",
			"width": "80"
		},
		{
			"fieldname":"company_gstin",
			"label": __("Company GSTIN"),
			"fieldtype": "Autocomplete",
            "reqd": 1,
            get_query: function () {
                return india_compliance.get_gstin_query(
                    frappe.query_report.get_filter_value("company"), "Company", true
                );
            },
			"width": "80"
		},
		{
			"fieldname":"from_date",
			"label": __("From Date"),
			"fieldtype": "Date",
			"default":frappe.datetime.add_months(frappe.datetime.month_start(), -1),
			"width": "80"
		},
		{
			"fieldname":"to_date",
			"label": __("To Date"),
			"fieldtype": "Date",
			"default":frappe.datetime.add_days(frappe.datetime.month_start(), -1),
			"width": "80"
		},

	],
	onload: (report) => {
		india_compliance.set_gstin_filter_options(report, true, false);

		report.page.add_inner_button(__("Download JSON"), function () {
			var filters = report.get_values();

			frappe.call({
				method: 'finbyzerp.finbyzerp.report.hsn_wise_outward_summary.hsn_wise_outward_summary.get_json',
				args: {
					data: report.data,
					report_name: report.report_name,
					filters: filters
				},
				callback: function(r) {
					if (r.message) {
                        india_compliance.trigger_file_download(
                            JSON.stringify(r.message.data, null, 2), r.message.filename
                        );
					}
				}
			});
		});
	}
};