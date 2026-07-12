// Copyright (c) 2026, Hakem and contributors
// For license information, please see license.txt


frappe.listview_settings["Cheque Movement"] = {
	add_fields: [
		"from_status",
		"to_status",
		"cheque_entry_type",
		"posting_date",
		"cheque_entry",
		"amount",
		"journal_entry",
	],

	get_indicator(doc) {
		if (doc.docstatus === 2) {
			return [__("Cancelled"), "red", "docstatus,=,2"];
		}

		if (doc.docstatus === 0) {
			return [__("Draft"), "gray", "docstatus,=,0"];
		}

		const colors = {
			"Under Collection": "orange",
			Collected: "green",
			Bounced: "red",
			Endorsed: "purple",
			Returned: "gray",

			Delivered: "orange",
			Presented: "purple",
			Cleared: "green",
			Cancelled: "red",
		};

		const color = colors[doc.to_status] || "blue";

		return [
			__("{0} → {1}", [
				__(doc.from_status),
				__(doc.to_status),
			]),
			color,
			`to_status,=,${doc.to_status}`,
		];
	},

};

