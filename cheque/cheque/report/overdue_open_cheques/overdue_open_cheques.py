# Copyright (c) 2026, Hakem and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import date_diff, today


def execute(filters: dict | None = None):
	"""Return the configured report columns and cheques due today."""

	filters = frappe._dict(filters or {})

	validate_filters(filters)

	columns = get_report_columns()
	data = get_data(filters)

	return columns, data


def validate_filters(filters):
	"""Validate mandatory report filters."""

	if not filters.get("company"):
		frappe.throw(_("Company is required."))


def get_report_columns():
	"""Load column definitions configured in the Report document."""

	report = frappe.get_cached_doc("Report", "Overdue Open Cheques")

	return [
		column.as_dict()
		for column in report.columns
	]


def get_data(filters):
	"""Return submitted, open cheques whose cheque date is today."""

	conditions = {
		"company": filters.company,
		"docstatus": 1,
		"is_closed": 0,
		"cheque_date": ["<", today()],
	}

	if filters.get("cheque_entry_type"):
		conditions["cheque_entry_type"] = filters.cheque_entry_type

	if filters.get("current_status"):
		conditions["current_status"] = filters.current_status

	if filters.get("party_type"):
		conditions["party_type"] = filters.party_type

	if filters.get("party"):
		conditions["party"] = filters.party

	if filters.get("bank_account"):
		conditions["bank_account"] = filters.bank_account

	data = frappe.get_list(
		"Cheque Entry",
		filters=conditions,
		fields=[
			"name as cheque_entry",
			"cheque_entry_type",
			"cheque_no",
			"cheque_date",
			"party_type",
			"party",
			"bank_account",
			"cheque_account",
			"amount",
			"current_status",
			"last_movement",
			"last_movement_date",
		],
		order_by=(
			"cheque_entry_type asc, "
			"party asc, "
			"cheque_no asc"
		),
	)
	for row in data:
		row.days_overdue = date_diff(
			today(),
			row.cheque_date,
		)

	return data