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
	},

	cheque_entry(frm) {
		if (!frm.doc.cheque_entry) {
			clear_cheque_snapshot(frm);
			set_to_status_options(frm);
			return;
		}

		load_cheque_entry_details(frm);
	},

	to_status(frm) {
		set_requirement_fields(frm);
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

	// Save and server validation will resolve the effective cheque account.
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
