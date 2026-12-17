frappe.listview_settings["SpringEdge SMS Message"] = {
	add_fields: ["send_result", "delivery_status"],
	get_indicator(doc) {
		const s = doc.delivery_status;
		if (doc.send_result !== "Accepted") return [__(doc.send_result), "red", "send_result,=," + doc.send_result];
		if (s === "DELIVRD") return [__("Delivered"), "green", "delivery_status,=,DELIVRD"];
		if (s === "AWAITED-DLR") return [__("Awaiting delivery"), "orange", "delivery_status,=,AWAITED-DLR"];
		return [__(s || "Accepted"), "red", "delivery_status,=," + s];
	},
	onload(listview) {
		listview.page.add_action_item(__("Refresh delivery status"), () => {
			const names = listview.get_checked_items(true);
			if (!names.length) return frappe.msgprint(__("Select some rows first"));
			frappe.call({
				method: "springedge_sms.api.refresh_many",
				args: { names: names },
				freeze: true,
				callback: () => listview.refresh(),
			});
		});
	},
};
