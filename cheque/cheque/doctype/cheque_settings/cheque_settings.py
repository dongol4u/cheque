# Copyright (c) 2026, Hakem and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


# Define a dictionary to map account field names to their corresponding labels in the UI for validation purposes
ACCOUNT_FIELDS = {
	"default_notes_receivable_account": _("Default Notes Receivable Account"),
	"default_under_collection_account": _("Default Under Collection Account"),
	"default_notes_payable_account": _("Default Notes Payable Account"),
	"default_notes_payable_under_clearing_account": _("Default Notes Payable Under Clearing Account"),
}


class ChequeSettings(Document):
	def validate(self):
		# Validate that the company is specified
		if not self.company:
			frappe.throw(_("Company is required."))
		
		# Validate each account field
		for fieldname, label in ACCOUNT_FIELDS.items():
			self.validate_account(self.get(fieldname), label)

	def validate_account(self, account, label):
		# Check if account is provided
		if not account:
			frappe.throw(_("{0} is required.").format(label))
		
		# Get Account details from the database
		details = frappe.db.get_value("Account", account, ["company", "is_group", "disabled"], as_dict=True)
		
		# Account validation checks
		# Account must exist, belong to the specified company, not be a group account, and not be disabled

		if not details:
			frappe.throw(_("Account {0} does not exist.").format(frappe.bold(account)))
		
		if details.company != self.company:
			frappe.throw(_("{0} ({1}) must belong to company {2}.").format(label, frappe.bold(account), frappe.bold(self.company),))
		
		if cint(details.is_group):
			frappe.throw(_("{0} ({1}) cannot be a group account.").format(label, frappe.bold(account)))
		
		if cint(details.disabled):
			frappe.throw(_("{0} ({1}) cannot be a disabled account.").format(label, frappe.bold(account)))
