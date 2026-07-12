// Copyright (c) 2026, Hakem and contributors
// For license information, please see license.txt

frappe.query_reports["Overdue Open Cheques"] = {
	//filters: [
		// {
		// 	"fieldname": "my_filter",
		// 	"label": __("My Filter"),
		// 	"fieldtype": "Data",
		// 	"reqd": 1,
		// },
	//],

	formatter(value, row, column, data, default_formatter) {

		value = default_formatter(value, row, column, data);

		if (!data) {
			return value;
		}

		if (column.fieldname === "cheque_entry_type") {

			const colors = {Incoming: "green", Outgoing: "red",};

			if (colors[data.cheque_entry_type]) {
				return `<span class="indicator-pill ${colors[data.cheque_entry_type]}">
					${value}
				</span>`;
			}
		}

		if (column.fieldname === "current_status") {

			const colors = {
				"Received": "blue",
				"Under Collection": "orange",
				"Bounced": "red",
				"Issued": "purple",
				"Delivered": "cyan",
				"Presented": "yellow",
			};

			if (colors[data.current_status]) {
				return `<span class="indicator-pill ${colors[data.current_status]}">
					${value}
				</span>`;
			}
		}

		return value;
	}

};
