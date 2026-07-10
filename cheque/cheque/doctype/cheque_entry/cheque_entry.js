// Copyright (c) 2026, Hakem and contributors
// For license information, please see license.txt

frappe.ui.form.on("Cheque Entry", {
	refresh(frm) {
		add_cheque_movement_button(frm);
        set_bank_account_field(frm);
	},
    cheque_entry_type(frm) {
		set_bank_account_field(frm);

		if (frm.doc.cheque_entry_type === "Incoming") {
			frm.set_value("bank_account", null);
		}
	},
});


function add_cheque_movement_button(frm) {
	// Only submitted, open cheque entries can create movements.
	if (frm.doc.docstatus !== 1 || frm.doc.is_closed) {
		return;
	}

	frm.add_custom_button(
		__("Add Cheque Movement"),
		() => {
			frappe.new_doc("Cheque Movement", {
				cheque_entry: frm.doc.name,
				posting_date: frappe.datetime.get_today(),
				from_status: frm.doc.current_status,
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
	);
}

function set_bank_account_field(frm) {
	const is_outgoing = frm.doc.cheque_entry_type === "Outgoing";

	frm.toggle_display("bank_account", is_outgoing);
	frm.toggle_reqd("bank_account", is_outgoing);
}
