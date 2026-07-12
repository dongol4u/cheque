// Copyright (c) 2026, Hakem and contributors
// For license information, please see license.txt

const ALLOWED_TRANSITIONS = {
	Incoming: {
		Received: ["Under Collection", "Endorsed", "Returned"],
		"Under Collection": ["Collected", "Bounced"],
		Bounced: ["Under Collection", "Endorsed", "Returned"],
	},
	Outgoing: {
		Issued: ["Delivered", "Cancelled"],
		Delivered: ["Presented", "Cancelled"],
		Presented: ["Cleared", "Cancelled"],
	},
};


frappe.ui.form.on("Cheque Movement", {
	setup(frm) {
		set_cheque_entry_query(frm);
	},

	refresh(frm) {
		set_to_status_options(frm);
		set_requirement_fields(frm);
		set_movement_indicator(frm);
		set_movement_intro(frm);
		add_reference_buttons(frm);
	},

	cheque_entry(frm) {
		if (!frm.doc.cheque_entry) {
			clear_cheque_snapshot(frm);
			set_to_status_options(frm);
			set_movement_indicator(frm);
			set_movement_intro(frm);
			return;
		}

		load_cheque_entry_details(frm);
	},

	from_status(frm) {
		set_movement_indicator(frm);
		set_movement_intro(frm);
	},

	to_status(frm) {
		set_requirement_fields(frm);
		set_movement_indicator(frm);
		set_movement_intro(frm);
	},
});


function set_cheque_entry_query(frm) {
	frm.set_query("cheque_entry", () => {
		return {
			filters: {
				docstatus: 1,
				is_closed: 0,
			},
		};
	});
}

/*
function set_cheque_entry_query(frm) {
	frm.set_query("cheque_entry", () => {
		return {
			filters: {
				docstatus: 1,
				current_status: [
					"not in",
					[
						"Collected",
						"Cleared",
						"Cancelled",
						"Endorsed",
						"Returned"
					],
				],
			},
		};
	});
}
*/

async function load_cheque_entry_details(frm) {
	const { message } = await frappe.call({
		method: "frappe.client.get",
		args: {
			doctype: "Cheque Entry",
			name: frm.doc.cheque_entry,
		},
	});

	if (!message) {
		return;
	}

	const cheque_entry = message;

	await frm.set_value({
		from_status: cheque_entry.current_status,
		cheque_entry_type: cheque_entry.cheque_entry_type,
		cheque_no: cheque_entry.cheque_no,
		cheque_date: cheque_entry.cheque_date,
		amount: cheque_entry.amount,
		company: cheque_entry.company,
		party_type: cheque_entry.party_type,
		party: cheque_entry.party,
		cheque_account: cheque_entry.cheque_account,
		bank_account: cheque_entry.cheque_entry_type === "Outgoing" ? cheque_entry.bank_account : null,
	});

	set_to_status_options(frm);

	set_requirement_fields(frm);

}


function set_to_status_options(frm) {
	const entry_type = frm.doc.cheque_entry_type;

	const from_status = frm.doc.from_status;

	const allowed = ALLOWED_TRANSITIONS?.[entry_type]?.[from_status] || [];

	frm.set_df_property("to_status", "options", ["", ...allowed].join("\n"));

	if (frm.doc.to_status && !allowed.includes(frm.doc.to_status)) {
		frm.set_value("to_status", "");
	}

	frm.refresh_field("to_status");
}


function set_requirement_fields(frm) {
	const to_status = frm.doc.to_status;

	const is_outgoing = frm.doc.cheque_entry_type === "Outgoing";

	const requires_collection_bank = to_status === "Under Collection";

	const requires_endorsed_supplier = to_status === "Endorsed";

	frm.toggle_display("bank_account", requires_collection_bank || to_status === "Collected" || is_outgoing);

	frm.toggle_reqd("bank_account", requires_collection_bank);

	frm.toggle_display("endorsed_to_supplier", requires_endorsed_supplier);

	frm.toggle_reqd("endorsed_to_supplier", requires_endorsed_supplier);

	// Bank Account is inherited automatically for:
	// 1. Outgoing cheque movements → from Cheque Entry.
	// 2. Collected movements → from the previous Under Collection movement.
	const bank_is_read_only = frm.doc.cheque_entry_type === "Outgoing" || frm.doc.to_status === "Collected";

	frm.set_df_property("bank_account", "read_only", bank_is_read_only ? 1 : 0);

	frm.refresh_field("bank_account");
    
	frm.refresh_field("endorsed_to_supplier");
}


function clear_cheque_snapshot(frm) {
	frm.set_value({
		from_status: "",
		to_status: "",
		cheque_entry_type: "",
		cheque_no: "",
		cheque_date: "",
		amount: 0,
		company: "",
		party_type: "",
		party: "",
		cheque_account: "",
		bank_account: "",
		endorsed_to_supplier: "",
	});
}

const MOVEMENT_STATUS_COLORS = {
	Received: "blue",
	"Under Collection": "orange",
	Collected: "green",
	Bounced: "red",
	Endorsed: "purple",
	Returned: "gray",

	Issued: "blue",
	Delivered: "orange",
	Presented: "purple",
	Cleared: "green",
	Cancelled: "red",
};


function set_movement_indicator(frm) {
	if (!frm.doc.from_status && !frm.doc.to_status) {
		return;
	}

	if (!frm.doc.to_status) {
		frm.page.set_indicator(
			__(frm.doc.from_status || "Draft"),
			MOVEMENT_STATUS_COLORS[frm.doc.from_status] || "gray"
		);

		return;
	}

	const label = __("{0} → {1}", [
		__(frm.doc.from_status),
		__(frm.doc.to_status),
	]);

	const color =
		MOVEMENT_STATUS_COLORS[frm.doc.to_status] || "gray";

	frm.page.set_indicator(label, color);
}

const MOVEMENT_MESSAGES = {
	"Under Collection": __(
		"The cheque will be sent to the selected bank for collection."
	),

	Collected: __(
		"The cheque value will be transferred from the under-collection account to the bank account."
	),

	Bounced: __(
		"The cheque will be returned from the under-collection account to the cheque account."
	),

	Endorsed: __(
		"The cheque will be endorsed to the selected supplier and will be closed."
	),

	Returned: __(
		"The cheque will be returned to the customer and will be closed."
	),

	Delivered: __(
		"The cheque will be marked as delivered. No Journal Entry will be created."
	),

	Presented: __(
		"The cheque will be transferred to the payable-under-clearing account."
	),

	Cleared: __(
		"The cheque value will be deducted from the linked bank account and the cheque will be closed."
	),

	Cancelled: __(
		"The cheque liability will be reversed and the cheque will be closed."
	),
};


function set_movement_intro(frm) {
	frm.set_intro("");

	if (frm.doc.docstatus === 2) {
		frm.set_intro(
			__(
				"This cheque movement is cancelled. The linked Journal Entry has also been cancelled and the cheque status was restored."
			),
			"red"
		);

		return;
	}

	if (!frm.doc.cheque_entry) {
		frm.set_intro(
			__("Select a Cheque Entry to load its current details."),
			"blue"
		);

		return;
	}

	if (!frm.doc.to_status) {
		frm.set_intro(
			__(
				"Select the next status for cheque {0}. Current status: {1}.",
				[
					frm.doc.cheque_no || frm.doc.cheque_entry,
					__(frm.doc.from_status),
				]
			),
			"blue"
		);

		return;
	}

	const message =
		MOVEMENT_MESSAGES[frm.doc.to_status]
		|| __("This movement will update the cheque status.");

	if (frm.doc.docstatus === 1) {
		frm.set_intro(
			__(
				"Movement submitted successfully: {0} → {1}. {2}",
				[
					__(frm.doc.from_status),
					__(frm.doc.to_status),
					message,
				]
			),
			"green"
		);

		return;
	}

	frm.set_intro(
		__(
			"Movement: {0} → {1}. {2}",
			[
				__(frm.doc.from_status),
				__(frm.doc.to_status),
				message,
			]
		),
		"orange"
	);
}


function add_reference_buttons(frm) {
	if (frm.doc.cheque_entry) {
		frm.add_custom_button(
			__("Open Cheque Entry"),
			() => {
				frappe.set_route(
					"Form",
					"Cheque Entry",
					frm.doc.cheque_entry
				);
			},
			__("View")
		);
	}

	if (
		frm.doc.docstatus > 0
		&& frm.doc.journal_entry
	) {
		frm.add_custom_button(
			__("Open Journal Entry"),
			() => {
				frappe.set_route(
					"Form",
					"Journal Entry",
					frm.doc.journal_entry
				);
			},
			__("View")
		);
	}
}


