import frappe
from frappe import _
from frappe.utils import get_link_to_form


def get_cheque_timeline(doctype, docname):
	"""Return cheque movements and Journal Entries for the form timeline."""

	if doctype != "Cheque Entry":
		return []

	cheque_entry = frappe.db.get_value(
		"Cheque Entry",
		docname,
		[
			"name",
			"journal_entry",
			"current_status",
			"creation",
		],
		as_dict=True,
	)

	if not cheque_entry:
		return []

	timeline_items = []

	add_initial_journal_entry_item(
		timeline_items,
		cheque_entry,
	)

	add_movement_items(
		timeline_items,
		docname,
	)

	return timeline_items

def add_initial_journal_entry_item(timeline_items, cheque_entry):
	"""Add the initial cheque Journal Entry to the timeline."""

	if not cheque_entry.journal_entry:
		return

	journal_entry = frappe.db.get_value(
		"Journal Entry",
		cheque_entry.journal_entry,
		[
			"name",
			"creation",
			"docstatus",
		],
		as_dict=True,
	)

	if not journal_entry:
		return

	status = (
		_("Cancelled")
		if journal_entry.docstatus == 2
		else _("Submitted")
	)

	content = _(
		"Initial Journal Entry {0} was created. Status: {1}."
	).format(
		get_link_to_form(
			"Journal Entry",
			journal_entry.name,
		),
		frappe.bold(status),
	)

	timeline_items.append(
		{
			"creation": journal_entry.creation,
			"icon": "book-open",
			"is_card": True,
			"content": content,
		}
	)
	
def add_movement_items(timeline_items, cheque_entry):
	"""Add submitted and cancelled cheque movements to the timeline."""

	movements = frappe.get_all(
		"Cheque Movement",
		filters={
			"cheque_entry": cheque_entry,
			"docstatus": ["in", [1, 2]],
		},
		fields=[
			"name",
			"creation",
			"modified",
			"docstatus",
			"from_status",
			"to_status",
			"posting_date",
			"journal_entry",
		],
		order_by="creation asc",
	)

	for movement in movements:
		add_movement_created_item(
			timeline_items,
			movement,
		)

		if movement.docstatus == 2:
			add_movement_cancelled_item(
				timeline_items,
				movement,
			)
def add_movement_created_item(timeline_items, movement):
	"""Add the cheque status transition to the timeline."""

	movement_link = get_link_to_form(
		"Cheque Movement",
		movement.name,
	)

	transition = _("{0} → {1}").format(
		frappe.bold(_(movement.from_status)),
		frappe.bold(_(movement.to_status)),
	)

	content = _(
		"Cheque movement {0} changed the status: {1}."
	).format(
		movement_link,
		transition,
	)

	if movement.journal_entry:
		content += " " + _(
			"Journal Entry: {0}."
		).format(
			get_link_to_form(
				"Journal Entry",
				movement.journal_entry,
			)
		)
	else:
		content += " " + _(
			"No accounting entry was required for this movement."
		)

	timeline_items.append(
		{
			"creation": movement.creation,
			"icon": get_movement_icon(movement.to_status),
			"is_card": True,
			"content": content,
		}
	)

def add_movement_cancelled_item(timeline_items, movement):
	"""Add a separate timeline item when a movement is cancelled."""

	content = _(
		"Cheque movement {0} was cancelled. "
		"The cheque status was restored from {1} to {2}."
	).format(
		get_link_to_form(
			"Cheque Movement",
			movement.name,
		),
		frappe.bold(_(movement.to_status)),
		frappe.bold(_(movement.from_status)),
	)

	if movement.journal_entry:
		content += " " + _(
			"Journal Entry {0} was also cancelled."
		).format(
			get_link_to_form(
				"Journal Entry",
				movement.journal_entry,
			)
		)

	timeline_items.append(
		{
			"creation": movement.modified,
			"icon": "rotate-ccw",
			"is_card": True,
			"content": content,
		}
	)


def get_movement_icon(status):
	"""Return a suitable timeline icon for each movement status."""

	icons = {
		"Under Collection": "send",
		"Collected": "check-circle",
		"Bounced": "alert-circle",
		"Endorsed": "share-2",
		"Returned": "corner-up-left",
		"Delivered": "truck",
		"Presented": "file-text",
		"Cleared": "check-circle",
		"Cancelled": "x-circle",
	}

	return icons.get(status, "arrow-right")