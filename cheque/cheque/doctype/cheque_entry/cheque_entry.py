# Copyright (c) 2026, Hakem and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from erpnext.accounts.party import get_party_account

class ChequeEntry(Document):

	#v1 validate the cheque_entry before saving
	def validate(self):
		self.validate_posting_date()
		self.validate_amount()
		self.validate_party_type()
		self.validate_bank_account()
		self.validate_settings()
		self.set_cheque_account()
		self.validate_cheque_account()
		self.set_initial_status()

	#v1 validate that the cheque_entry is in Draft status before submission
	def before_submit(self):
		self.validate_initial_status()

	#v3 create the journal entry for the cheque_entry and set the journal_entry field
	def on_submit(self):
		journal_entry = self.create_journal_entry()
		self.db_set("journal_entry", journal_entry.name)
		self.set_submitted_status()

	#v1 validate that there are no submitted cheque_entry movements before cancellation	
	def before_cancel(self):
		self.ignore_linked_doctypes = (
			"GL Entry",
			"Journal Entry",
			"Payment Entry",
			"Payment Ledger Entry",
			"Repost Payment Ledger",
			"Repost Payment Ledger Items",
			"Repost Accounting Ledger",
			"Repost Accounting Ledger Items",
			"Unreconcile Payment",
			"Unreconcile Payment Entries",
			"Advance Payment Ledger Entry",
		)
		self.validate_no_submitted_movements()

	#v3 cancel the journal entry and set the current status to Cancelled and is_closed to 1
	def on_cancel(self):
		self.cancel_journal_entry()
		self.db_set("current_status", "Cancelled")
		self.db_set("is_closed", 1)

	#v1 validate that the posting date is set
	def validate_posting_date(self):
		if not self.posting_date:
			frappe.throw(_("Posting Date is required."))

	#v1 validate that the amount is greater than zero
	def validate_amount(self):
		if flt(self.amount) <= 0:
			frappe.throw(_("Amount must be greater than zero."))

	#v1 validate that the party type is correct based on the cheque_entry type
	def validate_party_type(self):
		if self.cheque_entry_type == "Incoming" and self.party_type != "Customer":
			frappe.throw(_("Incoming cheque entry must be linked to a Customer."))

		if self.cheque_entry_type == "Outgoing" and self.party_type != "Supplier":
			frappe.throw(_("Outgoing cheque entry must be linked to a Supplier."))
	
	#v1 validate that the bank account is set and valid
	def validate_bank_account(self):
		#v1 validate that the bank account is set for outgoing cheque entries
		if self.cheque_entry_type == "Outgoing" and not self.bank_account:
			frappe.throw(_("Bank Account is required for outgoing cheque entries."))
		
		if not self.bank_account:
			return
		#v1 validate that the bank account exists, is a company bank account, belongs to the same company as the cheque_entry, and has an account set
		bank_account = frappe.db.get_value("Bank Account", self.bank_account, ["company", "account", "is_company_account"], as_dict=True)
		
		#v1 validate that the bank account exists
		if not bank_account:
			frappe.throw(_("Bank Account {0} does not exist.").format(frappe.bold(self.bank_account)))
		
		#v1 validate that the bank account is a company bank account
		if not bank_account.is_company_account:
			frappe.throw(_("{0} must be a company bank account.").format(frappe.bold(self.bank_account)))
		
		#v1 validate that the bank account belongs to the same company as the cheque_entry
		if bank_account.company != self.company:
			frappe.throw(_("Bank Account {0} must belong to company {1}.").format(frappe.bold(self.bank_account), frappe.bold(self.company)))
		
		#v1 validate that the bank account has an account set and that it is valid
		if not bank_account.account:
			frappe.throw(_("Please set an Account for Bank Account {0}.").format(frappe.bold(self.bank_account)))
		
		#v1 validate that the account linked to the bank account is valid
		self.validate_account(bank_account.account, _("Bank Account Ledger Account"))

	#v1 validate that the cheque_entry settings exist for the company and that the required accounts are set
	def validate_settings(self):
		if not frappe.db.exists("Cheque Settings", self.company):
			frappe.throw(_("Please create Cheque Settings for company {0}.").format(frappe.bold(self.company)))

		settings = frappe.get_cached_doc("Cheque Settings", self.company)

		required_fields = [
			"default_notes_receivable_account",
			"default_under_collection_account",
			"default_notes_payable_account",
			"default_notes_payable_under_clearing_account",
		]

		for fieldname in required_fields:
			account = settings.get(fieldname)
			if not account:
				frappe.throw(_("Please set {0} in Cheque Settings for company {1}.").format(frappe.bold(frappe.unscrub(fieldname)),frappe.bold(self.company)))

			self.validate_account(account, frappe.unscrub(fieldname))

	# Validation Phase: validate the cheque account and ensure it matches the cheque entry type
	def validate_cheque_account(self):
		"""Validate the cheque account and ensure it matches the cheque entry type."""

		if not self.cheque_account:
			frappe.throw(_("Cheque Account is required."))

		account_details = frappe.db.get_value("Account", self.cheque_account, ["company", "is_group", "disabled", "root_type"], as_dict=True,)

		if not account_details:
			frappe.throw(_("Account {0} does not exist.").format(frappe.bold(self.cheque_account)))

		if account_details.company != self.company:
			frappe.throw(_("Cheque Account {0} must belong to company {1}.").format(frappe.bold(self.cheque_account), frappe.bold(self.company)))

		if cint(account_details.is_group):
			frappe.throw(_("Cheque Account {0} cannot be a group account.").format(frappe.bold(self.cheque_account)))

		if cint(account_details.disabled):
			frappe.throw(_("Cheque Account {0} cannot be a disabled account.").format(frappe.bold(self.cheque_account)))

		expected_root_type = {"Incoming": "Asset", "Outgoing": "Liability",}.get(self.cheque_entry_type)

		if not expected_root_type:
			frappe.throw(_("Invalid Cheque Entry Type."))

		if account_details.root_type != expected_root_type:
			frappe.throw(
				_(
					"Cheque Account {0} must have Root Type {1} "
					"for {2} cheque entries."
				).format(
					frappe.bold(self.cheque_account),
					frappe.bold(expected_root_type),
					frappe.bold(self.cheque_entry_type),
				)
			)

	#v1 validate that the account exists, belongs to the company, is not a group and is not disabled
	def validate_account(self, account, label):
		details = frappe.db.get_value("Account", account, ["company", "is_group", "disabled"], as_dict=True)

		if not details:
			frappe.throw(_("Account {0} does not exist.").format(frappe.bold(account)))

		if details.company != self.company:
			frappe.throw(_("{0} ({1}) must belong to company {2}.").format(label, frappe.bold(account), frappe.bold(self.company)))

		if cint(details.is_group):
			frappe.throw(_("{0} ({1}) cannot be a group account.").format(label, frappe.bold(account)))

		if cint(details.disabled):
			frappe.throw(_("{0} ({1}) cannot be a disabled account.").format(label, frappe.bold(account)))
	
	#v1 set the initial status of the cheque_entry
	def set_initial_status(self):
		if not self.current_status:
			self.current_status = "Draft"

	#v1 validate that the cheque_entry is in Draft status before submission
	def validate_initial_status(self):
		if self.current_status != "Draft":
			frappe.throw(_("Only cheque entries with Draft status can be submitted."))

	#v1 get the cheque_entry settings for the company
	def get_settings(self):
		return frappe.get_cached_doc("Cheque Settings", self.company)

	#v1 get the party account based on the party type, party, and company
	def get_party_account(self):
		return get_party_account(self.party_type, self.party, self.company)

	#v3 build the journal entry accounts for the initial cheque transaction
	def build_journal_entry_accounts(self):
		"""Build Journal Entry Account rows for the initial cheque transaction."""
		
		party_account = self.get_party_account()
		amount = flt(self.amount)

		if self.cheque_entry_type == "Incoming":
			return [
				{
					"account": self.cheque_account,
					"debit_in_account_currency": amount,
					"credit_in_account_currency": 0,
				},
				{
					"account": party_account,
					"party_type": "Customer",
					"party": self.party,
					"debit_in_account_currency": 0,
					"credit_in_account_currency": amount,
					"is_advance": "No",
				},
			]

		if self.cheque_entry_type == "Outgoing":
			return [
				{
					"account": party_account,
					"party_type": "Supplier",
					"party": self.party,
					"debit_in_account_currency": amount,
					"credit_in_account_currency": 0,
					"is_advance": "No",
				},
				{
					"account": self.cheque_account,
					"debit_in_account_currency": 0,
					"credit_in_account_currency": amount,
				},
			]

		frappe.throw(_("Invalid Cheque Entry Type."))
	
	#v3 create and submit the journal entry for the cheque_entry
	def create_journal_entry(self):
		"""Create and submit the Journal Entry for this cheque entry."""

		if self.journal_entry:
			frappe.throw(_("Journal Entry {0} is already linked to this cheque entry.").format(frappe.bold(self.journal_entry)))

		journal_entry = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Journal Entry",
				"company": self.company,
				"posting_date": self.posting_date,
				"user_remark": self.remarks or _("Cheque Entry {0} - Cheque No. {1}").format(self.name, self.cheque_no),
				"accounts": self.build_journal_entry_accounts(),
			}
		)

		journal_entry.flags.ignore_permissions = True
		journal_entry.insert()
		journal_entry.submit()

		return journal_entry

	#v3 cancel the journal entry linked to the cheque_entry
	def cancel_journal_entry(self):
		"""Cancel the submitted Journal Entry linked to this cheque entry."""

		if not self.journal_entry:
			frappe.throw(_("No Journal Entry is linked to cheque entry {0}.").format(frappe.bold(self.name)))

		journal_entry = frappe.get_doc("Journal Entry", self.journal_entry)

		if journal_entry.docstatus == 1:
			#v3 ignore linked doctypes to avoid circular dependency issues when cancelling the journal entry
			#ا نضيفها الآن دون تجربة. نجرب السلوك الطبيعي أولًا، وإذا ظهرت رسالة Link Validation نضيفها بصورة محسوبة.
			
			# journal_entry.ignore_linked_doctypes = ("Cheque Entry",)
			journal_entry.cancel()
		elif journal_entry.docstatus == 2:
			frappe.throw(_("Journal Entry {0} is already cancelled.").format(frappe.bold(journal_entry.name)))
		else:
			frappe.throw(_("Journal Entry {0} must be submitted before it can be cancelled.").format(frappe.bold(journal_entry.name)))

	#v1 set the current status and is_closed fields based on the cheque_entry type
	def set_submitted_status(self):
		'''Set the current status and is_closed fields based on the cheque_entry type.'''

		if self.cheque_entry_type == "Incoming":
			status = "Received"
		else:
			status = "Issued"

		self.db_set("current_status", status)
		self.db_set("is_closed", 0)


	#v1 validate that there are no submitted cheque_entry movements before cancellation
	def validate_no_submitted_movements(self):
		'''Validate that there are no submitted cheque_entry movements before cancellation.'''

		if frappe.db.exists("Cheque Movement", {"cheque_entry": self.name, "docstatus": 1}):
			frappe.throw(_("Cannot cancel cheque entry {0} because it has submitted cheque movements.").format(frappe.bold(self.name)))
	
	# v2 set and preserve the actual ledger account used for this cheque
	# v2 This is important because the default accounts in Cheque Settings may change over time,
	# v2 but we want to preserve the original accounts used for each cheque entry.
	# v2 This method should be called before making GL entries to ensure the correct accounts are used.
	# v2 If the cheque_account is already set, it will not be changed.
	# v2 If the cheque_account is not set, it will be set based on the cheque_entry_type and the default accounts in Cheque Settings. 
	def set_cheque_account(self):
		"""Set and preserve the actual ledger account used for this cheque."""

		if self.cheque_account:
			return

		settings = self.get_settings()

		if self.cheque_entry_type == "Incoming":
			self.cheque_account = settings.default_notes_receivable_account
		elif self.cheque_entry_type == "Outgoing":
			self.cheque_account = settings.default_notes_payable_account
		else:
			frappe.throw(_("Invalid Cheque Entry Type."))