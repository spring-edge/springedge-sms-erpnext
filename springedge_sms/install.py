import frappe

from springedge_sms.sms import apply_patches, remove_patches


def after_install():
    apply_patches()
    frappe.clear_cache()


def before_uninstall():
    remove_patches()
