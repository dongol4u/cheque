// Copyright (c) 2026, Hakem and contributors
// For license information, please see license.txt


frappe.listview_settings["Cheque Entry"] = {
	add_fields: [
		"current_status",
		"is_closed",
		"cheque_entry_type",
		"cheque_date",
		"amount",
		"party",
	],

	get_indicator(doc) {
		if (doc.docstatus === 2) {
			return [__("Cancelled"), "red", "docstatus,=,2"];
		}

		const indicators = {
			Draft: ["gray", "current_status,=,Draft"],

			Received: ["blue", "current_status,=,Received"],
			"Under Collection": [
				"orange",
				"current_status,=,Under Collection",
			],
			Bounced: ["red", "current_status,=,Bounced"],
			Collected: ["green", "current_status,=,Collected"],
			Endorsed: ["purple", "current_status,=,Endorsed"],
			Returned: ["gray", "current_status,=,Returned"],

			Issued: ["blue", "current_status,=,Issued"],
			Delivered: ["orange", "current_status,=,Delivered"],
			Presented: ["purple", "current_status,=,Presented"],
			Cleared: ["green", "current_status,=,Cleared"],
			Cancelled: ["red", "current_status,=,Cancelled"],
		};

		const indicator = indicators[doc.current_status];

		if (!indicator) {
			return;
		}

		return [
			__(doc.current_status),
			indicator[0],
			indicator[1],
		];
	},

};