frappe.ui.form.on("SpringEdge SMS Message", {
	refresh(frm) {
		if (frm.doc.message_id && frm.doc.send_result === "Accepted") {
			frm.add_custom_button(__("Refresh delivery status"), () => {
				frappe.call({
					method: "springedge_sms.api.refresh_status",
					args: { name: frm.doc.name },
					freeze: true,
					callback: (r) => {
						frappe.show_alert({ message: __("Delivery status: {0}", [r.message.status || "-"]), indicator: "green" });
						frm.reload_doc();
					},
				});
			});
		}
		if (frm.doc.send_result === "Unknown") {
			frm.dashboard.set_headline_alert(
				__("SpringEdge did not answer clearly. The SMS may have been sent. Check the SpringEdge reports before sending again."),
				"orange"
			);
		}
	},
});
