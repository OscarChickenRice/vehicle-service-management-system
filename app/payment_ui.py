from datetime import date
from urllib.parse import quote_plus

import flet as ft

from date_picker import date_picker_field, format_date_for_api


METHODS = ["Cash", "Card", "Online Banking"]
STATUSES = ["Pending", "Paid", "Refunded"]


def payment_controls(page, api, heading, surface, button, render):
    def payment_card(payment):
        amount = float(payment["Amount"])
        status_color = {
            "Pending": "#F5D98B", "Paid": "#9DB9A8", "Refunded": "#D79383",
        }.get(payment["Payment_Status"], "#E3E6E8")
        return surface(ft.Column([
            ft.Row([
                ft.Text(f"Payment #{payment['Payment_ID']}", size=18, weight=ft.FontWeight.BOLD, expand=True),
                ft.Text(payment["Payment_Status"], color=status_color),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Text(f"{payment['Customer_Name']} · Appointment #{payment['Appointment_ID']}", color="#DDE4E8"),
            ft.Text(f"RM {amount:,.2f} · {payment['Payment_Method']} · {payment['Payment_Date']}", color="#A9B0B4"),
            ft.Text(f"{payment['Appointment_Service']} · Appointment date {payment['Appointment_Date']}", color="#899296"),
            ft.Row([
                ft.TextButton("Edit", icon=ft.Icons.EDIT, on_click=lambda _, item=payment: show_form(item)),
                ft.TextButton("Delete", icon=ft.Icons.DELETE, on_click=lambda _, item=payment: confirm_delete(item)),
            ]),
        ], spacing=7))

    def show_list(query="", notice=""):
        search = ft.TextField(
            label="Search payments", hint_text="ID, customer, appointment, amount, method or status",
            value=query, prefix_icon=ft.Icons.SEARCH,
        )
        message = ft.Text(notice, color="#D79383")
        results = ft.Column(spacing=12)

        def load_results(_=None):
            try:
                path = "payments" + (f"?q={quote_plus((search.value or '').strip())}" if (search.value or "").strip() else "")
                rows = api(path)
            except RuntimeError as error:
                message.value = str(error)
                results.controls = []
                page.update()
                return
            results.controls = [payment_card(item) for item in rows]
            if not rows:
                results.controls = [surface(ft.Text("No matching payments found.", color="#A9B0B4"))]
            page.update()

        def open_search(_):
            load_results()

        search.on_submit = open_search
        load_results()
        render([
            heading("Payment Management"),
            button("Add Payment", ft.Icons.ADD, lambda _: show_form()),
            ft.Row([search, ft.IconButton(icon=ft.Icons.SEARCH, tooltip="Search", on_click=open_search)]),
            message, results,
        ])

    def show_form(payment=None):
        try:
            customers = api("customers")
            appointments = api("appointments")
        except RuntimeError as error:
            show_list(notice=str(error))
            return

        linked_appointments = [item for item in appointments if item.get("customer_id") is not None]
        customer_options = [
            ft.DropdownOption(key=str(item["Customer_ID"]), text=f"{item['Cus_Name']} (#{item['Customer_ID']})")
            for item in customers
        ]
        if payment is not None:
            customer_value = str(payment["Customer_ID"])
        elif customer_options:
            customer_value = customer_options[0].key
        else:
            customer_value = None
        customer = ft.Dropdown(label="Customer", options=customer_options, value=customer_value)
        appointment = ft.Dropdown(label="Appointment")

        def populate_appointments(_=None):
            choices = [
                item for item in linked_appointments
                if str(item["customer_id"]) == str(customer.value)
            ]
            appointment.options = [
                ft.DropdownOption(
                    key=str(item["appointment_id"]),
                    text=f"#{item['appointment_id']} · {item['date']} · {item['service_type']} · {item['plate']}",
                ) for item in choices
            ]
            existing_id = str(payment["Appointment_ID"]) if payment else None
            appointment.value = existing_id if any(str(row["appointment_id"]) == existing_id for row in choices) else (
                str(choices[0]["appointment_id"]) if choices else None
            )
            page.update()

        customer.on_select = populate_appointments
        populate_appointments()

        amount = ft.TextField(label="Amount (RM)", value=str(payment["Amount"]) if payment else "")
        method = ft.Dropdown(
            label="Payment Method", value=payment["Payment_Method"] if payment else METHODS[0],
            options=[ft.DropdownOption(key=item, text=item) for item in METHODS],
        )
        status = ft.Dropdown(
            label="Payment Status", value=payment["Payment_Status"] if payment else "Pending",
            options=[ft.DropdownOption(key=item, text=item) for item in STATUSES],
        )
        payment_date = date_picker_field(
            page,
            "Payment Date",
            payment["Payment_Date"] if payment else date.today().isoformat(),
        )
        notice = ft.Text(color="#D79383")

        def save(_):
            if not customer.value or not appointment.value:
                notice.value = "Choose a customer and one of that customer's appointments."
                page.update()
                return
            try:
                normalized_payment_date = format_date_for_api(payment_date.value)
            except ValueError as error:
                notice.value = str(error)
                page.update()
                return
            data = {
                "customer_id": int(customer.value),
                "appointment_id": int(appointment.value),
                "amount": (amount.value or "").strip(),
                "payment_method": method.value,
                "payment_status": status.value,
                "payment_date": normalized_payment_date,
            }
            try:
                api(f"payments/{payment['Payment_ID']}" if payment else "payments", "PUT" if payment else "POST", data)
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            show_list(notice="Payment saved.")

        title = "Edit Payment" if payment else "Add Payment"
        actions = [button("Save Payment", ft.Icons.SAVE, save), ft.TextButton("Back to Payments", on_click=lambda _: show_list())]
        if not linked_appointments:
            notice.value = "No customer-linked appointments are available. Book an appointment from a customer account first."
        render([
            heading(title),
            surface(ft.Column([
                customer, appointment, amount, method, status, payment_date, notice, *actions,
            ], spacing=12)),
        ])

    def confirm_delete(payment):
        def delete(_):
            page.pop_dialog()
            try:
                api(f"payments/{payment['Payment_ID']}", "DELETE")
            except RuntimeError as error:
                show_list(notice=str(error))
                return
            show_list(notice="Payment deleted.")

        page.show_dialog(ft.AlertDialog(
            title=ft.Text("Delete payment?"),
            content=ft.Text(f"Permanently delete payment #{payment['Payment_ID']}?"),
            actions=[
                ft.TextButton("Keep", on_click=lambda _: page.pop_dialog()),
                ft.TextButton("Delete", on_click=delete),
            ],
        ))

    show_list()
    return []


def customer_payment_controls(page, api, heading, surface, render, on_back):
    def show_list(notice=""):
        message = ft.Text(notice, color="#D79383")
        try:
            payments = api("my-payments")
        except RuntimeError as error:
            render([
                heading("My Payments"), surface(ft.Text(str(error))),
                ft.TextButton("Back to Customer Portal", on_click=lambda _: on_back()),
            ])
            return

        cards = []
        if not payments:
            cards.append(surface(ft.Text("You have no payment records yet.", color="#A9B0B4")))

        for payment in payments:
            status = payment["Payment_Status"]
            method = ft.Dropdown(
                label="Payment Method",
                value=payment["Payment_Method"] if payment["Payment_Method"] in METHODS else None,
                options=[ft.DropdownOption(key=item, text=item) for item in METHODS],
                disabled=status != "Pending",
            )
            notice_for_payment = ft.Text(color="#D79383")

            def confirm_payment(_, item=payment, method_field=method, item_notice=notice_for_payment):
                if not method_field.value:
                    item_notice.value = "Choose Cash, Card, or Online Banking."
                    page.update()
                    return

                def pay(_):
                    page.pop_dialog()
                    try:
                        api(f"my-payments/{item['Payment_ID']}/pay", "POST", {
                            "payment_method": method_field.value,
                        })
                    except RuntimeError as error:
                        show_list(notice=str(error))
                        return
                    show_list(notice=f"Payment #{item['Payment_ID']} marked Paid (simulated).")

                page.show_dialog(ft.AlertDialog(
                    title=ft.Text("Confirm simulated payment"),
                    content=ft.Text(
                        f"Mark payment #{item['Payment_ID']} for RM {float(item['Amount']):,.2f} "
                        f"as Paid using {method_field.value}? No money will be charged."
                    ),
                    actions=[
                        ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
                        ft.TextButton("Confirm Payment", on_click=pay),
                    ],
                ))

            details = [
                ft.Row([
                    ft.Text(f"Payment #{payment['Payment_ID']}", weight=ft.FontWeight.BOLD, size=18, expand=True),
                    ft.Text(status, color={"Pending": "#F5D98B", "Paid": "#9DB9A8", "Refunded": "#D79383"}.get(status)),
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Text(f"Appointment #{payment['Appointment_ID']} · {payment['Appointment_Service']}"),
                ft.Text(f"RM {float(payment['Amount']):,.2f}", color="#DDE4E8"),
                ft.Text(f"{payment['Payment_Method']} · {payment['Payment_Date']}", color="#A9B0B4"),
            ]
            if status == "Pending":
                details.extend([
                    method,
                    ft.TextButton("Pay Now", icon=ft.Icons.PAYMENTS_OUTLINED, on_click=confirm_payment),
                    notice_for_payment,
                ])
            cards.append(surface(ft.Column(details, spacing=7)))

        render([
            heading("My Payments"), message, *cards,
            ft.TextButton("Back to Customer Portal", on_click=lambda _: on_back()),
        ])

    show_list()
    return []
