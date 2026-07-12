from frappe import _


def get_data():
	return {
		"fieldname": "cheque_entry",
		"transactions": [
			{
				"label": _("Cheque Activity"),
				"items": [
					"Cheque Movement",
				],
			},
		],
	}