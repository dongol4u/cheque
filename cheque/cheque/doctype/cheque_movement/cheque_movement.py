# Copyright (c) 2026, Hakem and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, formatdate, getdate

from erpnext.accounts.party import get_party_account

# code step 1 

ALLOWED_TRANSITIONS = {
	"Incoming": {
		"Received": ["Under Collection", "Endorsed", "Returned"],
		"Under Collection": ["Collected", "Bounced"],
		"Bounced": ["Under Collection", "Endorsed", "Returned"],
		"Returned": [],
		"Collected": [],
		"Endorsed": [],
	},
	"Outgoing": {
		"Issued": ["Delivered", "Cancelled"],
		"Delivered": ["Presented", "Cancelled"],
		"Presented": ["Cleared", "Cancelled"],
		"Cleared": [],
		"Cancelled": [],
	},
}

CLOSED_STATUSES = {
	"Incoming": ("Collected", "Returned", "Endorsed"),
	"Outgoing": ("Cleared", "Cancelled"),
}


class ChequeMovement(Document):

	def validate(self):
		self.validate_posting_date()
		self.validate_movement_posting_date()
		self.validate_transition()
		self.validate_requirements()
		self.validate_settings()

	def before_validate(self):
		self.validate_cheque_entry()
		self.set_cheque_snapshot()

	def before_submit(self):
		self.lock_and_validate_current_status()
		self.validate_movement_posting_date()

	def on_submit(self):
		journal_entry = self.create_journal_entry_if_required()

		if journal_entry:
			self.db_set("journal_entry", journal_entry.name)
		
		self.update_cheque_entry_status()

	def before_cancel(self):
		self.ignore_linked_doctypes = (
			"Cheque Entry",
			"GL Entry",
			"Journal Entry",
			"Payment Ledger Entry",
			"Repost Payment Ledger",
			"Repost Payment Ledger Items",
			"Repost Accounting Ledger",
			"Repost Accounting Ledger Items",
			"Unreconcile Payment",
			"Unreconcile Payment Entries",
			"Advance Payment Ledger Entry",
		)
		self.validate_no_later_submitted_movement()

	def on_cancel(self):
		self.lock_and_validate_current_status_for_cancel()
		self.cancel_journal_entry_if_required()
		self.restore_cheque_entry_status()

	# validate that the posting date is provided
	def validate_posting_date(self):
		if not self.posting_date:
			frappe.throw(_("Posting Date is required."))

	# validate that the cheque entry is provided and exists in the database
	def validate_cheque_entry(self):
		'''Validate that the cheque entry is provided and exists in the database.'''

		if not self.cheque_entry:
			frappe.throw(_("Cheque Entry is required."))

		if not frappe.db.exists("Cheque Entry", self.cheque_entry):
			frappe.throw(_("Cheque Entry {0} does not exist.").format(frappe.bold(self.cheque_entry)))

	# get the Cheque Entry document for the current movement
	def get_cheque_entry_doc(self):
		'''Get the Cheque Entry document for the current movement.'''

		return frappe.get_doc("Cheque Entry", self.cheque_entry)

	# set the snapshot of the Cheque Entry details in the current movement for validation and processing
	def set_cheque_snapshot(self):
		'''Set the snapshot of the Cheque Entry details in the current movement for validation and processing.'''

		cheque_entry = self.get_cheque_entry_doc()

		if cheque_entry.docstatus != 1:
			frappe.throw(_("Cheque Entry {0} must be submitted.").format(frappe.bold(self.cheque_entry)))

		if cint(cheque_entry.is_closed):
			frappe.throw(_("Cheque Entry {0} is closed.").format(frappe.bold(self.cheque_entry)))

		self.company = cheque_entry.company
		self.cheque_entry_type = cheque_entry.cheque_entry_type
		self.cheque_no = cheque_entry.cheque_no
		self.cheque_date = cheque_entry.cheque_date
		self.amount = cheque_entry.amount
		self.party_type = cheque_entry.party_type
		self.party = cheque_entry.party
		self.from_status = cheque_entry.current_status
		self.cheque_account = cheque_entry.cheque_account

		if not self.cheque_account:
			frappe.throw(_("Cheque Account is not set in Cheque Entry {0}.").format(frappe.bold(self.cheque_entry)))

		if self.cheque_entry_type == "Outgoing":
			self.bank_account = cheque_entry.bank_account

		elif (self.cheque_entry_type == "Incoming" and self.from_status == "Under Collection" and self.to_status == "Collected"):
			self.bank_account = self.get_under_collection_bank_account()

	# validate that the transition from from_status to to_status is allowed based on the cheque entry type
	def validate_transition(self):
		'''Validate that the transition from from_status to to_status is allowed based on the cheque entry type.'''

		allowed = ALLOWED_TRANSITIONS.get(self.cheque_entry_type, {}).get(self.from_status, [])

		if self.to_status not in allowed:
			frappe.throw(_("Cannot move cheque entry {0} from {1} to {2}.").format(frappe.bold(self.cheque_entry),frappe.bold(self.from_status),frappe.bold(self.to_status)))

	# validate that the required fields are provided based on the to_status and cheque entry type
	def validate_requirements(self):
		"""Validate required fields based on the target status."""

		if self.to_status == "Under Collection" and not self.bank_account:
			frappe.throw(_("Bank Account is required for movement to Under Collection."))

		if self.to_status == "Collected" and not self.bank_account:
			frappe.throw(_("Bank Account could not be determined from the Under Collection movement."))

		if self.cheque_entry_type == "Outgoing" and not self.bank_account:
			frappe.throw(_("Bank Account could not be determined from Cheque Entry {0}.").format(frappe.bold(self.cheque_entry)))

		if self.to_status == "Endorsed" and not self.endorsed_to_supplier:
			frappe.throw(_("Endorsed To Supplier is required for endorsed cheques."))

		if self.bank_account:
			self.validate_bank_account()

	# validate that the required accounts are set in the Cheque Settings for the company and that they are valid
	def validate_bank_account(self):
		'''Validate that the bank account is set and valid for the company.'''

		bank_account = frappe.db.get_value("Bank Account", self.bank_account, ["company", "account", "is_company_account"], as_dict=True,)

		if not bank_account:
			frappe.throw(_("Bank Account {0} does not exist.").format(frappe.bold(self.bank_account)))

		if not bank_account.is_company_account:
			frappe.throw(_("{0} must be a company bank account.").format(frappe.bold(self.bank_account)))

		if bank_account.company != self.company:
			frappe.throw(_("Bank Account {0} must belong to company {1}.").format(frappe.bold(self.bank_account),frappe.bold(self.company),))

		if not bank_account.account:
			frappe.throw(_("Please set an Account for Bank Account {0}.").format(frappe.bold(self.bank_account)))

		self.validate_account(bank_account.account, _("Bank Account Ledger Account"))

	# validate that the required accounts are set in the Cheque Settings for the company and that they are valid
	def validate_settings(self):
		'''Validate that the required accounts are set in the Cheque Settings for the company and that they are valid.'''
		
		if not frappe.db.exists("Cheque Settings", self.company):
			frappe.throw(_("Please create Cheque Settings for company {0}.").format(frappe.bold(self.company)))

		settings = self.get_settings()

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

	# validate an account based on its details
	def validate_account(self, account, label):
		'''Validate an account based on its details.'''

		details = frappe.db.get_value("Account", account, ["company", "is_group", "disabled"], as_dict=True)

		if not details:
			frappe.throw(_("Account {0} does not exist.").format(frappe.bold(account)))

		if details.company != self.company:
			frappe.throw(_("{0} ({1}) must belong to company {2}.").format(label, frappe.bold(account), frappe.bold(self.company)))

		if cint(details.is_group):
			frappe.throw(_("{0} ({1}) cannot be a group account.").format(label, frappe.bold(account)))

		if cint(details.disabled):
			frappe.throw(_("{0} ({1}) cannot be a disabled account.").format(label, frappe.bold(account)))

	# Concurrency protection:
	# lock the Cheque Entry row and make sure its status has not changed
	def lock_and_validate_current_status(self):
		'''Lock the Cheque Entry row and make sure its status has not changed.'''

		current_status = frappe.db.sql("""select current_status from `tabCheque Entry` where name = %s for update""", self.cheque_entry, as_dict=True)

		if not current_status:
			frappe.throw(_("Cheque Entry {0} does not exist.").format(frappe.bold(self.cheque_entry)))

		actual_status = current_status[0].current_status

		if actual_status != self.from_status:
			frappe.throw(_("Cheque Entry {0} status changed from {1} to {2}. Please reload.").format(frappe.bold(self.cheque_entry), frappe.bold(self.from_status), frappe.bold(actual_status)))

	# get the Cheque Settings document for the company
	def get_settings(self):
		'''Get the Cheque Settings document for the company.'''

		return frappe.get_cached_doc("Cheque Settings", self.company)

	# get the party account based on the party type, party, and company
	def get_party_account(self):
		'''Get the party account based on the party type, party, and company.'''

		return get_party_account(self.party_type, self.party, self.company)

	# get the endorsed supplier account based on the endorsed_to_supplier and company and make sure the account type is "Payable"
	def get_endorsed_supplier_account(self):
		"""Return the payable account of the endorsed supplier."""

		account = get_party_account("Supplier", self.endorsed_to_supplier, self.company)

		account_type = frappe.db.get_value("Account", account, "account_type")

		if account_type != "Payable":
			frappe.throw(_("Account {0} for supplier {1} must be a Payable account.").format(frappe.bold(account), frappe.bold(self.endorsed_to_supplier)))

		return account																

	# get the bank GL account based on the bank account and cheque entry type
	def get_bank_gl_account(self):
		"""Get the bank GL account based on the cheque entry type and movement."""

		bank_account = self.bank_account

		if self.cheque_entry_type == "Incoming" and self.to_status == "Collected":
			bank_account = self.get_under_collection_bank_account()

		if self.cheque_entry_type == "Outgoing" and self.to_status == "Cleared":
			bank_account = self.get_cheque_entry_bank_account()

		if not bank_account:
			frappe.throw(_("Bank Account is required."))

		account = frappe.db.get_value("Bank Account", bank_account, "account")

		if not account:
			frappe.throw(_("Please set an Account for Bank Account {0}.").format(frappe.bold(bank_account)))

		self.validate_account(account, _("Bank Account Ledger Account"))
		return account
	
	# get the bank account used for the last movement to Under Collection for the same cheque entry
	def get_under_collection_bank_account(self):
		'''Get the bank account used for the last movement to Under Collection for the same cheque entry.'''

		bank_account = frappe.db.get_value(
			"Cheque Movement",
			{
				"cheque_entry": self.cheque_entry,
				"docstatus": 1,
				"to_status": "Under Collection",
			},
			"bank_account",
			order_by="creation desc",
		)

		if not bank_account:
			frappe.throw(_("No Under Collection bank account found for cheque entry {0}.").format(frappe.bold(self.cheque_entry)))

		return bank_account
	
	# get the bank account from the Cheque Entry document for the current movement
	def get_cheque_entry_bank_account(self):
		'''Get the bank account from the Cheque Entry document for the current movement.'''
		bank_account = frappe.db.get_value("Cheque Entry", self.cheque_entry, "bank_account")

		if not bank_account:
			frappe.throw(_("No Bank Account found on cheque entry {0}.").format(frappe.bold(self.cheque_entry)))

		return bank_account
	
	# code continues with more methods for Journal entries and updating cheque entry status, but this is the core structure of the ChequeMovement class.
	#==============================================================================================================================================#
	
	# determine the accounting rule for the current movement based on the cheque entry type and status transition
	def get_accounting_rule(self):
		'''Determine the accounting rule for the current movement based on the cheque entry type and status transition.'''

		rules = {
			"Incoming": {
				("Received", "Under Collection"): {
					"debit": "default_under_collection_account",
					"credit": "default_notes_receivable_account",
					"requires_bank_account": True,
				},
				("Under Collection", "Collected"): {
					"debit": "bank_account",
					"credit": "default_under_collection_account",
					"requires_bank_account": True,
				},
				("Under Collection", "Bounced"): {
					"debit": "default_notes_receivable_account",
					"credit": "default_under_collection_account",
				},
				("Bounced", "Under Collection"): {
					"debit": "default_under_collection_account",
					"credit": "default_notes_receivable_account",
					"requires_bank_account": True,
				},
				("Received", "Returned"): {
					"debit": "party_account",
					"credit": "default_notes_receivable_account",
					"party_on": "debit",
				},
				("Bounced", "Returned"): {
					"debit": "party_account",
					"credit": "default_notes_receivable_account",
					"party_on": "debit",
				},
				("Received", "Endorsed"): {
					"debit": "endorsed_supplier_account",
					"credit": "default_notes_receivable_account",
					"party_on": "debit",
				},
				("Bounced", "Endorsed"): {
					"debit": "endorsed_supplier_account",
					"credit": "default_notes_receivable_account",
					"party_on": "debit",
				},
			},
			"Outgoing": {
				("Issued", "Delivered"): {},
				("Delivered", "Presented"): {
					"debit": "default_notes_payable_account",
					"credit": "default_notes_payable_under_clearing_account",
				},
				("Presented", "Cleared"): {
					"debit": "default_notes_payable_under_clearing_account",
					"credit": "bank_account",
					"requires_bank_account": True,
				},
				("Issued", "Cancelled"): {
					"debit": "default_notes_payable_account",
					"credit": "party_account",
					"party_on": "credit",
				},
				("Delivered", "Cancelled"): {
					"debit": "default_notes_payable_account",
					"credit": "party_account",
					"party_on": "credit",
				},
				("Presented", "Cancelled"): {
					"debit": "default_notes_payable_under_clearing_account",
					"credit": "party_account",
					"party_on": "credit",
				},
			},
		}

		rule = rules.get(self.cheque_entry_type, {}).get((self.from_status, self.to_status))

		if rule is None:
			frappe.throw(_("No accounting rule found for movement from {0} to {1}.").format(frappe.bold(self.from_status), frappe.bold(self.to_status)))

		return rule

	# resolve the account for a given account key based on the accounting rule and cheque settings
	def resolve_account(self, account_key):
		'''Resolve the account for a given account key based on the accounting rule and cheque settings.'''
		
		if account_key in ("default_notes_receivable_account", "default_notes_payable_account"):
			return self.cheque_account


		if account_key == "party_account":
			return self.get_party_account()

		if account_key == "endorsed_supplier_account":
			return self.get_endorsed_supplier_account()

		if account_key == "bank_account":
			return self.get_bank_gl_account()

		settings = self.get_settings()
		account = settings.get(account_key)

		if not account:
			frappe.throw(_("Please set {0} in Cheque Settings for company {1}.").format(frappe.bold(frappe.unscrub(account_key)), frappe.bold(self.company)))

		self.validate_account(account, frappe.unscrub(account_key))
		return account






	#v3
	def build_journal_entry_accounts(self):
		"""Build Journal Entry Account rows for the cheque movement."""

		rule = self.get_accounting_rule()

		# Movements without accounting impact, such as Issued → Delivered.
		if not rule:
			return []

		debit_account = self.resolve_account(rule["debit"])
		credit_account = self.resolve_account(rule["credit"])
		party_on = rule.get("party_on")
		amount = flt(self.amount)

		debit_row = {
			"account": debit_account,
			"debit_in_account_currency": amount,
			"credit_in_account_currency": 0,
		}

		if party_on == "debit":
			debit_row.update(self.get_journal_party_fields("debit"))

		credit_row = {
			"account": credit_account,
			"debit_in_account_currency": 0,
			"credit_in_account_currency": amount,
		}

		if party_on == "credit":
			credit_row.update(self.get_journal_party_fields("credit"))

		return [debit_row, credit_row]

	#v3 
	def get_journal_party_fields(self, side):
		"""Return party fields for the party row in the Journal Entry."""

		if self.to_status == "Endorsed" and side == "debit":
			return {
				"party_type": "Supplier",
				"party": self.endorsed_to_supplier,
				"is_advance": "No",
			}

		return {
			"party_type": self.party_type,
			"party": self.party,
			"is_advance": "No",
		}

	#v3
	def create_journal_entry_if_required(self):
		"""Create and submit a Journal Entry when the movement has accounting impact."""

		accounts = self.build_journal_entry_accounts()

		if not accounts:
			return None

		if self.journal_entry:
			frappe.throw(_("Journal Entry {0} is already linked to this cheque movement.").format(frappe.bold(self.journal_entry)))

		default_remark = _(
			"Cheque Movement {0}: from {1} to {2} - Cheque No. {3}").format(self.name, self.from_status, self.to_status, self.cheque_no,)

		journal_entry = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Journal Entry",
				"company": self.company,
				"posting_date": self.posting_date,
				"user_remark": self.remarks or default_remark,
				"accounts": accounts,
			}
		)
		
		journal_entry.flags.ignore_permissions = True
		journal_entry.insert()
		journal_entry.submit()

		return journal_entry

	#v3
	def cancel_journal_entry_if_required(self):
		"""Cancel the Journal Entry linked to this cheque movement."""

		# Issued → Delivered has no accounting impact and no Journal Entry.
		if not self.journal_entry:
			rule = self.get_accounting_rule()

			if not rule:
				return

			frappe.throw(_("No Journal Entry is linked to cheque movement {0}.").format(frappe.bold(self.name)))

		journal_entry = frappe.get_doc("Journal Entry", self.journal_entry)

		if journal_entry.docstatus == 1:
			journal_entry.ignore_linked_doctypes = ("Cheque Movement", "Cheque Entry")
			journal_entry.cancel()

		elif journal_entry.docstatus == 2:
			frappe.throw(_("Journal Entry {0} is already cancelled.").format(frappe.bold(journal_entry.name)))

		else:
			frappe.throw(_("Journal Entry {0} must be submitted before it can be cancelled.").format(frappe.bold(journal_entry.name)))















	



	# update the Cheque Entry's status and closed flag based on the movement's to_status
	def update_cheque_entry_status(self):
		'''Update the Cheque Entry's status and closed flag based on the movement's to_status.'''
		
		is_closed = 1 if self.to_status in CLOSED_STATUSES.get(self.cheque_entry_type, ()) else 0

		frappe.db.set_value(
			"Cheque Entry",
			self.cheque_entry,
			{
				"current_status": self.to_status,
				"is_closed": is_closed,
				"last_movement": self.name,
				"last_movement_date": self.posting_date,
			},
			update_modified=True,
		)

	# restore the Cheque Entry to the status it had before this movement, including the last movement and last movement date
	def restore_cheque_entry_status(self):
		"""Restore the Cheque Entry to the status it had before this movement."""

		previous_movement = frappe.db.get_value(
			"Cheque Movement",
			{
				"cheque_entry": self.cheque_entry,
				"docstatus": 1,
				"name": ["!=", self.name],
				"to_status": self.from_status,
			},
			["name", "posting_date"],
			order_by="creation desc",
			as_dict=True,
		)

		is_closed = 1 if self.from_status in CLOSED_STATUSES.get(self.cheque_entry_type, ()) else 0

		frappe.db.set_value(
			"Cheque Entry",
			self.cheque_entry,
			{
				"current_status": self.from_status,
				"is_closed": is_closed,
				"last_movement": previous_movement.name if previous_movement else None,
				"last_movement_date": previous_movement.posting_date if previous_movement else None,
			},
			update_modified=True,
		)

	# validate that there are no later submitted movements for the same cheque entry, to prevent cancelling a movement that has subsequent movements
	def validate_no_later_submitted_movement(self):
		'''Validate that there are no later submitted movements for the same cheque entry, to prevent cancelling a movement that has subsequent movements.'''

		later_movement = frappe.db.exists("Cheque Movement", {"cheque_entry": self.cheque_entry, "docstatus": 1, "creation": [">", self.creation],})

		if later_movement:
			frappe.throw(_("Cannot cancel this movement because a later movement exists for cheque entry {0}.").format(frappe.bold(self.cheque_entry)))
	
	# lock the Cheque Entry row and make sure its status has not changed before cancelling the movement
	def lock_and_validate_current_status_for_cancel(self):
		'''Lock the Cheque Entry row and make sure its status has not changed before cancelling the movement.'''

		current_status = frappe.db.sql("""select current_status from `tabCheque Entry` where name = %s for update""", self.cheque_entry, as_dict=True)

		if not current_status:
			frappe.throw(_("Cheque Entry {0} does not exist.").format(frappe.bold(self.cheque_entry)))

		actual_status = current_status[0].current_status

		if actual_status != self.to_status:
			frappe.throw(_("Cheque Entry {0} status is {1}, expected {2}. Please reload.").format(frappe.bold(self.cheque_entry), frappe.bold(actual_status), frappe.bold(self.to_status),))
	
	# Validation Phase added after finishing the code
	
	# validate that the movement posting date follows the cheque entry posting date and any previous movements for the same cheque entry
	def validate_movement_posting_date(self):
		"""Ensure movement date follows the cheque entry and previous movements."""

		# Get the posting date of the Cheque Entry
		cheque_entry_posting_date = frappe.db.get_value("Cheque Entry", self.cheque_entry, "posting_date",)

		# Check if the Cheque Entry posting date is set
		if not cheque_entry_posting_date:
			frappe.throw(_("Posting Date is not set in Cheque Entry {0}.").format(frappe.bold(self.cheque_entry)))

		# Check if the movement posting date is before the Cheque Entry posting date
		if getdate(self.posting_date) < getdate(cheque_entry_posting_date):
			frappe.throw(_("Movement Posting Date cannot be before the Cheque Entry Posting Date {0}.").format(frappe.bold(formatdate(cheque_entry_posting_date))))

		# Get the most recent previous movement for the same Cheque Entry
		previous_movement = frappe.db.get_value(
			"Cheque Movement",
			{
				"cheque_entry": self.cheque_entry,
				"docstatus": 1,
				"name": ["!=", self.name or ""],
			},
			["name", "posting_date"],
			order_by="posting_date desc, creation desc",
			as_dict=True,
		)

		# Check if the movement posting date is before the previous movement's posting date
		if (previous_movement and getdate(self.posting_date) < getdate(previous_movement.posting_date)):
			frappe.throw(_("Movement Posting Date cannot be before the previous movement {0}, dated {1}.").format(frappe.bold(previous_movement.name), frappe.bold(formatdate(previous_movement.posting_date))))