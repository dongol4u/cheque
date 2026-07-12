// Copyright (c) 2026, Hakem and contributors
// For license information, please see license.txt


const CHEQUE_TRANSITIONS = {
	Incoming: {
		Received: [
			"Under Collection",
			"Endorsed",
			"Returned",
		],
		"Under Collection": [
			"Collected",
			"Bounced",
		],
		Bounced: [
			"Under Collection",
			"Endorsed",
			"Returned",
		],
	},
	Outgoing: {
		Issued: [
			"Delivered",
			"Cancelled",
		],
		Delivered: [
			"Presented",
			"Cancelled",
		],
		Presented: [
			"Cleared",
			"Cancelled",
		],
	},
};


const STATUS_COLORS = {
	Draft: "gray",

	Received: "blue",
	"Under Collection": "orange",
	Bounced: "red",
	Collected: "green",
	Endorsed: "purple",
	Returned: "gray",

	Issued: "blue",
	Delivered: "orange",
	Presented: "purple",
	Cleared: "green",
	Cancelled: "red",
};


const ACTION_LABELS = {
	"Under Collection": __("Send to Collection"),
	Collected: __("Mark as Collected"),
	Bounced: __("Mark as Bounced"),
	Endorsed: __("Endorse Cheque"),
	Returned: __("Return to Customer"),

	Delivered: __("Mark as Delivered"),
	Presented: __("Mark as Presented"),
	Cleared: __("Mark as Cleared"),
	Cancelled: __("Cancel Cheque"),
};


frappe.ui.form.on("Cheque Entry", {
	refresh(frm) {
		set_bank_account_field(frm);
		set_status_indicator(frm);
		set_status_intro(frm);
		add_cheque_action_buttons(frm);
		add_reference_buttons(frm);
	},

	cheque_entry_type(frm) {
		set_bank_account_field(frm);
		
		if (frm.doc.cheque_entry_type === "Incoming") {
			frm.set_value("bank_account", null);
		}
	},

});


function set_status_indicator(frm) {
	if (!frm.doc.current_status) {
		return;
	}

	const color = STATUS_COLORS[frm.doc.current_status] || "gray";

	frm.page.set_indicator(
		__(frm.doc.current_status),
		color
	);
}


function set_status_intro(frm) {
	frm.set_intro("");

	if (frm.doc.docstatus === 0) {
		frm.set_intro(
			__(
				"Save and submit the cheque to create the initial Journal Entry."
			),
			"blue"
		);

		return;
	}

	if (frm.doc.docstatus === 2) {
		frm.set_intro(
			__(
				"This cheque entry is cancelled. Its linked Journal Entry has also been cancelled."
			),
			"red"
		);

		return;
	}

	if (frm.doc.is_closed) {
		frm.set_intro(
			__(
				"This cheque has reached a final status and no further movements are allowed."
			),
			"green"
		);

		return;
	}

	const allowed_transitions = get_allowed_transitions(frm);

	if (!allowed_transitions.length) {
		return;
	}

	const actions = allowed_transitions
		.map(status => __(ACTION_LABELS[status] || status))
		.join(", ");

	frm.set_intro(
		__(
			"Current Status: {0}. Available Actions: {1}.",
			[
				__(frm.doc.current_status),
				actions,
			]
		),
		"blue"
	);
}


function add_cheque_action_buttons(frm) {
	// Only submitted and open cheques can have new movements.
	if (frm.doc.docstatus !== 1 || frm.doc.is_closed) {
		return;
	}

	const allowed_transitions = get_allowed_transitions(frm);

	allowed_transitions.forEach(to_status => {
		const label = ACTION_LABELS[to_status] || __(to_status);

		frm.add_custom_button(
			label,
			() => create_cheque_movement(frm, to_status),
			__("Cheque Actions")
		);
	});
}


function get_allowed_transitions(frm) {
	return (
		CHEQUE_TRANSITIONS?.[frm.doc.cheque_entry_type]?.[
			frm.doc.current_status
		] || []
	);
}


function create_cheque_movement(frm, to_status) {
	frappe.new_doc("Cheque Movement", {
		cheque_entry: frm.doc.name,
		posting_date: frappe.datetime.get_today(),

		from_status: frm.doc.current_status,
		to_status: to_status,

		cheque_entry_type: frm.doc.cheque_entry_type,
		cheque_no: frm.doc.cheque_no,
		cheque_date: frm.doc.cheque_date,
		amount: frm.doc.amount,

		company: frm.doc.company,
		party_type: frm.doc.party_type,
		party: frm.doc.party,

		cheque_account: frm.doc.cheque_account,

		bank_account:
			frm.doc.cheque_entry_type === "Outgoing"
				? frm.doc.bank_account
				: null,
	});
}


function set_bank_account_field(frm) {
	const is_outgoing =
		frm.doc.cheque_entry_type === "Outgoing";

	frm.toggle_display(
		"bank_account",
		is_outgoing
	);

	frm.toggle_reqd(
		"bank_account",
		is_outgoing
	);
}

function add_reference_buttons(frm) {
	if (frm.doc.journal_entry) {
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

	if (!frm.is_new()) {
		frm.add_custom_button(
			__("Cheque Movements"),
			() => {
				frappe.set_route(
					"List",
					"Cheque Movement",
					"List",
					{
						cheque_entry: frm.doc.name,
					}
				);
			},
			__("View")
		);
	}

	if (frm.doc.docstatus > 0) {
		frm.add_custom_button(
			__("General Ledger"),
			() => {
				frappe.route_options = {
					voucher_no: frm.doc.journal_entry,
					from_date: frm.doc.posting_date,
					to_date: frappe.datetime.get_today(),
					company: frm.doc.company,
					show_cancelled_entries:
						frm.doc.docstatus === 2,
				};

				frappe.set_route(
					"query-report",
					"General Ledger"
				);
			},
			__("View")
		);
	}
	
	if (frm.doc.journal_entry) {
	frm.add_custom_button(
		__("Payment Ledger"),
		() => {
			frappe.route_options = {
				voucher_no: frm.doc.journal_entry,
				company: frm.doc.company,
			};

			frappe.set_route(
				"List",
				"Payment Ledger Entry",
				"List"
			);
		},
		__("View")
	);
}
}